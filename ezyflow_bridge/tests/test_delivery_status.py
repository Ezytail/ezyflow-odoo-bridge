# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
from odoo.tests import tagged

from .common import EzyflowBridgeCase, bridge_owned


@tagged("post_install", "-at_install")
@bridge_owned(
    "the OCA delivery state and the legacy module own the order's delivery status",
    module="sale_stock_delivery_state",
)
class TestDeliveryStatus(EzyflowBridgeCase):
    """Behaviour 7: the sales order's delivery status shows the WMS values."""

    def two_pickings(self):
        """An order with two transfers: its delivery and a second one linked to
        it by hand, the way a transfer created outside the order is attached
        through the Sales Order field (a backorder is the everyday case)."""
        first = self.confirm_order()
        order = first.sale_id
        second = self.create_picking(
            self.out_type, self.stock_location, first.location_dest_id, quantity=1
        )
        second.sale_id = order
        self.assertEqual(len(order.picking_ids), 2)
        return first, second, order

    def test_without_wms_state_odoo_s_own_value_stands(self):
        _pick, _ship, order = self.two_pickings()

        self.assertEqual(order.delivery_status, "pending")

    def test_refused_wins_over_preparation_to_do(self):
        pick, ship, order = self.two_pickings()

        self.set_wms_state(ship, "preparation_to_do")
        self.set_wms_state(pick, "refused_by_logistics")
        self.assertEqual(order.delivery_status, "refused_by_logistics")

        self.set_wms_state(pick, "cancelled_by_logistics")
        self.assertEqual(order.delivery_status, "cancelled_by_logistics")

    def test_a_return_of_the_order_does_not_speak(self):
        # A return keeps the order: closed by the warehouse it carries the
        # last state too, and the order would read Shipped for goods coming back.
        if self.env["ir.module.module"].search_count(
            [("name", "=", "ezyflow_bridge_legacy_glue"), ("state", "=", "installed")]
        ):
            self.skipTest("the legacy module computes the order's status from every transfer")
        pick, _ship, order = self.two_pickings()
        self.set_wms_state(pick, "preparation_to_do")
        back = self.create_picking(self.in_type, pick.location_dest_id, self.stock_location)
        back.sale_id = order
        self.assertIn(back, order.picking_ids)

        self.set_wms_state(back, "shipped")
        self.assertEqual(order.delivery_status, "preparation_to_do")

        self.set_wms_state(back, "refused_by_logistics")
        self.assertEqual(order.delivery_status, "preparation_to_do")

    def test_the_order_keeps_the_delivery_s_word_for_the_last_state(self):
        # The order follows its deliveries only: Shipped there, whatever the
        # transfer's own label for the same key.
        labels = dict(
            self.env["sale.order"]
            .with_context(lang="en_US")
            ._fields["delivery_status"]
            ._description_selection(self.env)
        )

        self.assertEqual(labels["shipped"], "Shipped")

    def test_otherwise_the_transfer_touched_last_speaks(self):
        pick, ship, order = self.two_pickings()

        self.set_wms_state(pick, "shipped")
        self.assertEqual(order.delivery_status, "shipped")

        self.set_wms_state(ship, "sent_to_logistics")
        self.assertEqual(order.delivery_status, "sent_to_logistics")

        self.set_wms_state(ship, "shipped")
        self.assertEqual(order.delivery_status, "shipped")
