# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
from odoo import api, fields, models, release
from odoo.exceptions import UserError, ValidationError

from .contract import FROZEN_WMS_STATES, WMS_STATES, check_channel_codes

# Reflex's width for the supplier delivery note number. The field carries no
# size: Odoo 19 cuts a Char to its size before a constraint sees it.
SUPPLIER_DELIVERY_NOTE_LENGTH = 10


class StockPicking(models.Model):
    """The WMS state lives on the picking (ADR 0003); the picking decides
    whether it is offered (behaviours 1 and 2), whether it is frozen
    (behaviour 5), who may touch its lines and its supplier delivery note
    (behaviour 6), runs no outward step when the connector validates it
    (behaviour 20) and keeps the warehouse reception of an unannounced
    receipt (behaviour 21)."""

    _inherit = "stock.picking"

    ezy_wms_state = fields.Selection(
        WMS_STATES,
        string="WMS state",
        copy=False,
        index=True,
        help="Where this transfer stands in the hand-off with the WMS. Odoo sets "
        "'Ready for logistics' when the operation type offers the transfer; the "
        "EzyFlow connector writes every later value.",
    )
    ezy_hold = fields.Boolean(
        string="Hold",
        copy=False,
        help="Keeps this transfer out of the WMS whatever its operation type says.",
    )
    ezy_wms_reception = fields.Char(
        string="Warehouse reception",
        copy=False,
        # No index of its own: the partial unique index of init() serves the
        # lookup by reception.
        readonly=True,
        help="The warehouse's number for the reception this receipt books: set by the "
        "EzyFlow connector on a receipt it created for goods the warehouse received with "
        "nothing announced, and never changed afterwards.",
    )
    ezy_channel = fields.Char(
        string="Channel",
        compute="_compute_ezy_channel",
        store=True,
        readonly=False,
        help="The sales channel, a code such as WEB, PRO or B2B, copied down from "
        "the sales order; the operation type's fixed channel when it has one.",
    )
    ezy_fixed_channel = fields.Char(related="picking_type_id.ezy_fixed_channel")
    ezy_final_recipient_id = fields.Many2one(
        "res.partner",
        string="Final recipient",
        compute="_compute_ezy_final_recipient",
        store=True,
        readonly=False,
        help="The customer who collects the parcel when the delivery address is a "
        "relay point; copied down from the sales order.",
    )
    ezy_logistics_mode = fields.Selection(related="picking_type_id.ezy_logistics_mode")
    ezy_supplier_delivery_note = fields.Char(
        string="Supplier delivery note",
        copy=False,
        help="The number on the supplier's delivery note, the same on every receipt "
        "of one truck, at most 10 characters. Announced to the warehouse with the "
        "receipt's packages; it cannot be changed once the warehouse has the receipt.",
    )
    ezy_is_frozen = fields.Boolean(
        string="Frozen for the WMS",
        compute="_compute_ezy_is_frozen",
        help="Odoo neither reserves nor unreserves a frozen transfer, and only the "
        "EzyFlow connector may change its lines.",
    )

    @api.constrains("ezy_channel")
    def _check_ezy_channel(self):
        for record in self.filtered("ezy_channel"):
            check_channel_codes(self.env, [record.ezy_channel], record.display_name)

    @api.constrains("ezy_supplier_delivery_note")
    def _check_ezy_supplier_delivery_note(self):
        for record in self.filtered("ezy_supplier_delivery_note"):
            if len(record.ezy_supplier_delivery_note) > SUPPLIER_DELIVERY_NOTE_LENGTH:
                raise ValidationError(
                    self.env._(
                        "The supplier delivery note of %(picking)s is %(note)s: at most "
                        "%(length)s characters, the width the warehouse receives.",
                        picking=record.display_name,
                        note=record.ezy_supplier_delivery_note,
                        length=SUPPLIER_DELIVERY_NOTE_LENGTH,
                    )
                )

    @api.depends("sale_id.ezy_channel", "picking_type_id")
    def _compute_ezy_channel(self):
        # Behaviour 3: copied down from the sales order when moves join the
        # transfer (sale_id follows the moves) and when the order's channel changes;
        # the operation type's fixed channel instead when it has one, on a
        # transfer not yet offered, done or cancelled (ADR 0029, addendum
        # 2026-12-13). A change of the fixed channel itself is applied by the
        # operation type's write, not by this compute.
        for picking in self:
            fixed = picking.picking_type_id.ezy_fixed_channel
            if not fixed:
                picking.ezy_channel = picking.sale_id.ezy_channel or picking.ezy_channel
            elif picking._ezy_takes_fixed_channel():
                picking.ezy_channel = fixed
            else:
                picking.ezy_channel = picking.ezy_channel

    def _ezy_takes_fixed_channel(self):
        """Whether the transfer still takes its type's fixed channel: open and not
        yet offered to the WMS."""
        self.ensure_one()
        return not self.ezy_wms_state and self.state not in ("done", "cancel")

    @api.depends("sale_id.ezy_final_recipient_id")
    def _compute_ezy_final_recipient(self):
        for picking in self:
            picking.ezy_final_recipient_id = (
                picking.sale_id.ezy_final_recipient_id or picking.ezy_final_recipient_id
            )

    @api.depends("ezy_wms_state")
    def _compute_ezy_is_frozen(self):
        for picking in self:
            picking.ezy_is_frozen = picking.ezy_wms_state in FROZEN_WMS_STATES

    def init(self):
        # Behaviour 21 (ADR 0049): one transfer per warehouse reception and
        # company, guarded by the database whatever writes it; a transfer
        # without a reception never collides. Raw SQL, so 16 to 20 get the same
        # partial index; created once, kept across upgrades.
        result = super().init()
        self.env.cr.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS stock_picking_ezy_wms_reception_company_uniq
            ON stock_picking (company_id, ezy_wms_reception)
            WHERE ezy_wms_reception IS NOT NULL
            """
        )
        return result

    def _ezy_check_reception_free(self, reception, company_id):
        """The readable refusal before the index's: a reception another transfer
        of the company already holds."""
        twin = self.sudo().search(
            [
                ("id", "not in", self.ids),
                ("company_id", "=", company_id),
                ("ezy_wms_reception", "=", reception),
            ],
            limit=1,
        )
        if twin:
            raise ValidationError(
                self.env._(
                    "The warehouse reception %(reception)s is already booked by %(picking)s.",
                    reception=reception,
                    picking=twin.display_name,
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        if not self._ezy_user_drives_wms():
            for vals in vals_list:
                if vals.get("ezy_wms_state"):
                    raise UserError(self._ezy_state_error_message())
        for vals in vals_list:
            if "ezy_wms_reception" in vals and not vals["ezy_wms_reception"]:
                vals["ezy_wms_reception"] = False
            if vals.get("ezy_wms_reception"):
                # Behaviour 21: set by the connector only, on a receipt born held.
                if not self._ezy_is_connector_writer():
                    raise UserError(self._ezy_reception_error_message())
                vals["ezy_hold"] = True
                type_id = vals.get("picking_type_id") or self.env.context.get(
                    "default_picking_type_id"
                )
                company_id = (
                    vals.get("company_id")
                    or self.env["stock.picking.type"].browse(type_id or []).company_id.id
                    or self.env.company.id
                )
                self._ezy_check_reception_free(vals["ezy_wms_reception"], company_id)
        for vals in vals_list:
            if "ezy_channel" not in vals:
                continue
            type_id = vals.get("picking_type_id") or self.env.context.get(
                "default_picking_type_id"
            )
            picking_type = self.env["stock.picking.type"].browse(type_id or [])
            if not picking_type.ezy_fixed_channel:
                continue
            if vals["ezy_channel"]:
                self._ezy_check_fixed_channel(picking_type, vals["ezy_channel"])
            else:
                # An empty channel sent along (a form, a copy of values) is
                # no choice: the compute gives the transfer its type's channel,
                # which an explicit value would keep it from doing.
                del vals["ezy_channel"]
        return super().create(vals_list)

    def _ezy_check_fixed_channel(self, picking_type, channel):
        """Refuse a channel other than the operation type's fixed one on its
        transfer (ADR 0029, addendum 2026-12-13): the fixed channel is the type's
        word for the WMS, and the allow-list that would catch a wrong one is not
        read on that type."""
        fixed = picking_type.ezy_fixed_channel
        if fixed and (channel or False) != fixed:
            raise UserError(
                self.env._(
                    "The operation type %(type)s gives its transfers the fixed channel "
                    "%(fixed)s; a transfer of it cannot carry %(channel)s. Change the "
                    "operation type's fixed channel, or the transfer's operation type.",
                    type=picking_type.display_name,
                    fixed=fixed,
                    channel=channel or self.env._("no channel"),
                )
            )

    def write(self, vals):
        if "ezy_channel" in vals:
            for picking in self:
                picking_type = (
                    self.env["stock.picking.type"].browse(vals["picking_type_id"])
                    if vals.get("picking_type_id")
                    else picking.picking_type_id
                )
                self._ezy_check_fixed_channel(picking_type, vals["ezy_channel"])
        if "ezy_wms_state" in vals and not self._ezy_user_drives_wms():
            self._ezy_check_person_may_set(vals["ezy_wms_state"])
        if "ezy_wms_reception" in vals:
            vals = dict(vals, ezy_wms_reception=vals["ezy_wms_reception"] or False)
            # Behaviour 21: set once. A reception a transfer holds is never
            # changed nor cleared, by anyone; an empty one is set by the
            # connector only.
            changed = self.filtered(
                lambda picking: (picking.ezy_wms_reception or False) != vals["ezy_wms_reception"]
            )
            if changed.filtered("ezy_wms_reception") or (
                changed and not self._ezy_is_connector_writer()
            ):
                raise UserError(self._ezy_reception_error_message())
            if vals["ezy_wms_reception"]:
                for picking in self:
                    company_id = vals.get("company_id") or picking.company_id.id
                    picking._ezy_check_reception_free(vals["ezy_wms_reception"], company_id)
        if "ezy_hold" in vals and not vals["ezy_hold"]:
            self._ezy_check_hold_kept()
        if "ezy_supplier_delivery_note" in vals:
            self._ezy_check_supplier_delivery_note_may_change(vals["ezy_supplier_delivery_note"])
        entering_ready = (
            vals.get("ezy_wms_state") == "ready_for_logistics"
            and self.filtered(lambda picking: picking.ezy_wms_state != "ready_for_logistics")
        )
        result = super().write(vals)
        if entering_ready:
            # Behaviour 9 (ADR 0006): a transfer entering ready for logistics wakes
            # the connector once the transaction commits; a rolled-back write wakes
            # nobody.
            entering_ready._ezy_schedule_wakeup()
        return result

    def _ezy_set_channel(self, channel):
        """The bridge's own write of the channel when an operation type's fixed
        channel changes (ADR 0029, addendum 2026-12-13): past the guard of
        write(), which refuses that write to everyone else. A private method,
        so no caller reaches it over the API, and no context key opens it."""
        return super().write({"ezy_channel": channel})

    def _ezy_schedule_wakeup(self):
        wakeup = self.env["ezyflow.wakeup"]
        for picking in self:
            wakeup.schedule("stock.picking", picking.id, picking.company_id.id)

    def action_assign(self):
        # Behaviour 5: a frozen transfer is neither reserved nor unreserved.
        movable = self.filtered(lambda picking: not picking.ezy_is_frozen)
        if not movable:
            return True
        return super(StockPicking, movable).action_assign()

    def do_unreserve(self):
        movable = self.filtered(lambda picking: not picking.ezy_is_frozen)
        if not movable:
            return True
        return super(StockPicking, movable).do_unreserve()

    def button_validate(self):
        # Odoo 17 and later validate a transfer's reserved quantities as done
        # when nothing was written; 16 answers its immediate-transfer wizard.
        # The connector validates the same way on every series (ADR 0015): on
        # 16 its validation takes the reservation as done where no done
        # quantity is written, what the wizard's confirmation does.
        if release.version_info[0] < 17 and self._ezy_is_connector_transaction():
            for picking in self:
                moves = picking.move_ids.filtered(
                    lambda move: move.state not in ("done", "cancel") and not move.quantity_done
                )
                moves._set_quantities_to_reservation()
        return super().button_validate()

    def _register_hook(self):
        """Behaviour 20 (ADR 0047): a validation by the connector runs no
        outward step, whatever the company's settings say.

        Odoo's outward step when a transfer is done is one method,
        _send_confirmation_email: the confirmation email (stock), the
        confirmation SMS (stock_sms), the carrier's label and its check of the
        shipment (delivery; stock_delivery from 17), and whatever a carrier's
        own module adds there. Core has a switch for the SMS only (skip_sms,
        which the connector sends and which also skips stock_sms's one-time
        window), so the step is skipped whole for the connector user.

        An override in this class would not do it: stock_delivery installs
        itself, the bridge cannot depend on it (it does not exist on 16) and
        it loads after the bridge on 18 to 20, so its part of the step, the
        carrier's label, would run before the bridge is asked. The guard is
        therefore set on the model's registry class, above every module,
        each time the registry is built, and never removed: a rebuilt class
        gets a fresh guard, so there is no _unregister_hook. With the
        carrier's call goes what it wrote, the cost on the transfer and a
        real-cost delivery line on the order. A person's validation runs the step
        as Odoo wrote it; a rule the company wrote on the transfer is not
        this step and runs for the connector too."""
        result = super()._register_hook()
        model = type(self)
        outward_step = model._send_confirmation_email
        if not getattr(outward_step, "ezy_connector_guard", False):

            def _send_confirmation_email(pickings):
                if pickings._ezy_is_connector_transaction():
                    return None
                return outward_step(pickings)

            _send_confirmation_email.ezy_connector_guard = True
            model._send_confirmation_email = _send_confirmation_email
        return result

    def message_subscribe(self, partner_ids=None, subtype_ids=None):
        """Odoo 18's button_validate subscribes the validating user outside any
        context key; the connector user follows nothing (ADR 0012, behaviour
        10), so its own partner is dropped from a subscription it triggers."""
        if partner_ids and self._ezy_is_connector_transaction():
            partner_ids = [pid for pid in partner_ids if pid != self.env.user.partner_id.id]
            if not partner_ids:
                return True
        return super().message_subscribe(partner_ids=partner_ids, subtype_ids=subtype_ids)

    def action_ezy_offer_to_logistics(self):
        """The form button of behaviour 7: a person offers a transfer of a manual
        operation type. Goes through the same write guard as any other write."""
        self.write({"ezy_wms_state": "ready_for_logistics"})

    def _ezy_offer_on_assignment(self):
        """Behaviours 1 and 2: offer the transfers whose operation type is in auto
        mode and allows their channel, unless held, internal, or already in the
        hand-off. Called by the moves once they are reserved."""
        offered = self.filtered(lambda picking: picking._ezy_is_offered_on_assignment())
        if offered:
            # The bridge itself sets the state, not the person who happened to
            # trigger the reservation; the person guard does not apply.
            offered.sudo().write({"ezy_wms_state": "ready_for_logistics"})

    def _ezy_is_offered_on_assignment(self):
        self.ensure_one()
        picking_type = self.picking_type_id
        return (
            not self.ezy_wms_state
            and not self.ezy_hold
            and not self.ezy_wms_reception
            and picking_type.code != "internal"
            and picking_type.ezy_logistics_mode == "auto"
            and picking_type._ezy_offers_channel(self.ezy_channel)
        )

    @api.model
    def _ezy_user_drives_wms(self):
        """The connector user and administrators drive the WMS state and the
        lines of a frozen transfer; everyone else is a person the guards apply to."""
        user = self.env.user
        return (
            self.env.su
            or user.has_group("ezyflow_bridge.group_ezyflow_connector")
            or user.has_group("base.group_system")
        )

    def _ezy_check_person_may_set(self, state):
        """Behaviour 7: the one transition a person may make is empty to ready for
        logistics on a manual operation type, on a transfer that is neither held
        nor internal."""
        for picking in self:
            picking_type = picking.picking_type_id
            allowed = (
                state == "ready_for_logistics"
                and not picking.ezy_wms_state
                and not picking.ezy_hold
                and not picking.ezy_wms_reception
                and picking_type.code != "internal"
                and picking_type.ezy_logistics_mode == "manual"
            )
            if not allowed:
                raise UserError(self._ezy_state_error_message())

    @api.model
    def _ezy_state_error_message(self):
        return self.env._(
            "The WMS state is written by the EzyFlow connector. A person may only "
            "mark a transfer ready for logistics when its operation type is in "
            "manual mode, it is not held, and it is not an internal transfer."
        )

    def _ezy_check_hold_kept(self):
        """Behaviour 21 (ADR 0049 decision 5): the receipt of an unannounced
        reception stays held, so it is never offered to the WMS; nobody lifts
        its hold, the connector and administrators included."""
        booked = self.filtered("ezy_wms_reception")
        if booked:
            raise UserError(
                self.env._(
                    "%(picking)s is the receipt of goods the warehouse received with nothing "
                    "announced: it stays held, so it is never offered to the WMS.",
                    picking=booked[0].display_name,
                )
            )

    @api.model
    def _ezy_is_connector_writer(self):
        """The one writer of the warehouse reception: the connector group."""
        return self.env.user.has_group("ezyflow_bridge.group_ezyflow_connector")

    @api.model
    def _ezy_reception_error_message(self):
        return self.env._(
            "The warehouse reception is written once, by the EzyFlow connector, on a receipt "
            "it creates for goods received with nothing announced; nobody else may set it, "
            "and nobody may change or clear it."
        )

    def _ezy_check_supplier_delivery_note_may_change(self, note):
        """The supplier delivery note is frozen with the lines (ADR 0048): the
        warehouse was announced the note the receipt had when it was offered.
        The connector user and administrators are not bound; the note as it
        stands may be written again."""
        if self._ezy_user_drives_wms():
            return
        frozen = self.filtered(
            lambda picking: picking.ezy_is_frozen
            and (picking.ezy_supplier_delivery_note or False) != (note or False)
        )
        if not frozen:
            return
        picking = frozen[0]
        raise UserError(
            self.env._(
                "%(picking)s is frozen: its WMS state is '%(state)s', so the warehouse "
                "already has its supplier delivery note. Only the EzyFlow connector or "
                "an administrator may change it.",
                picking=picking.display_name,
                state=picking._fields["ezy_wms_state"].convert_to_export(
                    picking.ezy_wms_state, picking
                ),
            )
        )

    def _ezy_check_lines_may_change(self):
        """Behaviour 6: a person cannot change the lines of a frozen transfer;
        the connector user and administrators can. The error names the state."""
        if self._ezy_user_drives_wms():
            return
        frozen = self.filtered("ezy_is_frozen")
        if not frozen:
            return
        picking = frozen[0]
        raise UserError(
            self.env._(
                "%(picking)s is frozen: its WMS state is '%(state)s', so its lines "
                "belong to the WMS. Only the EzyFlow connector or an administrator "
                "may change them.",
                picking=picking.display_name,
                state=picking._fields["ezy_wms_state"].convert_to_export(
                    picking.ezy_wms_state, picking
                ),
            )
        )
