# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .contract import LOGISTICS_MODES, check_channel_codes
from .wms_constraints import (
    PICKING_NAME_ALPHABET,
    PICKING_NAME_LIMIT,
    PICKING_NAME_PATTERN,
    binds,
)

# The operation types whose transfers reach the WMS under their own name.
OFFERED_CODES = ("incoming", "outgoing")

# The fields of an operation type that decide whether, and under which name, its
# next transfer reaches the WMS.
PICKING_NAME_FIELDS = frozenset(
    ("ezy_logistics_mode", "code", "sequence_id", "sequence_code", "company_id")
)


class StockPickingType(models.Model):
    """The per-warehouse switch (ADR 0002): whether an operation type offers its
    pickings to the WMS, and for which channels; and the channel it may fix for
    its own pickings (ADR 0029, addendum 2026-12-13)."""

    _inherit = "stock.picking.type"

    ezy_logistics_mode = fields.Selection(
        LOGISTICS_MODES,
        string="Logistics mode",
        default="off",
        required=True,
        help="Whether the transfers of this operation type are offered to the WMS: "
        "never, as soon as they are reserved, or only when a person marks them "
        "ready for logistics. Internal transfers are never offered.",
    )
    ezy_channels = fields.Char(
        string="Channel allow-list",
        help="Comma-separated channel codes (such as WEB,PRO,B2B; capital letters, "
        "digits, hyphens, underscores) this operation type may offer to the WMS. "
        "Empty: every channel. A transfer whose channel is not listed stays in Odoo. "
        "Not read when the operation type has a fixed channel.",
    )
    ezy_fixed_channel = fields.Char(
        string="Fixed channel",
        help="A channel code (such as MAQ) every transfer of this operation type "
        "carries in place of its sales order's, the channel the WMS receives. The "
        "channel allow-list is then not read: every transfer of the type is offered. "
        "Empty: a transfer carries its order's channel. Changing it moves the open "
        "transfers not yet offered to the WMS; the others keep their channel.",
    )

    @api.constrains("ezy_channels")
    def _check_ezy_channels(self):
        # Each code as a person typed it, so a lower-case code is refused like
        # on the channel field; the comparison in _ezy_offers_channel stays
        # case-tolerant.
        for picking_type in self:
            codes = [code.strip() for code in (picking_type.ezy_channels or "").split(",")]
            check_channel_codes(
                self.env, [code for code in codes if code], picking_type.display_name
            )

    @api.constrains("ezy_fixed_channel")
    def _check_ezy_fixed_channel(self):
        # As a person typed it, like the transfer's channel (ADR 0029).
        for picking_type in self.filtered("ezy_fixed_channel"):
            check_channel_codes(
                self.env, [picking_type.ezy_fixed_channel], picking_type.display_name
            )

    @api.model_create_multi
    def create(self, vals_list):
        picking_types = super().create(vals_list)
        picking_types._check_ezy_picking_name()
        return picking_types

    def write(self, vals):
        # Behaviour 8 (ADR 0017): checked when a field that decides the next
        # reference is written, like every other figure. Core stock rewrites the
        # sequence prefix inside its own write when the sequence code changes, so
        # the check runs once the whole write is done; a prefix edited on the
        # sequence itself is checked by ir.sequence.
        moved = self.browse()
        if "ezy_fixed_channel" in vals:
            # A transfer whose channel is still to compute (created in this
            # transaction) computes it under the setting it was created with,
            # before the setting changes.
            self.env["stock.picking"].flush_model(["ezy_channel"])
            moved = self.filtered(
                lambda picking_type: picking_type.ezy_fixed_channel
                != (vals["ezy_fixed_channel"] or False)
            )
        result = super().write(vals)
        if PICKING_NAME_FIELDS.intersection(vals):
            self._check_ezy_picking_name()
        if moved:
            moved._ezy_apply_fixed_channel()
        return result

    def _ezy_apply_fixed_channel(self):
        """Behaviour 3 (ADR 0029, addendum 2026-12-13): the open transfers of these
        types not yet offered to the WMS take the type's fixed channel, or their
        order's back when it is cleared (none for a transfer without a sales
        order). An offered, done or cancelled transfer keeps the channel it has,
        so nothing already sent is republished."""
        pickings = (
            self.env["stock.picking"]
            .sudo()
            .search(
                [
                    ("picking_type_id", "in", self.ids),
                    ("ezy_wms_state", "=", False),
                    ("state", "not in", ("done", "cancel")),
                ]
            )
        )
        by_channel = {}
        for picking in pickings:
            channel = (
                picking.picking_type_id.ezy_fixed_channel or picking.sale_id.ezy_channel or False
            )
            if picking.ezy_channel != channel:
                by_channel.setdefault(channel, pickings.browse())
                by_channel[channel] |= picking
        for channel, group in by_channel.items():
            group._ezy_set_channel(channel)

    def _check_ezy_picking_name(self):
        """Refuse a receipt or delivery type in logistics mode whose sequence would
        give the next transfer a name Reflex refuses: longer than 20 characters
        or outside its alphabet. The example in the message is that next name."""
        for picking_type in self:
            if (
                picking_type.ezy_logistics_mode == "off"
                or picking_type.code not in OFFERED_CODES
                or not picking_type.sequence_id
                or not binds(self.env, picking_type.company_id, "ezy_wms_picking_name")
            ):
                continue
            example = picking_type._ezy_next_picking_name()
            if len(example) > PICKING_NAME_LIMIT or not PICKING_NAME_PATTERN.fullmatch(example):
                raise ValidationError(
                    self.env._(
                        "%(field)s of %(name)s would give its next transfer the reference "
                        "%(example)s; the WMS accepts at most %(limit)s characters of "
                        "%(alphabet)s. Shorten the sequence prefix or turn the logistics "
                        "mode off.",
                        field=picking_type._fields["sequence_id"].get_description(self.env)[
                            "string"
                        ],
                        name=picking_type.display_name,
                        example=example,
                        limit=PICKING_NAME_LIMIT,
                        alphabet=PICKING_NAME_ALPHABET,
                    )
                )

    def _ezy_next_picking_name(self):
        """The name the sequence would give the next transfer, without drawing it."""
        self.ensure_one()
        sequence = self.sequence_id.sudo()
        return sequence.get_next_char(sequence.number_next_actual)

    def _ezy_channel_allow_list(self):
        """The allow-list as a list of codes; empty when every channel is allowed."""
        self.ensure_one()
        # Compared exactly: the constraint refuses a code outside the shape, so
        # no stored allow-list holds a lower-case entry (before 3.10.0 the
        # selection did the same). ADR 0029.
        codes = (self.ezy_channels or "").split(",")
        return [code.strip() for code in codes if code.strip()]

    def _ezy_offers_channel(self, channel):
        """Whether a transfer of this channel may be offered (behaviour 1)."""
        self.ensure_one()
        if self.ezy_fixed_channel:
            # Every transfer of the type carries the fixed channel; the
            # allow-list is not read (ADR 0029, addendum 2026-12-13).
            return True
        allowed = self._ezy_channel_allow_list()
        return not allowed or channel in allowed
