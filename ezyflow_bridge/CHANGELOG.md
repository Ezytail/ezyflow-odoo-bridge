# Changelog of the EzyFlow bridge

The bridge's contract version (series-less). The connector declares the
version it was built with and a floor, the oldest version it serves
(`BridgeContract.cs` in the connector): a different major or a bridge below the
floor is refused, a bridge from the floor to the built version is served with
each capability it lacks switched off, a newer bridge of the same major is
served. A major removes or reverses, a minor only adds, a patch is internal.

The release notes of a version on the public repository,
`Ezytail/ezyflow-odoo-bridge`, are its entry below. From 3.12.1 on, an entry
names no ADR, slice or issue, and ends with a **For the administrator:**
paragraph: whether the upgrade is required or optional, whether it carries a
migration, whether Odoo must be restarted, and what to check after the
upgrade. Older entries are history and stay as they were written.

Which bridge version each service release was built with, the pairing, is kept
in the connector repository and no longer in this
file.

## 3.26.0

A receipt carries the number of the supplier's delivery note, announced to the
warehouse with the packages its lines were put in, so the dock receives a
truck by package.

- `stock.picking`: `ezy_supplier_delivery_note`, **Supplier delivery note** on
  the form of a receipt, after the source document; hidden on other transfers.
  At most 10 characters, the width the warehouse receives; a longer value is
  refused. Not copied to a duplicate or a backorder, not tracked in the chatter.
- Frozen with the lines: once the warehouse has the receipt, a person can no
  longer change the note (read-only on the form, refused on a write); the
  connector and administrators can.
- No right, no migration. A minor.

**For the administrator:** Optional. No migration. To announce a supplier's
packages to the warehouse, set the receipt operation type's **Logistics
mode** to **Manual** (or hold its receipts), put the receipt's lines in
packages with **Put in Pack**, key **Supplier delivery note** on every receipt
of the truck, then press **Offer to logistics**. After the upgrade, open a
receipt and check that **Supplier delivery note** shows after the source
document, and that a delivery does not show it. A restart is not needed beyond
the module upgrade.

## 3.25.0

Goods the warehouse receives with nothing announced in Odoo now come in as a
receipt. The connector creates the receipt for them, of the warehouse's
receipt operation type, and validates it at once with the lots and serial
numbers the warehouse recorded, once per reception of the warehouse.

- `stock.picking`: `ezy_wms_reception`, **Warehouse reception**, the
  warehouse's number for the reception a receipt books. Written by the
  connector on the receipt it creates, shown on the transfer's form when set,
  searchable, never copied. A company holds at most one transfer per
  warehouse reception, guarded by a database index. It is set once, by the
  connector, and never changed or cleared afterwards, by anyone, an
  administrator included.
- The receipt has no contact, comes from the vendor location, carries the
  warehouse's reference as its source document, and is held, so it is never
  offered to the WMS, even when a hold was not asked for. Nobody can lift its
  hold. With the legacy logistics module, its lines are never marked ready
  for logistics either.
- No right, no migration. A minor.

**For the administrator:** Optional, and recommended: below 3.25.0 the
connector keeps refusing a warehouse report on goods Odoo did not announce,
and those goods reach Odoo only through the next applied stock report. No
migration; a restart is not needed beyond the module upgrade. Nothing is to
configure: the receipt operation type of each warehouse the WMS serves is the
one used. From then on, do not book by hand the goods the warehouse receives
unannounced; the connector books them, and a hand-made receipt would count
them twice.

## 3.24.0

An operation type can name a fixed channel: every transfer of the type then
carries that channel in place of its sales order's, and the WMS receives it.
A warehouse step that needs its own instructions, such as a mock-up before
shipment, is so told apart from the order's sales channel.

- `stock.picking.type`: `ezy_fixed_channel`, **Fixed channel** on the form
  under the logistics mode, a channel code or empty. While it is set, the
  **Channel allow-list** is hidden and not read: every transfer of the type
  is offered under its logistics mode.
- `stock.picking`: a transfer of such a type carries the fixed channel from
  its creation, whatever its order's channel, and keeps it when the order's
  channel changes. The channel is read-only on such a transfer, and another
  value is refused.
- Setting, changing or clearing the fixed channel changes the open transfers
  of the type not yet offered to the WMS (cleared, they take their order's
  channel back; a transfer without a sales order is left without one). A transfer already offered, done or cancelled keeps its
  channel; nothing is sent again.
