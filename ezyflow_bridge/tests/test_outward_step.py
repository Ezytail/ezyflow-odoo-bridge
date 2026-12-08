# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
import threading
from unittest.mock import patch

from odoo import release
from odoo.tests import tagged

from .common import EzyflowBridgeCase, bridge_owned

# The company's SMS choice: a field of stock_sms on 18, a text-confirmation
# selection from Odoo 19 (ADR 0015).
SMS_FIELD = (
    "stock_text_confirmation" if release.version_info[0] >= 19 else "stock_move_sms_validation"
)
CARRIER_CHECK = "_check_carrier_details_compliance"


@tagged("post_install", "-at_install")
@bridge_owned(
    "the enterprise line's validation sends its own confirmation text",
    module="sale_stock_delivery_state",
)
class TestOutwardStep(EzyflowBridgeCase):
    """Behaviour 20 (ADR 0047): when a transfer is validated Odoo runs an
    outward step, the confirmation email and SMS to the customer, the carrier's
    label and its check of the shipment. A validation by the connector runs
    none of it, whatever the company's settings say; a person's runs it all.

    The company here asks for everything: email confirmation on, SMS
    confirmation on, a carrier that creates the shipment. stock_sms skips its
    window and its text under test, so these tests lift that and stub the
    sending, as they stub the carrier."""

    def setUp(self):
        super().setUp()
        self.assertIn(
            "has_received_warning_stock_sms",
            self.env["res.company"]._fields,
            "stock_sms is installed with stock and sms on every supported series",
        )
        self.company.write(
            {
                "stock_move_email_validation": True,
                SMS_FIELD: True,
                "has_received_warning_stock_sms": False,
            }
        )
        self.out_type.print_label = True
        self.carrier = self.env["delivery.carrier"].create(
            {
                "name": "Creates the shipment",
                "delivery_type": "fixed",
                "integration_level": "rate_and_ship",
                "product_id": self.env["product.product"]
                .create({"name": "Shipping", "type": "service"})
                .id,
            }
        )
        # Odoo 19 reads odoo.modules.module.current_test, 18 and 16 the
        # thread's testing flag and the registry's test mode. Both are lifted
        # so the step runs as live.
        if release.version_info[0] >= 19:
            self.startPatcher(patch("odoo.modules.module.current_test", None))
        else:
            self.startPatcher(patch.object(threading.current_thread(), "testing", False))
            self.startPatcher(
                patch.object(type(self.env.registry), "in_test_mode", lambda _self: False)
            )
        picking_class = type(self.env["stock.picking"])
        self.texted = self.startPatcher(
            patch.object(picking_class, "_message_sms_with_template")
        )
        # The carrier is watched where Odoo wrote it, below the bridge's own
        # methods: the call that creates the shipment, and the check of the
        # shipment, a method of its own up to Odoo 19.
        self.shipped = self.startPatcher(
            patch.object(
                type(self.env["delivery.carrier"]),
                "send_shipping",
                return_value=[{"exact_price": 0.0, "tracking_number": "CARRIER-1"}],
            )
        )
        owner = next(
            (
                klass
                for klass in picking_class.__mro__
                if CARRIER_CHECK in vars(klass) and "ezyflow_bridge" not in klass.__module__
            ),
            None,
        )
        self.checked = self.startPatcher(patch.object(owner, CARRIER_CHECK)) if owner else None

    def prepared_delivery(self, wms_state=None):
        picking = self.confirm_order()
        picking.action_assign()
        picking.carrier_id = self.carrier
        if wms_state:
            self.set_wms_state(picking, wms_state)
        picking.move_ids.write(self.done(5))
        return picking

    def customer_messages(self, picking):
        # The confirmation email is posted as a discussion; a tracking line or
        # a log note is a note.
        discussion = self.env.ref("mail.mt_comment")
        return picking.sudo().message_ids.filtered(
            lambda message: message.subtype_id == discussion
        )

    def test_a_validation_by_the_connector_runs_no_outward_step(self):
        picking = self.prepared_delivery("preparation_to_do")

        # What the connector sends: Odoo's own switches, skip_sms among them.
        result = (
            picking.with_user(self.connector_user)
            .with_context(skip_backorder=True, skip_sms=True)
            .button_validate()
        )

        self.assertIs(result, True)
        self.assertEqual(picking.state, "done")
        self.assertFalse(self.customer_messages(picking), "no confirmation email")
        self.texted.assert_not_called()
        self.shipped.assert_not_called()
        if self.checked:
            self.checked.assert_not_called()
        self.assertFalse(picking.carrier_tracking_ref, "Odoo asked the carrier for nothing")

    def test_the_connector_leaves_the_company_as_it_was(self):
        picking = self.prepared_delivery("preparation_to_do")

        picking.with_user(self.connector_user).with_context(
            skip_backorder=True, skip_sms=True
        ).button_validate()

        self.assertFalse(
            self.company.has_received_warning_stock_sms,
            "the window stays for the first person who validates",
        )
        self.assertTrue(self.company[SMS_FIELD], "the company's SMS choice stays")
        self.assertTrue(self.company.stock_move_email_validation, "and its email choice")

    def test_a_person_still_gets_the_sms_window(self):
        picking = self.prepared_delivery()

        action = (
            picking.with_user(self.warehouse_user)
            .with_context(skip_backorder=True)
            .button_validate()
        )

        self.assertEqual(action["res_model"], "confirm.stock.sms")
        self.assertNotEqual(picking.state, "done")

    def test_a_validation_by_a_person_runs_the_outward_step(self):
        self.company.has_received_warning_stock_sms = True
        picking = self.prepared_delivery()

        picking.with_user(self.warehouse_user).with_context(
            skip_backorder=True
        ).button_validate()

        self.assertEqual(picking.state, "done")
        self.assertTrue(self.customer_messages(picking), "the confirmation email")
        self.texted.assert_called_once()
        self.shipped.assert_called_once()
        if self.checked:
            self.checked.assert_called_once()

    def test_a_receipt_validated_by_the_connector_is_done(self):
        receipt = self.create_picking(self.in_type, self.supplier_location, self.stock_location)
        receipt.move_ids.write(self.done(5))

        receipt.with_user(self.connector_user).with_context(skip_sms=True).button_validate()

        self.assertEqual(receipt.state, "done")
        self.shipped.assert_not_called()
