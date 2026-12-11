# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError

# The line content the WMS owns while a transfer is frozen (behaviour 6).
# Housekeeping Odoo writes on behalf of a person working the transfer header
# (dates, partner, state, picked) stays allowed: cancelling a transfer must
# still reach the WMS as a cancellation (S2, S8).
# The unit is product_uom on Odoo 19 and uom_id on Odoo 20 (ADR 0015): both
# names are listed, a series never sends the other one.
GUARDED_MOVE_FIELDS = frozenset(
    {
        "product_uom_qty",
        "quantity",
        "quantity_done",
        "product_id",
        "product_uom",
        "uom_id",
        "move_line_ids",
        "lot_ids",
    }
)


class StockMove(models.Model):
    """The reservation freeze (behaviour 5) and the offer on assignment
    (behaviour 1), both read through the move's picking (ADR 0003).

    The freeze stops the decisions to reserve or unreserve, never the quants'
    bookkeeping: a frozen move does not bypass reservation, so the quants give
    back what its lines reserved when they are validated, resized or unlinked
    (3.8.2: bypassing it left the validated quantities reserved)."""

    _inherit = "stock.move"

    # Information the warehouse gave about the units it shipped, whatever the
    # product's traceability: no lot, no quant, written by the connector only.
    # Outside GUARDED_MOVE_FIELDS: the freeze is not involved, and the
    # connector writes it on a done move too.
    ezy_shipped_serials = fields.Text(
        string="Shipped serial numbers",
        copy=False,
        help="The serial numbers the warehouse recorded on the units of this line as they "
        "shipped, one per line, written by the EzyFlow connector from the warehouse's "
        "shipped report. Information only: Odoo keeps no stock by them and the product's "
        "traceability is unchanged.",
    )
    # What the SN column of a transfer shows (3.23.0): the field above, and on
    # a component of a kit the serials of every component of that kit on the
    # transfer, so that any line of the kit reads them all. Display only, never
    # stored: the connector reads and writes the field above, per product.
    # Computed as the superuser, as the order line's field is: the kit is read
    # through the sales order line, whatever the reader's rights on it.
    ezy_shipped_serials_shown = fields.Text(
        string="Shipped serial numbers, the kit's included",
        compute="_compute_ezy_shipped_serials_shown",
        compute_sudo=True,
        help="The shipped serial numbers of this line and, on a component of a kit, those of "
        "every component of the kit on this transfer. Information only.",
    )

    @api.depends(
        "ezy_shipped_serials",
        "product_id",
        "sale_line_id.product_id",
        "picking_id.move_ids.ezy_shipped_serials",
        "picking_id.move_ids.product_id",
        "picking_id.move_ids.sale_line_id",
        "picking_id.move_ids.state",
    )
    def _compute_ezy_shipped_serials_shown(self):
        # Each kit is gathered once, whatever the number of its lines read.
        kits = {}
        for move in self:
            if not (move.picking_id and move._ezy_is_kit_component()):
                move.ezy_shipped_serials_shown = move.ezy_shipped_serials
                continue
            key = (move.picking_id.id, move.sale_line_id.id)
            if key not in kits:
                # The kit's components on this transfer: the moves of the same
                # sales order line that carry another product than the line's.
                # A cancelled one shipped nothing and lends no serial.
                line = move.sale_line_id
                components = move.picking_id.move_ids.filtered(
                    lambda other, line=line: other.sale_line_id == line
                    and other.state != "cancel"
                    and other._ezy_is_kit_component()
                )
                kits[key] = "\n".join(components._ezy_shipped_serials_named()) or False
            move.ezy_shipped_serials_shown = kits[key]

    def _ezy_is_kit_component(self):
        """A move that ships a component of a kit: its sales order line sells
        another product than the one it carries. The candidate rule the
        connector starts from; the bill is not read (no dependency on the
        manufacturing module), so a move whose product was changed away from
        its line's counts too."""
        self.ensure_one()
        line = self.sale_line_id
        return bool(line and line.product_id and line.product_id != self.product_id)

    def _ezy_shipped_serials_named(self):
        """The serials these moves hold, each once, sorted. Split on \\r and
        \\n only, as the connector does: splitlines() would also break on a
        form feed or a Unicode line separator."""
        return sorted(
            {
                serial.strip()
                for text in self.mapped("ezy_shipped_serials")
                if text
                for serial in re.split(r"[\r\n]", text)
                if serial.strip()
            }
        )

    def _action_assign(self, force_qty=False):
        movable = self._ezy_not_frozen()
        result = super(StockMove, movable)._action_assign(force_qty=force_qty)
        reserved = movable.filtered(lambda move: move.state in ("assigned", "partially_available"))
        reserved.picking_id._ezy_offer_on_assignment()
        return result

    def _action_cancel(self):
        # A cancelled move gives its reservation back, frozen or not: nobody
        # works on it any more. Core releases it through _do_unreserve, which
        # the freeze skips, and offers no switch for it (ADR 0011), so the
        # frozen moves' lines go here, all of them as core's would, before core
        # marks the moves cancelled (a cancelled line cannot be unlinked) and as
        # the superuser, so that the write guard (behaviour 6) leaves a person's
        # cancellation alone. When core refuses the cancellation (a done move),
        # the release goes back with it.
        cancelling = self._ezy_frozen().filtered(lambda move: move.state not in ("done", "cancel"))
        cancelling.move_line_ids.sudo().unlink()
        return super()._action_cancel()

    def _do_unreserve(self):
        return super(StockMove, self._ezy_not_frozen())._do_unreserve()

    def _trigger_assign(self):
        return super(StockMove, self._ezy_not_frozen())._trigger_assign()

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("ezy_shipped_serials") for vals in vals_list):
            self._ezy_check_may_write_shipped_serials()
        picking_ids = {vals["picking_id"] for vals in vals_list if vals.get("picking_id")}
        self.env["stock.picking"].browse(picking_ids)._ezy_check_lines_may_change()
        return super().create(vals_list)

    def write(self, vals):
        if "ezy_shipped_serials" in vals:
            self._ezy_check_may_write_shipped_serials()
        if GUARDED_MOVE_FIELDS.intersection(vals):
            self.picking_id._ezy_check_lines_may_change()
        return super().write(vals)

    def unlink(self):
        self.picking_id._ezy_check_lines_may_change()
        return super().unlink()

    def _ezy_check_may_write_shipped_serials(self):
        """Only the connector user, administrators and the superuser write the
        shipped serial numbers; the picking's test reads the environment only."""
        if not self.env["stock.picking"]._ezy_user_drives_wms():
            raise AccessError(
                self.env._(
                    "Only the EzyFlow connector writes the shipped serial numbers of a "
                    "transfer line."
                )
            )

    def _ezy_frozen(self):
        return self.filtered(lambda move: move.picking_id.ezy_is_frozen)

    def _ezy_not_frozen(self):
        return self - self._ezy_frozen()
