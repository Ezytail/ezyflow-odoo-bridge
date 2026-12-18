# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
from lxml import etree

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.ezyflow_bridge.models.contract import FROZEN_WMS_STATES

from .common import EzyflowBridgeCase, bridge_owned


@tagged("post_install", "-at_install")
class TestSupplierDeliveryNote(EzyflowBridgeCase):
    """The supplier delivery note of a receipt (ADR 0048, behaviour 6): at most
    10 characters, not copied, not tracked, frozen with the lines."""

    def setUp(self):
        super().setUp()
        self.receipt = self.create_picking(
            self.in_type, self.supplier_location, self.stock_location
        )

    def test_ten_characters_are_kept(self):
        self.receipt.with_user(self.warehouse_user).ezy_supplier_delivery_note = "BL-0012345"

        self.assertEqual(self.receipt.ezy_supplier_delivery_note, "BL-0012345")

    def test_eleven_characters_are_refused_whoever_writes(self):
        for user in (self.warehouse_user, self.connector_user):
            with self.assertRaises(ValidationError):
                self.receipt.with_user(user).write({"ezy_supplier_delivery_note": "BL-00123456"})
        self.assertFalse(self.receipt.ezy_supplier_delivery_note)

    def test_the_connector_and_an_administrator_change_it_on_a_frozen_receipt(self):
        self.set_wms_state(self.receipt, "sent_to_logistics")

        self.receipt.with_user(self.connector_user).ezy_supplier_delivery_note = "BL-2"
        self.assertEqual(self.receipt.ezy_supplier_delivery_note, "BL-2")
        self.receipt.with_user(self.admin_user).ezy_supplier_delivery_note = "BL-3"
        self.assertEqual(self.receipt.ezy_supplier_delivery_note, "BL-3")

    def test_a_person_keys_it_until_the_receipt_is_frozen(self):
        self.set_wms_state(self.receipt, "ready_for_logistics")

        self.receipt.with_user(self.warehouse_user).ezy_supplier_delivery_note = "BL-1"

        self.assertEqual(self.receipt.ezy_supplier_delivery_note, "BL-1")

    def test_it_is_not_copied(self):
        self.receipt.ezy_supplier_delivery_note = "BL-1"

        self.assertFalse(self.receipt.copy().ezy_supplier_delivery_note)

    def test_it_is_not_tracked_in_the_chatter(self):
        self.env.flush_all()
        self.env.cr.precommit.run()
        messages = self.env["mail.message"]
        domain = [("model", "=", "stock.picking"), ("res_id", "=", self.receipt.id)]
        before = messages.search_count(domain)

        self.receipt.with_user(self.warehouse_user).ezy_supplier_delivery_note = "BL-1"
        self.env.flush_all()
        self.env.cr.precommit.run()

        self.assertEqual(messages.search_count(domain), before)

    def test_the_form_shows_it_after_the_source_document_on_a_receipt_only(self):
        views = self.env["stock.picking"].get_views([(False, "form")])
        arch = etree.fromstring(views["views"]["form"]["arch"])

        [field] = arch.xpath("//field[@name='ezy_supplier_delivery_note']")
        self.assertTrue(field.getparent().xpath("field[@name='origin']"))
        # The modifier as the series writes it: direct from 17, attrs or the
        # computed modifiers on 16.
        modifiers = " ".join(field.get(key) or "" for key in ("invisible", "attrs", "modifiers"))
        self.assertIn("incoming", modifiers)


@tagged("post_install", "-at_install")
@bridge_owned("the legacy write guard stands in front of the bridge freeze for people")
class TestSupplierDeliveryNoteFreeze(EzyflowBridgeCase):
    """A person cannot change the note of a frozen receipt (ADR 0048); with the
    legacy module its own guard refuses any write of a person first."""

    def setUp(self):
        super().setUp()
        self.receipt = self.create_picking(
            self.in_type, self.supplier_location, self.stock_location
        )

    def test_a_frozen_receipt_refuses_a_person_change(self):
        self.receipt.ezy_supplier_delivery_note = "BL-1"
        for state in FROZEN_WMS_STATES:
            self.set_wms_state(self.receipt, state)

            with self.assertRaises(UserError, msg=state):
                self.receipt.with_user(self.warehouse_user).write(
                    {"ezy_supplier_delivery_note": "BL-2"}
                )
            with self.assertRaises(UserError, msg=state):
                self.receipt.with_user(self.warehouse_user).write(
                    {"ezy_supplier_delivery_note": False}
                )
            # The value it holds may be written again, as a form save of
            # another field may send it.
            self.receipt.with_user(self.warehouse_user).write(
                {"ezy_supplier_delivery_note": "BL-1"}
            )
        self.assertEqual(self.receipt.ezy_supplier_delivery_note, "BL-1")
