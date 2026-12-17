# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
from lxml import etree
from psycopg2 import IntegrityError

from odoo import Command, release
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import EzyflowBridgeCase


class UnannouncedReceiptCase(EzyflowBridgeCase):
    """What the connector sends for an unannounced reception."""

    def _create(self, reception="D01-2026-17", user=None, company=None, **values):
        """What the connector sends: one held receipt, no partner, from the vendor
        location, its moves at the received quantities, the reception set."""
        company = company or self.company
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
        in_type = warehouse.in_type_id
        destination = in_type.default_location_dest_id
        pickings = self.env["stock.picking"].with_user(user or self.connector_user)
        return pickings.with_company(company).create(
            {
                "picking_type_id": in_type.id,
                "company_id": company.id,
                "location_id": self.supplier_location.id,
                "location_dest_id": destination.id,
                "origin": "REC-0042",
                "ezy_hold": True,
                "ezy_wms_reception": reception,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            **self.move_name(),
                            "product_uom_qty": 3,
                            "location_id": self.supplier_location.id,
                            "location_dest_id": destination.id,
                            "company_id": company.id,
                        }
                    )
                ],
                **values,
            }
        )


@tagged("post_install", "-at_install")
class TestUnannouncedReceipt(UnannouncedReceiptCase):
    """Behaviour 21 (ADR 0049): the receipt the connector creates for goods
    the warehouse received with nothing announced keeps the warehouse
    reception, set once and once per company; nobody changes it; the receipt
    is born held and its hold is never lifted, and the connector confirms and
    validates it as any receipt."""

    def test_the_connector_creates_confirms_and_validates_a_held_receipt_never_offered(self):
        self.in_type.ezy_logistics_mode = "auto"
        picking = self._create()
        as_connector = picking.with_user(self.connector_user)

        as_connector.action_confirm()

        self.assertEqual(picking.state, "assigned")
        self.assertTrue(picking.ezy_hold)
        self.assertFalse(picking.partner_id)
        self.assertEqual(picking.ezy_wms_reception, "D01-2026-17")
        as_connector.write({"move_ids": [(1, picking.move_ids.id, self.done(3))]})
        as_connector.with_context(skip_backorder=True, skip_sms=True).button_validate()
        self.assertEqual(picking.state, "done")

    def test_a_reception_is_booked_once_per_company(self):
        first = self._create()
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._create()
        unset = self._create(False)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            unset.with_user(self.connector_user).write({"ezy_wms_reception": "D01-2026-17"})
        other = self.env["res.company"].create({"name": "Other company"})
        self.connector_user.write({"company_ids": [Command.link(other.id)]})
        self.assertEqual(self._create(company=other).ezy_wms_reception, "D01-2026-17")
        self.assertEqual(first.ezy_wms_reception, "D01-2026-17")

    def test_the_database_guards_the_reception_and_empty_values_never_collide(self):
        self.env.cr.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = "
            "'stock_picking_ezy_wms_reception_company_uniq'"
        )
        [(definition,)] = self.env.cr.fetchall()
        self.assertIn("UNIQUE", definition)
        self.assertIn("ezy_wms_reception IS NOT NULL", definition)
        first = self._create()
        second = self._create("D01-2026-18")
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"), self.cr.savepoint():
            self.env.cr.execute(
                "UPDATE stock_picking SET ezy_wms_reception = %s WHERE id = %s",
                (first.ezy_wms_reception, second.id),
            )
        # Transfers without a reception, empty or unset, never collide.
        for reception in (False, "", False):
            self.assertFalse(self._create(reception).ezy_wms_reception)

    def test_its_hold_cannot_be_lifted_by_anyone(self):
        picking = self._create()
        for user in (self.connector_user, self.admin_user, self.warehouse_user):
            with self.assertRaises(UserError), self.cr.savepoint():
                picking.with_user(user).write({"ezy_hold": False})
        self.assertTrue(picking.ezy_hold)

    def test_the_hold_reads_read_only_on_the_form_of_such_a_receipt(self):
        arch = etree.fromstring(
            self.env["stock.picking"].get_views([(False, "form")])["views"]["form"]["arch"]
        )
        [hold] = arch.xpath("//field[@name='ezy_hold']")
        modifier = (
            hold.get("readonly") if release.version_info[0] >= 17 else hold.get("attrs") or ""
        )
        if release.version_info[0] < 17:
            # 16 turns attrs into the modifiers attribute when it renders the view.
            modifier = modifier or hold.get("modifiers") or ""
        self.assertIn("ezy_wms_reception", modifier)

    def test_it_is_set_once_by_the_connector_and_never_changed_by_anyone(self):
        for user in (self.warehouse_user, self.admin_user):
            with self.assertRaises(UserError), self.cr.savepoint():
                self._create(user=user)
        picking = self._create()
        for user in (self.warehouse_user, self.admin_user, self.connector_user):
            for value in ("OTHER", False):
                with self.assertRaises(UserError), self.cr.savepoint():
                    picking.with_user(user).write({"ezy_wms_reception": value})
        self.assertEqual(picking.ezy_wms_reception, "D01-2026-17")
        # The same value written again changes nothing and passes.
        picking.with_user(self.connector_user).write({"ezy_wms_reception": "D01-2026-17"})
        # Empty to a value: the connector only.
        unset = self._create(False)
        with self.assertRaises(UserError), self.cr.savepoint():
            unset.with_user(self.admin_user).write({"ezy_wms_reception": "D01-2026-19"})
        unset.with_user(self.connector_user).write({"ezy_wms_reception": "D01-2026-19"})
        self.assertEqual(unset.ezy_wms_reception, "D01-2026-19")

    def test_a_receipt_created_with_a_reception_is_born_held(self):
        self.assertTrue(self._create(ezy_hold=False).ezy_hold)

    def test_the_duplicate_is_judged_in_the_company_of_the_operation_type(self):
        other = self.env["res.company"].create({"name": "Other company"})
        self.connector_user.write({"company_ids": [Command.link(other.id)]})
        self._create(company=other)
        other_type = (
            self.env["stock.warehouse"].search([("company_id", "=", other.id)], limit=1).in_type_id
        )
        pickings = (
            self.env["stock.picking"]
            .with_user(self.connector_user)
            .with_context(allowed_company_ids=[self.company.id, other.id])
        )
        with self.assertRaises(ValidationError), self.cr.savepoint():
            pickings.create(
                {
                    "picking_type_id": other_type.id,
                    "location_id": self.supplier_location.id,
                    "location_dest_id": other_type.default_location_dest_id.id,
                    "ezy_wms_reception": "D01-2026-17",
                }
            )

    def test_a_copy_does_not_carry_it_and_the_field_is_searchable(self):
        picking = self._create()

        self.assertFalse(picking.copy().ezy_wms_reception)
        found = self.env["stock.picking"].search([("ezy_wms_reception", "=", "D01-2026-17")])
        self.assertEqual(found, picking)


@tagged("post_install", "-at_install")
class TestUnannouncedReceiptNeverOffered(UnannouncedReceiptCase):
    """Behaviour 21 with behaviour 2: neither Odoo on assignment nor a person
    offers the receipt of an unannounced reception; under the legacy glue
    neither does the legacy module (its moves read not concerned)."""

    def test_an_auto_type_does_not_offer_it_on_assignment(self):
        self.in_type.ezy_logistics_mode = "auto"
        picking = self._create()

        picking.with_user(self.connector_user).action_confirm()

        self.assertEqual(picking.state, "assigned")
        self.assertFalse(picking.ezy_wms_state, "a held receipt is never offered")

    def test_a_person_cannot_offer_it_on_a_manual_type(self):
        self.in_type.ezy_logistics_mode = "manual"
        picking = self._create()
        picking.action_confirm()

        with self.assertRaises(UserError), self.cr.savepoint():
            picking.with_user(self.warehouse_user).action_ezy_offer_to_logistics()
        self.assertFalse(picking.ezy_wms_state)
