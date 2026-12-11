# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
from lxml import etree

from odoo import release
from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import new_test_user, tagged

from .common import EzyflowBridgeCase


@tagged("post_install", "-at_install")
class TestShippedSerials(EzyflowBridgeCase):
    """Behaviour 17: the shipped serial numbers of a transfer line, written by
    the connector on an open or a done delivery, refused to a person, gathered
    per sales order line from its done deliveries, never copied. Shown under
    the heading SN when the Shipped serial numbers setting is on, hidden
    until then; on a component of a kit the column reads the serials of every
    component of the kit on the transfer. The same on every series (ADR 0015)."""

    GROUP = "ezyflow_bridge.group_ezy_shipped_serials"

    def _shown(self, model, user):
        """The shipped serials fields a person meets on a model's form, the
        lines' list and form included: what the view keeps for that person. A
        transfer's column reads the computed field, the kit's serials included."""
        views = self.env[model].with_user(user).get_views([(False, "form")])
        arch = etree.fromstring(views["views"]["form"]["arch"])
        self.assertFalse(
            model == "stock.picking" and arch.xpath("//field[@name='ezy_shipped_serials']"),
            "the transfer shows the computed field only",
        )
        names = "@name='ezy_shipped_serials' or @name='ezy_shipped_serials_shown'"
        return [
            node
            for node in arch.xpath(f"//field[{names}]")
            if node.get("invisible") not in ("1", "True")
            and node.get("column_invisible") not in ("1", "True")
        ]

    def _show_serials(self, shown):
        settings = self.env["res.config.settings"].with_user(self.admin_user)
        settings.create({"group_ezy_shipped_serials": shown}).execute()

    def _ship(self, picking):
        """What the connector does with a shipped report: the done quantity
        on the move, then the validation, both as the connector user."""
        picking.action_assign()
        self.set_wms_state(picking, "preparation_to_do")
        as_connector = picking.with_user(self.connector_user)
        as_connector.write({"move_ids": [(1, picking.move_ids.id, self.done(5))]})
        as_connector.with_context(skip_backorder=True).button_validate()
        self.assertEqual(picking.state, "done")

    def _kit(self, picking, name, *components):
        """A kit on a delivery as the bridge tells one, without the
        manufacturing module: a sales order line that sells one product and
        moves that carry others. Returns the line and one move per component."""
        service = {"type": "service"}
        if release.version_info[0] < 17:
            service = {"detailed_type": "service"}
        kit = self.env["product.product"].create({"name": name, **service})
        order = picking.sale_id
        order.write(
            {"order_line": [Command.create({"product_id": kit.id, "product_uom_qty": 1})]}
        )
        line = order.order_line.filtered(lambda sold: sold.product_id == kit)
        moves = self.env["stock.move"]
        for component in components:
            product = self.env["product.product"].create(
                {
                    "name": component,
                    "default_code": component.upper().replace(" ", "-"),
                    **self.storable(),
                }
            )
            moves |= picking.move_ids[0].copy(
                {"product_id": product.id, "sale_line_id": line.id, "product_uom_qty": 1}
            )
        return line, moves

    def test_every_component_line_of_a_kit_reads_the_serials_of_the_whole_kit(self):
        picking = self.confirm_order()
        own = picking.move_ids
        _line, (box, camera, cable) = self._kit(picking, "Kit A", "Box", "Camera", "Cable")
        _other, (other_box, other_cable) = self._kit(picking, "Kit B", "Other box", "Other cable")
        as_connector = self.env["stock.move"].with_user(self.connector_user)

        as_connector.browse(box.id).write({"ezy_shipped_serials": "SN-2\nSN-1"})
        as_connector.browse(camera.id).write({"ezy_shipped_serials": "CAM-7\nSN-1"})
        as_connector.browse(other_box.id).write({"ezy_shipped_serials": "SN-9"})
        as_connector.browse(own.id).write({"ezy_shipped_serials": "OWN-1"})

        # Any line of the kit, the one whose product has no serial included.
        for move in (box, camera, cable):
            self.assertEqual(move.ezy_shipped_serials_shown, "CAM-7\nSN-1\nSN-2")
        # Another kit of the same transfer keeps its own.
        self.assertEqual(other_box.ezy_shipped_serials_shown, "SN-9")
        self.assertEqual(other_cable.ezy_shipped_serials_shown, "SN-9")
        # A line that is no kit's component reads what it holds.
        self.assertEqual(own.ezy_shipped_serials_shown, "OWN-1")
        # What is kept is per product, as written: the connector reads that.
        self.assertEqual(box.ezy_shipped_serials, "SN-2\nSN-1")
        self.assertEqual(camera.ezy_shipped_serials, "CAM-7\nSN-1")
        self.assertFalse(cable.ezy_shipped_serials)

    def test_a_kit_without_serials_shows_none_and_follows_a_later_write(self):
        picking = self.confirm_order()
        _line, (box, cable) = self._kit(picking, "Kit A", "Box", "Cable")
        self.assertFalse(box.ezy_shipped_serials_shown)
        self.assertFalse(cable.ezy_shipped_serials_shown)

        box.with_user(self.connector_user).write({"ezy_shipped_serials": "SN-1"})

        self.assertEqual(cable.ezy_shipped_serials_shown, "SN-1")

    def test_a_backorder_shows_the_serials_it_shipped_and_no_others(self):
        picking = self.confirm_order()
        _line, (box, cable) = self._kit(picking, "Kit A", "Box", "Cable")
        # The kit's remainder on another transfer, as a backorder holds it.
        backorder = self.create_picking(
            self.out_type, self.stock_location, self.env.ref("stock.stock_location_customers")
        )
        later_box = box.copy({"picking_id": backorder.id})
        later_cable = cable.copy({"picking_id": backorder.id})
        box.with_user(self.connector_user).write({"ezy_shipped_serials": "SN-1"})
        later_box.with_user(self.connector_user).write({"ezy_shipped_serials": "SN-2"})

        self.assertEqual(cable.ezy_shipped_serials_shown, "SN-1")
        self.assertEqual(later_cable.ezy_shipped_serials_shown, "SN-2")

    def test_a_cancelled_component_lends_its_serials_to_no_line(self):
        picking = self.confirm_order()
        _line, (box, camera, cable) = self._kit(picking, "Kit A", "Box", "Camera", "Cable")
        box.with_user(self.connector_user).write({"ezy_shipped_serials": "SN-1"})
        camera.with_user(self.connector_user).write({"ezy_shipped_serials": "CAM-7"})
        self.assertEqual(cable.ezy_shipped_serials_shown, "CAM-7\nSN-1")

        camera.write({"state": "cancel"})

        self.assertEqual(cable.ezy_shipped_serials_shown, "SN-1")

    def test_a_person_who_works_the_transfer_reads_the_kit_serials(self):
        picking = self.confirm_order()
        _line, (box, cable) = self._kit(picking, "Kit A", "Box", "Cable")
        box.with_user(self.connector_user).write({"ezy_shipped_serials": "SN-1"})
        # Inventory rights only: the person the column is for.
        storekeeper = new_test_user(
            self.env, login="ezy_storekeeper", name="Storekeeper", groups="stock.group_stock_user"
        )

        self.assertEqual(cable.with_user(storekeeper).ezy_shipped_serials_shown, "SN-1")

    def test_the_order_line_of_a_kit_gathers_the_serials_of_its_components(self):
        picking = self.confirm_order()
        line, (box, camera) = self._kit(picking, "Kit A", "Box", "Camera")
        box.with_user(self.connector_user).write({"ezy_shipped_serials": "SN-1"})
        camera.with_user(self.connector_user).write({"ezy_shipped_serials": "CAM-7"})
        self.assertFalse(line.ezy_shipped_serials)

        (box | camera).write({"state": "done"})

        self.assertEqual(line.ezy_shipped_serials, "CAM-7\nSN-1")

    def test_the_connector_writes_the_serials_on_a_done_delivery_move(self):
        picking = self.confirm_order()
        self._ship(picking)

        picking.move_ids.with_user(self.connector_user).write(
            {"ezy_shipped_serials": "SN-1\nSN-2"}
        )

        self.assertEqual(picking.move_ids.ezy_shipped_serials, "SN-1\nSN-2")

    def test_a_person_may_not_write_the_serials_and_an_administrator_may(self):
        picking = self.confirm_order()
        self._ship(picking)

        with self.assertRaises(AccessError):
            picking.move_ids.with_user(self.warehouse_user).write({"ezy_shipped_serials": "SN-9"})
        self.assertFalse(picking.move_ids.ezy_shipped_serials)

        picking.move_ids.with_user(self.admin_user).write({"ezy_shipped_serials": "SN-3"})
        self.assertEqual(picking.move_ids.ezy_shipped_serials, "SN-3")

    def test_the_order_line_gathers_the_serials_of_its_done_deliveries(self):
        picking = self.confirm_order()
        line = picking.sale_id.order_line
        # Written on the open delivery: nothing shows on the line before it is done.
        picking.move_ids.with_user(self.connector_user).write(
            {"ezy_shipped_serials": " SN-2\nSN-1\n\nSN-1"}
        )
        self.assertFalse(line.ezy_shipped_serials)

        self._ship(picking)

        self.assertEqual(line.ezy_shipped_serials, "SN-1\nSN-2")
        # Read as the connector too, who reads the line through its own rights.
        self.assertEqual(line.with_user(self.connector_user).ezy_shipped_serials, "SN-1\nSN-2")

    def test_the_order_line_splits_on_carriage_return_and_line_feed_only(self):
        picking = self.confirm_order()
        line = picking.sale_id.order_line
        # A form feed or a Unicode line separator inside a serial is not a
        # line break: the connector splits on \r and \n only.
        picking.move_ids.with_user(self.connector_user).write(
            {"ezy_shipped_serials": "SN\x0c1\r\nSN\u20282\rSN-3\n"}
        )

        self._ship(picking)

        self.assertEqual(line.ezy_shipped_serials, "SN\x0c1\nSN-3\nSN\u20282")

    def test_a_copy_of_the_transfer_does_not_carry_the_serials(self):
        picking = self.confirm_order()
        picking.move_ids.with_user(self.connector_user).write({"ezy_shipped_serials": "SN-1"})

        # A person duplicates the transfer (the connector never does).
        copy = picking.with_user(self.admin_user).copy()

        self.assertTrue(copy.move_ids)
        self.assertFalse(copy.move_ids.ezy_shipped_serials)

    def test_a_person_may_not_create_a_move_carrying_the_serials(self):
        picking = self.confirm_order()
        move = picking.move_ids

        # The create path of the guard: a duplicate that names the field.
        with self.assertRaises(AccessError):
            move.with_user(self.warehouse_user).copy({"ezy_shipped_serials": "SN-9"})

        copy = move.with_user(self.admin_user).copy({"ezy_shipped_serials": "SN-3"})
        self.assertEqual(copy.ezy_shipped_serials, "SN-3")

    def test_the_serials_are_hidden_until_the_setting_is_turned_on(self):
        self.assertFalse(self.env["res.config.settings"].create({}).group_ezy_shipped_serials)
        for user in (self.warehouse_user, self.admin_user):
            self.assertFalse(user.has_group(self.GROUP))
            self.assertFalse(self._shown("stock.picking", user))
            self.assertFalse(self._shown("sale.order", user))

    def test_the_setting_shows_the_serials_to_every_person_under_the_heading_SN(self):
        self._show_serials(True)

        self.assertTrue(self.env["res.config.settings"].create({}).group_ezy_shipped_serials)
        for user in (self.warehouse_user, self.admin_user):
            self.assertTrue(user.has_group(self.GROUP))
            [column] = self._shown("stock.picking", user)
            self.assertEqual(column.get("string"), "SN")
            self.assertEqual(column.get("optional"), "show")
            # The order line's column, and the field of the line's form under
            # its full name.
            shown = self._shown("sale.order", user)
            self.assertEqual(sorted(node.get("string") or "" for node in shown), ["", "SN"])
            [column] = [node for node in shown if node.get("string")]
            self.assertEqual(column.get("optional"), "show")

        self._show_serials(False)

        self.assertFalse(self.warehouse_user.has_group(self.GROUP))
        self.assertFalse(self._shown("stock.picking", self.warehouse_user))
        self.assertFalse(self._shown("sale.order", self.warehouse_user))

    def test_the_serials_are_written_and_read_while_hidden(self):
        # The setting decides what the screens show, never what is kept.
        picking = self.confirm_order()
        self._ship(picking)

        picking.move_ids.with_user(self.connector_user).write({"ezy_shipped_serials": "SN-1"})

        self.assertFalse(self.connector_user.has_group(self.GROUP))
        line = picking.sale_id.order_line.with_user(self.connector_user)
        self.assertEqual(line.ezy_shipped_serials, "SN-1")

    def test_the_ezyflow_page_shows_the_setting_in_its_display_block(self):
        page = self.settings_page()

        block = page.block("ezy_display")
        self.assertEqual(
            [title for name, title, _b in page.blocks() if name == "ezy_display"], ["Display"]
        )
        self.assertEqual(
            [sid for sid, _s in page.settings(block)], ["group_ezy_shipped_serials"]
        )
        self.assertEqual(len(block.xpath(".//field[@name='group_ezy_shipped_serials']")), 1)
