# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    # Eligibility is the legacy module's (ADR 0035): the bridge never offers a
    # transfer on a glued tenant, and the mode reads off everywhere.
    ezy_logistics_mode = fields.Selection(
        compute="_compute_ezy_logistics_mode_off",
        inverse="_inverse_ezy_logistics_mode_off",
        store=True,
        readonly=True,
    )

    @api.depends("code")
    def _compute_ezy_logistics_mode_off(self):
        for picking_type in self:
            picking_type.ezy_logistics_mode = "off"

    def _inverse_ezy_logistics_mode_off(self):
        # A write of another value lands as off.
        self._compute_ezy_logistics_mode_off()

    @api.constrains("ezy_fixed_channel")
    def _check_ezy_fixed_channel_unserved(self):
        # The legacy module owns the transfer's channel (ADR 0035), so the
        # bridge's fixed channel is not served on a glued tenant (ADR 0029,
        # addendum 2026-12-13). The form hides it with the logistics mode off.
        for picking_type in self.filtered("ezy_fixed_channel"):
            raise ValidationError(
                self.env._(
                    "%(name)s cannot fix a channel: on this database the legacy "
                    "logistics module owns the transfers' channel.",
                    name=picking_type.display_name,
                )
            )
