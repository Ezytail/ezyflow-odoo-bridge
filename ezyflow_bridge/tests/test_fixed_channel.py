# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import EzyflowBridgeCase, bridge_owned


@tagged("post_install", "-at_install")
@bridge_owned("the channel is the legacy module's; the glue refuses a fixed channel")
class TestFixedChannel(EzyflowBridgeCase):
    """Behaviour 3 with an operation type's fixed channel (ADR 0029, addendum
    2026-12-13): its transfers carry it in place of the order's, the allow-list
    is not read, a change moves only the open transfers not yet offered."""

    def test_a_transfer_carries_its_type_fixed_channel_and_the_order_keeps_its_own(self):
        self.out_type.ezy_fixed_channel = "MAQ"

        picking = self.confirm_order()

        self.assertEqual(picking.ezy_channel, "MAQ")
        self.assertEqual(picking.sale_id.ezy_channel, "WEB")

    def test_the_order_channel_changing_leaves_the_fixed_channel(self):
        self.out_type.ezy_fixed_channel = "MAQ"
        picking = self.confirm_order()

        picking.sale_id.ezy_channel = "PRO"

        self.assertEqual(picking.ezy_channel, "MAQ")

    def test_the_allow_list_is_not_read_on_a_type_with_a_fixed_channel(self):
        self.out_type.write(
            {"ezy_logistics_mode": "auto", "ezy_channels": "PRO", "ezy_fixed_channel": "MAQ"}
        )
        picking = self.confirm_order()

        picking.action_assign()

        self.assertEqual(picking.ezy_wms_state, "ready_for_logistics")
        self.assertEqual(picking.ezy_channel, "MAQ")

    def test_without_a_fixed_channel_the_allow_list_still_holds(self):
        self.out_type.write({"ezy_logistics_mode": "auto", "ezy_channels": "PRO"})
        picking = self.confirm_order()

        picking.action_assign()

        self.assertFalse(picking.ezy_wms_state)

    def test_setting_it_moves_the_open_transfers_not_yet_offered_only(self):
        self.out_type.ezy_logistics_mode = "manual"
        open_picking = self.confirm_order()
        offered = self.confirm_order()
        offered.action_assign()
        offered.with_user(self.warehouse_user).write({"ezy_wms_state": "ready_for_logistics"})
        done = self.confirm_order()
        done.action_assign()
        self.validate(done)
        self.assertEqual(done.state, "done")

        self.out_type.ezy_fixed_channel = "MAQ"

        self.assertEqual(open_picking.ezy_channel, "MAQ")
        self.assertEqual(offered.ezy_channel, "WEB", "already sent with WEB")
        self.assertEqual(done.ezy_channel, "WEB")
        # A later change of the order's channel leaves an offered one alone too.
        offered.sale_id.ezy_channel = "PRO"
        self.assertEqual(offered.ezy_channel, "WEB")

    def test_clearing_it_gives_the_open_transfers_their_order_channel_back(self):
        self.out_type.ezy_fixed_channel = "MAQ"
        picking = self.confirm_order()
        self.assertEqual(picking.ezy_channel, "MAQ")

        self.out_type.ezy_fixed_channel = False

        self.assertEqual(picking.ezy_channel, "WEB")

    def test_a_person_cannot_change_the_channel_of_such_a_transfer(self):
        self.out_type.ezy_fixed_channel = "MAQ"
        picking = self.confirm_order()

        with self.assertRaises(UserError):
            picking.with_user(self.warehouse_user).write({"ezy_channel": "WEB"})
        with self.assertRaises(UserError):
            picking.with_user(self.warehouse_user).write({"ezy_channel": False})
        picking.with_user(self.warehouse_user).write({"ezy_channel": "MAQ"})

        self.assertEqual(picking.ezy_channel, "MAQ")

    def test_a_transfer_created_with_another_channel_is_refused(self):
        self.out_type.ezy_fixed_channel = "MAQ"

        with self.assertRaises(UserError):
            self._create_picking(picking_type_id=self.out_type.id, ezy_channel="WEB")

    def test_the_fixed_channel_is_a_channel_code(self):
        with self.assertRaises(ValidationError):
            self.out_type.ezy_fixed_channel = "maq"
        self.assertFalse(self.out_type.ezy_fixed_channel)

    def test_a_context_key_opens_no_way_past_the_refusal(self):
        self.out_type.ezy_fixed_channel = "MAQ"
        picking = self.confirm_order()

        with self.assertRaises(UserError):
            picking.with_user(self.warehouse_user).with_context(
                ezy_fixed_channel_write=True
            ).write({"ezy_channel": "WEB"})

        self.assertEqual(picking.ezy_channel, "MAQ")

    def _create_picking(self, **values):
        return self.env["stock.picking"].create(
            {
                "partner_id": self.customer.id,
                "location_id": self.out_type.default_location_src_id.id,
                "location_dest_id": self.customer.property_stock_customer.id,
                **values,
            }
        )

    def test_a_transfer_created_with_an_empty_channel_takes_the_fixed_one(self):
        self.out_type.ezy_fixed_channel = "MAQ"

        picking = self._create_picking(picking_type_id=self.out_type.id, ezy_channel=False)

        self.assertEqual(picking.ezy_channel, "MAQ")

    def test_the_type_from_the_context_default_is_checked_too(self):
        self.out_type.ezy_fixed_channel = "MAQ"
        pickings = self.env["stock.picking"].with_context(default_picking_type_id=self.out_type.id)

        with self.assertRaises(UserError):
            pickings.create(
                {
                    "partner_id": self.customer.id,
                    "location_id": self.out_type.default_location_src_id.id,
                    "location_dest_id": self.customer.property_stock_customer.id,
                    "ezy_channel": "WEB",
                }
            )

    def test_clearing_it_leaves_a_transfer_without_an_order_without_a_channel(self):
        self.out_type.ezy_fixed_channel = "MAQ"
        picking = self._create_picking(picking_type_id=self.out_type.id)
        self.assertEqual(picking.ezy_channel, "MAQ")

        self.out_type.ezy_fixed_channel = False

        self.assertFalse(picking.ezy_channel)
