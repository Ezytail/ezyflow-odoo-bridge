# Part of the EzyFlow connector for Odoo. See LICENSE in the repository root.
#
# Bridge tests are tagged post_install and run inside the Odoo container of
# every supported series started by the connector's integration test job. A
# module not imported here never runs.
from . import (
    test_apps_visibility,
    test_bridge_settings,
    test_channel,
    test_company_partner,
    test_constraints,
    test_delivery_status,
    test_fixed_channel,
    test_freeze,
    test_fulfilment_rights,
    test_group_by,
    test_help_page,
    test_i18n,
    test_inventory_name,
    test_offer,
    test_order_rights,
    test_outward_step,
    test_product_rights,
    test_proforma,
    test_relay,
    test_rotation_date_type,
    test_series_security,
    test_shipped_serials,
    test_shop_identity,
    test_shop_total,
    test_stock_journal,
    test_stock_settings,
    test_template_identity,
    test_variant_picture,
    test_wakeup,
    test_warehouse_serials,
    test_wms_settings,
    test_wms_state,
)