- The reservations a transfer holds are reported under its channel, so under
  the fixed one: a shop that counts only some channels' reservations must
  list it.
- The legacy glue refuses the setting: the legacy module keeps the channel.
- No right, no migration. A minor.

**For the administrator:** Optional. No migration. After the upgrade, open
**Inventory**, **Configuration**, **Operation Types**, the type whose transfers
need their own channel, and fill **Fixed channel** (the type must be a receipt
or a delivery type with a logistics mode other than off). Check that its open
transfers not yet offered show the new channel. If a shop counts only some
channels' reservations, add the channel to its list. A restart is not needed
beyond the module upgrade.

## 3.23.0

On the delivery of a kit, every component line of the kit shows the shipped
serial numbers of the whole kit. The warehouse records serial numbers on one
or two components of a kit of twenty; the **SN** column now reads the same on
each of the kit's lines, so nobody has to look for the line that carries them.

- `stock.move`: `ezy_shipped_serials_shown`, a computed field that is not
  stored. On a line that is no kit's component it is the line's own shipped
  serial numbers; on a component of a kit, those of every component of that
  kit on the transfer, each once, sorted. A kit is told by the sales order
  line: a line that sells one product and moves that carry others, whether or
  not the Manufacturing app is installed; the bill of materials is not read.
  A cancelled line lends its serial numbers to no other.
- The **SN** column of a transfer's **Operations** tab shows that field. Two
  kits on one transfer each keep their own serial numbers.
- What is kept does not change: the connector writes and reads the serial
  numbers per product line (`ezy_shipped_serials`), and the kit's line on the
  sales order gathers its components' serial numbers as it already did.
- The help page says what a kit's lines show.
- No stored field, no right, no migration. A minor.

**For the administrator:** Optional. No migration. After the upgrade, open a
shipped delivery of a kit with **Shipped serial numbers** on: each line of the
kit shows the kit's serial numbers in the **SN** column. Deliveries already
shipped show them too. A restart is not needed beyond the module upgrade.

## 3.22.0

The column of the shipped serial numbers is shown on demand and reads **SN**
(**NS** in French). A new switch on the EzyFlow settings page, **Shipped serial
numbers** in a **Display** block, shows it on the lines of a delivery and of a
sales order; it is off until an administrator turns it on, since most
companies' warehouses record no serial number.

- A group, **Show the shipped serial numbers**, that grants no right: the
  switch makes every internal user a member, and the column asks for it.
- `res.config.settings`: `group_ezy_shipped_serials`, the switch, one choice
  for the whole database whichever company is selected.
- The column of a transfer's **Operations** tab and of a sales order's
  **Order Lines** tab is headed **SN** and shown with the switch only, as is
  the field of the order line's form. The field keeps its name, **Shipped
  serial numbers**, in exports, filters and the line's form.
- What is kept does not change: the connector writes the serial numbers and
  the sales order line gathers them whether the column is shown or not.
- The help page describes the switch and names the column by its new heading.
- No field on a business record, no right, no migration. A minor.

**For the administrator:** Optional. No migration. After the upgrade the
column is hidden: when your warehouse records serial numbers, open
**Settings > EzyFlow**, turn **Shipped serial numbers** on in the **Display**
block and save, then check the **SN** column on a shipped delivery. Nothing is
lost while it is hidden. A restart is not needed beyond the module upgrade.

## 3.21.1

The last **WMS state** of a transfer reads **Processed by logistics** instead
of **Shipped**. The connector writes it when the warehouse's report closed the
transfer, a receipt as well as a delivery, and a receipt read "Shipped". The
sales order's **Delivery Status** still reads **Shipped**, and now follows the
order's deliveries only: a return of the order no longer changes it.

- `stock.picking`: the label of the last value of `ezy_wms_state`, in English
  and French (**Traité par la logistique**). The stored value is unchanged, so
  filters, groupings and automation rules written on it keep working.
- `sale.order`: the **Delivery Status** reads the WMS state of the order's
  deliveries only. Before, a return of the order that the warehouse received
  could make the order read **Shipped**, or **Refused by logistics** for a
  refused return. Where the legacy logistics module is installed, its own
  rule computes the status and is unchanged.
- The help page names the state by its new label and says the return rule.
- No field, no view, no right, no migration. A patch.

**For the administrator:** Optional. No migration and nothing to check beyond
the label: after the upgrade, a transfer the warehouse has finished shows
**Processed by logistics** (**Traité par la logistique**), on the form, in the
list and under **Group By > WMS state**. A saved filter or an export that
matches the state by its displayed name, "Shipped" or "Expédié", must be
edited to the new name. An order whose status was last set by a return keeps
that value until one of its transfers changes. A restart is not needed beyond the module upgrade.

## 3.21.0

When the connector validates a transfer, Odoo no longer acts outside: no
**Email Confirmation**, no **SMS Confirmation**, whatever these two settings
of the Inventory app say, and no label is asked from the delivery method's
carrier. The warehouse's label and tracking number are the only ones. A
transfer a person validates in Odoo follows the company's settings as before.

- `stock.picking`: for the EzyFlow connector user, the step Odoo runs once a
  transfer is done (the confirmation email, the confirmation SMS, the
  carrier's label and its check of the shipment) is skipped whole. Nothing
  changes for anyone else.
- The bridge no longer marks the SMS warning window as read when the
  connector validates a delivery: the connector no longer meets that window.
  A company where it was already marked stays as it is.
- No field, no view, no new right, no migration. A minor: it needs the
  connector release that ships with it, or a later one.

**For the administrator:** Optional, and read this first. No migration. A
restart is not needed beyond the module upgrade. If your company relies on
Odoo's **Email Confirmation** or **SMS Confirmation** to tell customers that a
delivery has left, these stop for the deliveries the warehouse ships, and
nothing in the settings shows it: before upgrading, create an automation rule
of your own on the transfer becoming done (it runs for the connector's
validations too). If a delivery method is invoiced at **Real cost**, Odoo no
longer asks its carrier for the price of a delivery the warehouse ships, so
it writes no cost on the transfer and adds no delivery line to the sales
order: the order keeps the delivery line it was confirmed with, and the
shipping is priced there. The SMS already stopped with the connector release, on
every bridge version. To check after the upgrade, open the next delivery the
warehouse ships: it is done in Odoo with no confirmation email in its
history.

## 3.20.0

A product variant carries the **Published picture**: the picture the
connector sends to the warehouse and the shops with the product, the
variant's own image, else its product's, at 256 pixels, as a JPEG or a PNG of
at most 256 KB. An image uploaded in another format (WEBP, GIF) is converted;
one Odoo cannot read (SVG), larger than the 50 megapixels Odoo accepts on
upload, or that stays above 256 KB, is not sent, and the warehouse and the
shops keep the picture they last received. A product without an image is sent as having
none. Changing the image of a product, not only of a variant, now marks its
variants changed on Odoo 16 as on the later series, so the new picture is
sent.

- `product.product`: `ezy_picture`, a binary field, and
  `ezy_picture_withheld`, a checkbox, both computed on each read, never
  stored, read-only, readable by the EzyFlow connector group only, so no other
  reader of the products pays for the conversion.
- `product.template`: a change of the image marks the variants changed on
  Odoo 16 (18 and later do it themselves).
- No view, no new right, no migration. A minor: the connector reads the
  fields from this version on and sends no picture from an older bridge.

**For the administrator:** Optional. No migration. A restart is not needed
beyond the module upgrade. After the upgrade, a product's picture reaches the
warehouse and the shops the next time the product or its variant is saved;
nothing is sent again for products that do not change.

## 3.19.0

A transfer line carries **Shipped serial numbers**: the serial numbers the
warehouse recorded on the units as they shipped, written by the connector from
the warehouse's shipped report, for every product whether or not Odoo tracks
it. They are information only: no lot is created, no stock is kept by them and
the product's traceability is unchanged. The same serial numbers appear on
each sales order line once its delivery is done. A product Odoo does not
track carries **Serial numbers captured by the warehouse**, a box that asks
the warehouse to record the serial number of each unit of it shipped, without
turning on Odoo's tracking.

- `stock.move`: `ezy_shipped_serials`, a text field, one serial number per
  line, not copied on duplicate, written only by the connector user,
  administrators and the superuser, on an open or a done transfer; anyone
  else's write is refused.
- `sale.order.line`: `ezy_shipped_serials`, computed and read-only, the serial
  numbers of the line's done deliveries, without duplicates, in order.
- An optional read-only column **Shipped serial numbers** in the transfer's
  Operations tab and in the sales order's Order Lines tab, and the field in
  the order line's form.
- `product.template`: `ezy_warehouse_serials`, a checkbox, off by default, on
  the General Information tab of the product form, shown only on a product
  Odoo does not track by lots or by serial numbers; the connector ignores it
  on a tracked product. Odoo's tracking is not changed and no lot is created.
- No new right, no migration. A minor: the connector writes the field from this
  version on and writes nothing on an older bridge.

**For the administrator:** Optional. No migration. A restart is not needed
beyond the module upgrade. After the upgrade, open a delivery the warehouse
shipped after the upgrade and check the **Shipped serial numbers** column of
its Operations tab, and open the form of a product Odoo does not track and
check that **Serial numbers captured by the warehouse** shows on its General
Information tab.

## 3.18.1

The help page has a section on manufacturing: when a warehouse's
manufacturing is served by the WMS, it manufactures in two or three steps, a
person still confirms and closes each order in Odoo, and the connector
validates the pick components and store finished products transfers from the
WMS's reports.

- `static/description/index.html` and its French twin: a Manufacturing section
  under Run; the two sections after it are renumbered.
- No new field, no new right, no migration. A patch: nothing the connector
  reads changes.

**For the administrator:** Optional. No migration. A restart is not needed for
this version. After the upgrade, if your warehouse's manufacturing is to be
served by the WMS, check that the warehouse manufactures in two or three steps.

## 3.18.0

A partner carries **EzyFlow company partner**, a box the connector ticks on
a partner it creates as the company of a shop address. A shop address that
names a company is then written under that company partner, and the person
who placed the order stays the customer. Odoo 20 decides **Is a Company**
from the VAT number, which a shop does not send, so the box records what the
connector meant on every series.

- `res.partner`: `ezy_company_partner`, a checkbox, off by default, shown
  to administrators on the partner form next to the other EzyFlow fields
  (Sales and Purchase tab), where they may tick it on a company created by
  hand.
- No new right, no migration. A minor: the connector relies on it from this
  version on; on Odoo 20 it requires it, on 16 to 19 it works without it.

**For the administrator:** Required on Odoo 20, optional on 16 to 19. No migration. A restart is not needed
beyond the module upgrade. After the upgrade, check that the delivery and
invoice addresses of a B2B shop order now hang under a company partner whose
form shows **EzyFlow company partner** ticked.

## 3.17.2

The help page says that Odoo's own pro forma invoice, the proforma rendered
when no Proforma report is chosen, shows neither the HS Code nor the Origin of
Goods of the products.

- `static/description/index.html` and its French twin: one sentence more under
  Documents, pointing to a report that prints them when the paperwork of a
  shipment abroad needs them.
- No new field, no new right, no migration. A patch: nothing the connector
  reads changes.

**For the administrator:** Optional. No migration. A restart is not needed for
this version. After the upgrade, if your shipments abroad need the customs data
on the proforma, check the Proforma report chosen on the EzyFlow settings page.

## 3.17.1

The module description counts the WMS constraint switches right: fifteen,
one per constraint, as the EzyFlow settings page has shown since 3.7.0.

- `README.md`, which Odoo reads as the module description: "fourteen" becomes
  "fifteen".
- No new field, no new right, no migration. A patch: nothing the connector
  reads changes.

**For the administrator:** Optional. No migration. A restart is not needed for
this version. Nothing to check after the upgrade.

## 3.17.0

The bridge keeps a stock journal: every saved change of a stock quantity or
of a reservation adds one line per product and location it touched, naming
the product, the location and the moment, written once when the change is
saved, including a quantity that drops to zero and a
reservation that is released. The EzyFlow connector reads the journal to tell
the shops what Odoo holds and what its open orders have reserved, whenever it
changes. The connector user reads the lines of its companies' locations
only, and nobody writes to the journal by hand; a daily scheduled action, **EzyFlow: purge the stock journal**, deletes
the lines older than seven days. Nothing changes on the screens people use.

**For the administrator:** optional; recommended once the connector serving
your publication is built with 3.17.0, since below it the shops are told the
quantity on hand without the reservations. No migration: the journal starts
empty and the connector derives every stock level once on its next tick.
Restart Odoo after the upgrade and update the apps list; check in Settings,
Technical, Scheduled Actions that **EzyFlow: purge the stock journal** is
active and runs every day.

## 3.16.0

The bridge installs on Odoo 16: the same module and the same behaviours on
16, 18, 19 and 20. Its views are loaded by the series loader, the shared tree
on 17 and later and a twin written for 16 under `views/odoo16/`; the access
rights of 16 live under `security/odoo16/`; the dependency on the carrier is
the `delivery` module, which every series has (17 and later install
`stock_delivery` next to it on their own). On 16 the connector's own
application of a stock report runs with the stock manager's field check
lifted, the one right the series grants it beyond the others. The ten-year API
key duration is written by the series folders from 18 (a key carries no
expiry on 16). Nothing changes on 18, 19 and 20.

**For the administrator:** optional on 18, 19 and 20, required to install on
16. No migration, and nothing to install on an existing 18, 19 or 20 database
(the carrier module the bridge now names is already there). Restart Odoo after
the upgrade and update the apps list; on 16, check that the EzyFlow settings page shows its blocks and that a
transfer's form shows the WMS state. The legacy glue installs on 16 the same
way; its CMS companion does not, there being no CMS bridge on 16.

## 3.15.0

The legacy glue ships next to the bridge: two addons, `ezyflow_bridge_legacy_glue`
and `ezyflow_bridge_legacy_glue_cms`, installed by Odoo on their own where the
legacy logistics module (and, for the second, the EzyFlow NG CMS bridge) is
present, never where it is not. On such a database the legacy module keeps
owning the WMS state, the hold, the channel, the carrier names, the shop ids,
the eligibility of transfers, the backorders and the WMS constraints; the
bridge's fields mirror them so the EzyFlow connector reads and writes the
bridge's fields only. The EzyFlow logistics mode reads off on every operation
type there, with a notice on the EzyFlow settings page, and the EzyFlow WMS
constraints are switched off at install. The connector user gains the legacy
module's right to change logistics states; its own writes keep the WMS state
across a move's state change and give a reservation back to the quants, which
the legacy module left on them. Nothing changes on a database without the
legacy module.

**For the administrator:** optional. No migration. Restart Odoo after the
upgrade and update the apps list; on a database with the legacy logistics
module, check in Apps that the two glue addons are installed, that the
EzyFlow settings page shows the legacy notice, and that a transfer the
warehouse offers reaches the connector as before. A database without the
legacy module shows no glue addon and nothing else changes.

## 3.14.0

Odoo 18 joins the series the bridge installs on, next to 19 and 20, from one
source tree. Nothing changes for a database on 19 or 20 beyond where the
connector group hangs in Settings, which each series now declares for itself.
On 18 the frozen-transfer banner sits above the form's sheet, the SMS
confirmation setting is read where 18 keeps it, and the connector user is kept
off the followers of a transfer it validates, as on 19 and 20. On 18 the
rotation date type sits next to the tracking choice on the product form's
General Information page, since 18 keeps the Traceability group hidden; on 19
and 20 it stays in that group. On 18 the connector may also write a sales order whose
transfer is in the WMS hand-off, not only one that came from a shop: 18 lets a
user post on a document it may write only, and Odoo posts on the order when a
validation adds a line the order did not name. A stock count the connector
applies names its stock move with the connector's reference on 18 as on 19
and 20 (behaviour 14), so a report delivered twice is applied once.

**For the administrator:** optional on Odoo 19 and 20, required to run the
bridge on Odoo 18. No migration. Restart Odoo after the upgrade. On Odoo 18
give the connector user an email address (18 refuses a note without one) and,
if SMS confirmation at delivery is on, open Settings > General Settings >
In-App Purchases once so the SMS account exists before the connector
validates a delivery. Check that the EzyFlow connector group still shows
under the EzyFlow heading of Settings > Users, that a transfer the connector
validates gains no follower, and that a stock count applied by the connector
shows its reference as the move's description.

## 3.13.0

The rotation date type on the product: the date a traceable product's stock
rotates on in the warehouse, published by the connector with the product's
traceability so the WMS treats each product by what it is.

- `product.template.ezy_rotation_date_type`: a selection of manufacturing
  date, best-before date (DDM), sell-by date (DLV) and use-by date (DLC);
  empty means the receipt date, first in first out. Shown in the Traceability
  group of the product form, only when the product is tracked by lots or by
  serial numbers.
- A constraint refuses a rotation date type on a product that is not tracked
  by lots or by serial numbers, naming the product, whether the field is set
  on an untracked product or tracking is turned off on a product that holds
  one.
- `i18n/fr.po`: the field, its values, its help and the refusal in French.
- `static/description/index.html` and `index.fr.html`: the Products section
  says what the field is for and when it shows.
- No new right: the connector group already reads the product template. No
  migration: an upgraded database holds empty fields, which the connector
  publishes as no rotation date.

**For the administrator:** Optional; upgrade to choose a rotation date type
on traceable products. No migration. Restart Odoo after replacing the folder,
then upgrade the module. After the upgrade, open a product tracked by lots,
check the Rotation date type field shows in its Traceability group, and check
it is absent on an untracked product.

## 3.12.1

The Install and upgrade section of the help page rewritten for the public
repository and the compatibility range.

- `static/description/index.html` and `index.fr.html`: where the module comes
  from (the public repository `Ezytail/ezyflow-odoo-bridge` and its Releases
  page), the three install routes (a zip on the addons path, a git checkout
  pinned at a tag, an Odoo.sh submodule on the branch named after the series),
  the upgrade steps (back up the database, replace the folder, upgrade, restart
  Odoo), the three versions an administrator meets (installed, the oldest the
  connector accepts and the one it was built with, latest), and the rule: a
  bridge below the oldest accepted version or of another major is refused, a
  newer minor works.
- `__manifest__.py`: the module's website is the public repository,
  https://github.com/Ezytail/ezyflow-odoo-bridge, the link Apps shows.
- The pairing table of service releases leaves this file.
- No new field, no new right, no migration. A patch: nothing the connector
  reads changes.

**For the administrator:** Optional. No migration. A restart is not needed for
this version. After the upgrade, open the help page from Apps and check the
Install and upgrade section reads the new text.

## 3.12.0

English and French (ADR 0031): the bridge speaks the person's language, the
connector hears English.

- `i18n/ezyflow_bridge.pot` and `i18n/fr.po`: every term the module has,
  translated to French in the glossary's words. Odoo loads them on install and
  upgrade for the active languages, and when French is activated later; one
  file serves every French variant (fr_FR, fr_BE, fr_CH, fr_CA).
- `static/description/index.fr.html`: the bridge help page in French, same
  parts, same tables. `ir.module.module._get_desc` is overridden for the
  bridge's own module row only: the page named after the base language of the
  person's language is served when it exists, `index.html` otherwise; Apps and
  the Help dialog follow the person's language together. Both pages say the
  connector speaks to Odoo in English whatever the connector user's language.
- No new field, no new right, no migration. A minor version for the override
  and the translations; the connector pins `lang` to `en_US` in its context in
  the same release.

## 3.11.0

The bridge help page, the one document for the Odoo administrator, shown
inside Odoo (ADR 0030).

- `static/description/index.html`: the page Odoo renders as the module's
  description, in two parts, Configure (what the administrator does inside
  Odoo) and Run (what people meet on Odoo's screens). English, present tense,
  text and two tables, no screenshot. Odoo reads the file on every render, so
  the page follows the installed zip without an upgrade step.
- A **Help** block, first in the EzyFlow page of the Settings, holding one
  button, **Open the EzyFlow bridge help**: a window action
  (`action_ezyflow_bridge_help`) that opens the bridge's own module record in a
  dialog on a form view of the bridge's own
  (`ir_module_module_view_form_ezyflow_help`), showing the rendered description
  and nothing else, no Upgrade or Uninstall header, no tabs. The block adds no
  setting (ADR 0020 holds as it is).
- The README is cut to the developer's sections (What it ships, Behaviours,
  Conventions); its Installing, Settings and Multi-currency orders sections are
  replaced by one line pointing at the page.
- No new field, no new right (the action and the view are reachable by the
  Administration, Settings group, as Apps and the settings page are), no
  migration. A minor version for the view, the action and the block.

## 3.10.0

The channel is a free code instead of one of six fixed values (issue #78).

- `ezy_channel` on the partner, the sales order and the transfer is a text
  field instead of a selection of WEB, PRO, MARKETPLACE, DISTRIBUTEUR,
  REASSORT and SPECIAL. A channel code is 1 to 32 capital letters, digits,
  hyphens or underscores (`^[A-Z0-9_-]{1,32}$`, `CHANNEL_CODE` in
  `models/contract.py`); no comma, because the allow-list is comma-separated.
  The field carries no size, because Odoo 19 cuts a text field to its size
  before a constraint sees it; the pattern holds the length.
- A code outside that shape is refused with a message naming it, on the three
  fields and on each code of an operation type's channel allow-list
  (`ezy_channels`). The bridge never rewrites what a person typed: `b2b` is
  refused, not upper-cased, and the allow-list compares codes exactly when it
  decides an offer (behaviour 1); WEB has no special status.
- Behaviour 3 (copy-down) is unchanged and copies any well-formed code.
- No new right. No migration: a selection is stored in a plain `varchar`
  column, the text field keeps that column, and every stored value is one of
  the six codes, which all match the pattern.

## 3.9.0

The shop total on the sales order, and the warning when Odoo's total differs
(behaviour 12).

- `ezy_shop_total` on the sales order: what the customer paid the shop, in the
  order's currency, written by the connector when it creates the order from a
  shop order; empty on an order a person types or copies. The connector writes
  it only on a bridge from 3.9.0, so an older bridge gets the order without it.
- `ezy_total_differs`, computed and stored: true when the shop total is set and
  differs from the order total beyond the currency's rounding; a total of zero
  reads as not set, so a fully discounted order never warns. The order form
  shows a warning naming both figures; the order is created and confirmed
  whatever the gap, a person checks the taxes and the fiscal position.
- The README gains what the Odoo administrator configures for orders in the
  customer's currency: currencies and rates, one price list per currency and
  channel, the two service products for duties and import fees, the fiscal
  position with the foreign VAT number.
- No new right: the connector's existing rights on sales orders cover both
  fields. No migration: the flag is computed for existing orders when the
  module is upgraded, and stays off on them.

## 3.8.3

One click groups transfers and orders by WMS state.

- Behaviour 7 adds a **WMS state** entry to the Group By menu of the transfers
  list and a **Delivery Status** entry to the one of the sales orders list.
  Both fields are stored, so the grouping already worked through "Add custom
  group"; the predefined entries make it one click, the refused and cancelled
  transfers in buckets of their own. The refusal reason stays a chatter note
  and is not a grouping.
- No new field, no new right, no migration.

## 3.8.2

A frozen transfer gives its reservation back when it is validated or cancelled
(recette, 2026-10-21).

- Behaviour 5 no longer makes a frozen transfer's moves bypass reservation
  (`_should_bypass_reservation`). Odoo reads that answer on both sides of its
  quant bookkeeping, so the quantities a frozen transfer had reserved stayed
  reserved on the quants when the connector resized its lines and validated it:
  the stock was reserved by goods already shipped, and new deliveries of the
  product stayed waiting. The freeze still stops Odoo deciding to reserve or
  unreserve (`_action_assign`, `_do_unreserve`, `_trigger_assign`,
  `action_assign`, `do_unreserve`). Validating more than Odoo holds now frees
  the unpicked reservations of other transfers, as Odoo does for any transfer
  (`_free_reservation` unlinks their lines without going through
  `_do_unreserve`): a delivery already offered to the WMS, or frozen, can lose
  its reservation that way and show as waiting until stock comes back; the WMS
  keeps the order it was sent.
- A cancelled frozen transfer releases its reservation (`_action_cancel` on the
  move), whether a person cancels it or the connector does on `Order.Cancelled`:
  Odoo's release goes through `_do_unreserve`, which the freeze skips.
- No new field, no new right, no migration.

Before going live on 3.8.2:

- Quants inflated by an earlier version are realigned with the open detailed
  operations by Odoo's own quant clean-up (`stock.quant._quant_tasks`). It runs
  with the daily scheduled action **Procurement: run scheduler**, when a person
  opens **Inventory > Operations > Physical Inventory**, or on demand from the
  menu of the same name, **Inventory > Operations > Procurement: run
  scheduler** (developer mode). Upgrade the bridge first: on an older bridge
  the next validation leaks again. The scheduler reserves the waiting
  deliveries before it cleans the quants, so after a clean-up check the
  availability of the waiting deliveries or run the scheduler once more.

## 3.8.1

The write guard covers the unit on Odoo 20.

- Behaviour 6 refuses a person's change of unit on the moves and move lines of
  a frozen transfer on Odoo 20 too. Odoo 20 renamed the unit `uom_id` (Odoo 19:
  `product_uom` on the move, `product_uom_id` on the move line), and the guard
  listed only the Odoo 19 names. No new field, no new right, no migration.

## 3.8.0

Every bridge setting lives on the EzyFlow settings page.

- A **Connector** block on the EzyFlow page of the Settings shows the three
  wake-up keys, `ezyflow.activity`, `ezyflow.wakeup_url` and
  `ezyflow.wakeup_secret`, the secret behind a password field. They stay
  database-wide system parameters, still seeded empty, so a value already set
  is kept and shown.
- The proforma report becomes a field of the company,
  `ezy_proforma_report_id`, a sales order report chosen from a list in a new
  **Documents** block, empty by default (Odoo's pro forma). The render reads it
  from the order's company; a report of another model written through RPC
  renders Odoo's pro forma with a logged warning, as before.
- The system parameter `ezyflow.proforma_report` is retired: the migration
  copies its value onto every company whose field is empty, drops a value that
  names no sales order report with a logged warning, and deletes the parameter.
  The bridge no longer ships it.
- No new right: every internal user, the connector user included, reads the
  company field.

Before going live on 3.8.0:

- A database with several companies that relied on one parameter for all of
  them gets that report on every company, archived ones included; an
  administrator changes it per company on the page if needed.
- Scripts or runbooks that set `ezyflow.proforma_report` now write nothing the
  bridge reads; set the company's **Proforma report** instead.

## 3.7.1

The connector validates past `stock_sms`'s one-time window.

- Behaviour 11: when the connector user validates a delivery, the bridge records
  `stock_sms`'s one-time "SMS confirmation" window as received for its company,
  as the window's send button does, so the delivery closes on the first try
  instead of retrying until a person dismisses the window. No new field, no
  new right, no migration.
- Whether a text goes out stays with the company's **SMS confirmation** setting
  (Inventory settings), on for every company that existed when `stock_sms` was
  installed. A company that does not want texts turns it off, as in plain Odoo.

Before going live on 3.7.1: the 3.5.0 step about dismissing the window is no
longer needed; check the **SMS confirmation** setting of each company instead.
Where it is on, the first delivery the connector validates texts the customer
and spends IAP credits, which is what the window warned about.

## 3.6.0

Apply stock reports.

- A company switch `ezy_apply_stock_reports`, **off** by default, in a new
  **Stock** block of the EzyFlow page of the Settings. The new column reads off
  for every existing company, so the upgrade needs no migration.
- Off, the connector writes a WMS stock report as pending counts (the physical
  inventory's counted quantities) and republishes nothing; on, it applies the
  report as before, when the publication's `overwrite_stock` allows it.
- No new right: the connector user reads the company switch with the
  internal-user rights it already has, after checking the installed contract
  version in `ir.module.module`; an older bridge reads as off.

Before going live on 3.6.0:

- Deploy the connector built for 3.6.0 together with the bridge: an older
  connector does not read the switch and keeps applying every report.
- An Odoo that relied on reports being applied keeps pending counts from the
  upgrade on until an administrator turns **Apply stock reports** on for each
  company that wants it.

## 3.5.0

The WMS constraints (behaviour 8 of the README).

- One company switch per constraint, on by default, on a new **EzyFlow** page of
  the Settings that replaces the EzyFlow block of the Inventory settings. The
  migration carries the 3.4.0 switches `ezy_check_product_constraints` and
  `ezy_check_partner_constraints` onto the switches they covered and leaves
  every new one on.
- Two figures tighten to the WMS's own:
  - internal reference: at most **16** characters (was 17);
  - partner name: at most **35** characters (was 50).
  An existing record above the new figure is not touched; it is refused only
  when a person next writes that field, with a message naming the limit.
- New constraints: internal reference alphabet `A-Z 0-9 _ . - #`, barcode
  letters and digits up to 35, city 35, postcode 9, phone 20, email 140, a phone
  and an email on the delivery address when a sales order is confirmed, and the
  next transfer reference of a receipt or delivery type in logistics mode (at
  most 20 characters of `A-Z 0-9 _ - . # / \`).
- Each figure is checked when its own field is written; the transfer reference
  is checked when the logistics mode, the operation type, the sequence, the
  sequence code or the company of a receipt or delivery type is written, and
  when its sequence is edited (a warehouse's short code renamed included).
- The context key `ezy_defer_wms_identity` defers the product constraints only.
- The connector user is no longer bound: what a shop sends lands in Odoo as it
  is, and the WMS's declared rules judge it. Administrators and code run as
  superuser stay bound.

Before going live on 3.5.0:

- A website or portal order is confirmed only with a phone and an email on its
  delivery address; make both mandatory at checkout, or turn
  `ezy_wms_delivery_contact_required` off.
- Delivery addresses now carry a phone, so Odoo's `stock_sms` shows its one-time
  "SMS confirmation" window on the first delivery a company validates, and the
  connector cannot close that delivery until a person dismisses it once
  (Inventory, validate any delivery, then confirm or disable the SMS). Not
  needed from 3.7.1 on.

## 3.4.0

The barcode is optional on sellable goods.
