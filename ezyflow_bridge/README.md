# EzyFlow bridge

The Odoo addon (Odoo 16, 18, 19 and 20, one source tree) the EzyFlow connector depends
on: the fields and behaviours the connector needs and nothing else. It lives in the
connector's repository and is released with the service image; each bridge
version is also published to the public repository `Ezytail/ezyflow-odoo-bridge`
(a tag and a release per version, the branches `19.0` and `20.0`), where the
Odoo side gets it (ADR 0033). The connector serves a bridge from its floor up,
within one major: a minor only adds, never removes or renames, and a change to
this folder bumps the manifest version and adds a CHANGELOG entry ending with
its **For the administrator:** paragraph.

This README is the developer's document. The Odoo administrator's document is
the bridge help page (ADR 0030), `static/description/index.html`, shown in
Odoo from Apps and from the **Help** block of the EzyFlow settings page: how to
install and upgrade, the connector user and its key, the settings page block by
block, the operation types, what the publication names by id, and what people
meet on Odoo's screens. Nothing of it is repeated here.

## What it ships

- The security group **EzyFlow connector**, the group a publication's
  connector user belongs to. It implies the inventory user rights (read
  transfers and operation types, write the WMS state) and nothing more. Its
  `api_key_duration` is ten years, so an administrator mints the connector's
  API key through the normal API-key screen with a dated expiry.
  The group can read `ir.module.module`, which the connector uses to check the
  contract version at activation. The order flows add customers, sales
  orders and delivery methods; the catalogue flows add price lists (read)
  and their items, attributes and their values, and the attribute lines and
  values of templates (read, write, create). The stock flows add no right:
  the inventory user rights the group implies already read and write quants and
  read bills of materials, and Odoo 16, 18, 19 and 20 apply an inventory adjustment
  without a manager right. Nothing is ever unlinked. Attributes
  and their values carry no company in Odoo: one created for one publication's
  company is visible to every company of the database.
- Three system parameters, shipped empty: `ezyflow.activity` (the activity),
  `ezyflow.wakeup_url` and `ezyflow.wakeup_secret`, set from the
  Connector block of the EzyFlow settings page (ADR 0020).
- The contract: closed sets and the channel code in `models/contract.py`, on
  four models. A channel is a code, not a fixed list: 1 to 32 capital letters,
  digits, hyphens or underscores (`^[A-Z0-9_-]{1,32}$`), such as WEB, PRO or
  B2B, since 3.10.0. The bridge refuses a code outside that shape, wherever it
  is typed, and never upper-cases it.
  Operation type: the logistics mode
  (`ezy_logistics_mode`: off, auto, manual) and the channel allow-list
  (`ezy_channels`, comma-separated channel codes, empty for every channel),
  the per-warehouse switch, and the fixed channel (`ezy_fixed_channel`, one
  channel code or empty, since 3.24.0), behaviour 3. Transfer: the WMS state
  (`ezy_wms_state`, eight values, one field, no state on the moves),
  the hold (`ezy_hold`), the channel (`ezy_channel`, copied down from the
  sales order), the warehouse reception (`ezy_wms_reception`, since
  3.25.0), behaviour 21, and, on a receipt, the supplier delivery note
  (`ezy_supplier_delivery_note`, at most 10 characters, not copied, since
  3.26.0), behaviour 6. Partner and sales order: the channel, copied from the delivery
  address when the order is created, and the shop total with its flag
  (`ezy_shop_total`, `ezy_total_differs`, since 3.9.0). Partner: the
  company partner marker (`ezy_company_partner`, since 3.18.0), behaviour 16.
  Company: one switch per WMS constraint
  (`ezy_wms_*`, fifteen of them), on by default, and **Apply stock
  reports** (`ezy_apply_stock_reports`, since 3.6.0), off by default,
  and the proforma report (`ezy_proforma_report_id`, since 3.8.0), a
  sales order report, Odoo's pro forma when empty, all on the EzyFlow page of
  the Settings (ADR 0020).
- The shop identity (`ezy_shop_product_id` on the product template, `ezy_shop_variant_id` on the
  variant): the id the product has in the web shop, indexed, not copied on duplicate, shown on
  the product forms.
- The SKU key (`ezy_sku_key` on the variant, since 3.7.0): the internal reference
  trimmed, its letters a-z upper-cased, every other character kept, stored and
  indexed. Two SKUs are the same when their keys are: the
  duplicate check of behaviour 8 and the connector's SKU lookups match on it
  exactly instead of scanning the products with `ILIKE`. Only a-z fold because
  the connector computes the same key and Python and .NET disagree on Unicode
  case. It is computed for every product when the module is installed or
  upgraded to 3.7.0.
- The stock journal (`ezyflow.stock.journal`, since 3.17.0): one row per change
  of a quant, behaviour 15, and the daily cron that purges it. The connector
  group reads it; the inventory user rights it implies already read the move
  lines and transfers the stock level source reads next to it.
- The shipped serial numbers of a transfer line (`ezy_shipped_serials` on the
  move, since 3.19.0): the serial numbers the warehouse recorded on the units
  as they shipped, one per line, information only, whatever the product's
  traceability; computed per sales order line from its done deliveries, and
  shown as an optional column on both, behaviour 17. Since 3.22.0 the column
  is headed **SN** and shown only when the **Shipped serial numbers** switch of
  the EzyFlow settings page is on (`group_ezy_shipped_serials`, an
  `implied_group` setting on the group of the same name, database-wide, off by
  default); the switch hides, it never stops the writes. Since 3.23.0 the
  transfer's column shows `ezy_shipped_serials_shown`, computed and not
  stored: the line's own serials, and on a component of a kit (a sales order
  line that sells another product than the move carries) the serials of every
  component of that kit on the transfer. The connector reads and writes
  `ezy_shipped_serials` only.
- The warehouse's serial numbers (`ezy_warehouse_serials` on the product
  template, since 3.19.0): a checkbox, off by default, on the General
  Information tab of the product form, shown only on a product Odoo does not
  track; checked, the connector asks the warehouse to capture the serial number
  of each unit shipped, without Odoo tracking, behaviour 18.
- The variant's published picture (`ezy_picture` and `ezy_picture_withheld`
  on the variant, since 3.20.0): the picture the connector publishes, Odoo's
  256-pixel rendition brought to a JPEG or a PNG of at most 256 KB, computed
  on each read, never stored, behaviour 19.
- The behaviours behind those fields, listed below.
- The **EzyFlow** page of the Settings, with its own icon
  (`static/description/icon.png`), and the bridge help page
  (`static/description/index.html`, ADR 0030) that its **Help** block opens
  through `action_ezyflow_bridge_help` on a form view of the bridge's own
  (`views/ir_module_module_views.xml`).
- Odoo tests for every behaviour, tagged `post_install`, run in the
  connector's Testcontainers job on every supported Odoo series.

## Behaviours

1. Offer. When a move is reserved (fully or partially), the transfer goes to
   *ready for logistics* if its operation type is in auto mode and allows its
   channel; a type with a fixed channel allows every transfer, its allow-list
   not read (3.24.0). Manual mode waits for a person (the *Offer to logistics* button);
   off never offers; internal transfers are never offered.
2. Hold. A held transfer is never offered, whatever the mode.
3. Channel copy-down: delivery address, sales order, transfer. Any well-formed
   code is copied down, WEB as any other. Since 3.24.0 an operation type's
   fixed channel (`ezy_fixed_channel`) replaces the order's on its transfers
   while they are open and not yet offered: at creation, when the transfer's
   type changes, and when the type's setting is set, changed or cleared (the
   type's write moves those transfers; cleared, they get their order's channel
   back, none without an order). An offered, done or cancelled transfer keeps the channel it has, the
   order's later changes included. On a transfer whose type has one, the
   channel is read-only on screen and any write or create of another value is
   refused, whoever writes, with no context key past it (the type's update uses
   the private `_ezy_set_channel`); an empty channel given on a create is
   dropped so the fixed one applies. The connector never writes a
   transfer's channel.
   The stock journal (behaviour 15) breaks reservations down by the
   transfer's channel, so by the fixed one. The glue refuses the setting.
4. WMS state. One selection field on the transfer, eight values in hand-off
   order; Odoo sets ready, the connector writes the rest.
5. Freeze. A transfer in sent, preparation to do, in progress, done, refused
   or cancelled by logistics is neither reserved nor unreserved by Odoo
   (`_action_assign`, `_do_unreserve` and `_trigger_assign` on the move;
   `action_assign` and `do_unreserve` on the transfer). Ready and shipped are
   not frozen. The freeze stops Odoo's decisions, not its bookkeeping: what the
   lines reserved is kept on the quants while the connector resizes them and
   given back when the transfer is validated, and a cancelled transfer
   releases its reservation (`_action_cancel` on the move). Until 3.8.2 the
   moves bypassed reservation, so a validated frozen transfer left its
   quantities reserved on the quants; CHANGELOG 3.8.2 says how to realign them.
6. Write guard. Only the connector user and administrators may change the
   lines of a frozen transfer (moves, detailed operations, quantities); the
   error names the state. Header changes and cancellation stay with people, so
   a cancellation in Odoo still reaches the WMS. The supplier delivery note
   (since 3.26.0) is frozen with the lines: a person's change of it on a frozen
   transfer is refused, the value it holds may be written again. Above 10
   characters it is refused for everyone (a constraint, no field size: Odoo 19
   cuts a Char to its size before a constraint sees it). The form shows it on
   receipts only, after the source document, read-only once frozen.
7. Visibility. The WMS state is read-only in the transfer form and list; the
   sales order's delivery status shows the WMS values of its deliveries (refused
   wins, then cancelled, then the delivery touched last; a return of the order
   never speaks, since 3.21.1). The Group By menu of the transfers
   list offers the WMS state and the one of the sales orders list the delivery
   status, so the refused and cancelled ones sit in buckets of their own.
8. WMS constraints (per-rule switches since 3.5.0). When a person
   saves or confirms a record, the bridge refuses the values the WMS would
   refuse later. The figures are the WMS's own (its declared rules and the
   widths of its API), fixed per bridge release; each has its own
   company switch, on by default:

   | Switch | Constraint |
   | --- | --- |
   | `ezy_wms_default_code_length` | internal reference at most 16 characters |
   | `ezy_wms_default_code_alphabet` | internal reference limited to `A-Z 0-9 _ . - #` |
   | `ezy_wms_default_code_unique` | internal reference held by one active product, whatever its case (since 3.7.0) |
   | `ezy_wms_default_code_required` | internal reference required for sellable goods |
   | `ezy_wms_product_name_length` | product name at most 30 characters |
   | `ezy_wms_barcode_alphabet` | barcode, when present, letters and digits only |
   | `ezy_wms_barcode_length` | barcode at most 35 characters |
   | `ezy_wms_partner_name_length` | partner name at most 35 characters |
   | `ezy_wms_street_length` | street and street 2 at most 35 characters each |
   | `ezy_wms_city_length` | city at most 35 characters |
   | `ezy_wms_zip_length` | postcode at most 9 characters |
   | `ezy_wms_phone_length` | phone at most 20 characters |
   | `ezy_wms_email_length` | email at most 140 characters |
   | `ezy_wms_delivery_contact_required` | phone and email on the delivery address when a sales order is confirmed |
   | `ezy_wms_picking_name` | next transfer reference of a receipt or delivery type in logistics mode at most 20 characters of `A-Z 0-9 _ - . # / \` |

   Every message names the record, the field and the figure. The delivery
   contact is checked by an override of the sales order confirmation, never on
   the partner: quotations, vendors and receipts need neither. Every
   confirmation that is not the connector's is bound, a website or portal
   order confirmed after its payment included: a shop selling on Odoo's own
   website makes the phone and the email mandatory at checkout. The transfer
   reference is checked on a receipt or delivery type in logistics mode when a
   field that names its next reference is written (the logistics mode, the
   operation type, the sequence, the sequence code, the company) and when its
   sequence is edited (prefix, suffix, padding, next number; core stock
   rewrites the prefix when a warehouse's short code changes). The next name
   the sequence would produce, predicted without drawing it for today's date,
   is the example the message gives; a prefix with a year in it is judged on
   the current year. The barcode is optional (since 3.4.0): the WMS identifies
   a product by its internal reference and scans the barcode when there is
   one.

   The WMS keeps one article per internal reference and merges two products
   sent under the same one instead of refusing them, so an internal reference
   already held by another active product of the company, or by a product
   shared by every company, is refused, compared by its SKU key (above). The
   check runs when the internal reference, the active flag or the template's
   company is written: unarchiving a product or moving it into another company
   cannot create the duplicate either. Archived products do not count, so a
   replacement can take the reference of the product it replaces. The message
   names the product holding the reference only to a person allowed to read
   it; a product of a company they cannot see is named as such. A duplicate
   barcode needs no switch: Odoo itself refuses a barcode another active
   product or packaging of the company holds, for every user.

   A record of a company is judged by that company's switches; a record shared
   by every company (a contact or a product with no company) by the switches of
   the company the writer is working in.

   The constraints bind people only. The connector user (a member of the
   EzyFlow connector group) is exempt, so an order or a product from a shop
   lands as the shop sent it and the WMS's declared rules judge it on the way to
   the warehouse; administrators and code run as superuser stay bound, unlike
   the write guard of behaviour 6. Each figure is checked when its own field is
   written, so a record already above a figure tightened in 3.5.0 (internal
   reference 17 to 16, partner name 50 to 35), or one the connector wrote, is
   refused only the next time a person writes that field.

   On a template create the variant half of the check runs once the create is
   complete: Odoo generates and validates the variant before it writes the
   template's internal reference and barcode onto it, so a sellable product
   created with its whole identity from the product form was refused
   (corrected in 3.1.0). The context key `ezy_defer_wms_identity` still skips
   the product constraints for the write that carries it (Odoo generates a
   variant without identity when attribute values are added); the next write
   runs them. It lifts no partner, order or operation type constraint. Any
   caller may set it, over RPC included: the constraints keep data clean for
   the WMS, they are not a security boundary.
9. Wake-up. A transfer entering ready for logistics, a product or an order
   changing posts a small signed notification to the connector from a
   post-commit hook (`models/wakeup.py`).
10. Chatter silence (added in 3.3.0). Nothing the connector user does
    in a transaction leaves a tracking line, the recompute of a tracked stored
    field (a transfer's state) included: Odoo prepares that tracking in the
    environment that flushes the transaction, which does not always carry the
    connector's `tracking_disable`, so the bridge disables it for the connector
    group itself (`models/mail_thread.py`, on `mail.thread` itself, gated by
    Odoo's cached group check).
11. SMS window (added in 3.7.1, retired in 3.21.0). Up to 3.20.0 the bridge
    recorded `stock_sms`'s one-time window as received when the connector user
    validated a delivery, so the validation went through and the text went
    out. The connector now validates with Odoo's own `skip_sms`, which skips
    the window and the text, and the bridge writes the flag no more; see
    behaviour 20.
12. Shop total (added in 3.9.0). A shop order is booked in the currency the
    customer paid in, on the price list the publication names for that currency
    and channel, its amounts written as the shop collected them. The connector
    writes what the customer paid on the order (`ezy_shop_total`, Monetary in
    the order's currency) when it creates it, and the bridge computes
    `ezy_total_differs`: true when the shop total is set and differs from the
    order total beyond the currency's rounding (a total of zero reads as not
    set, so a fully discounted order never warns). The order form then shows a
    warning naming both figures, in the Other information tab and above the
    sheet; the order stands, a person checks the taxes and the fiscal position.
    Duties and import fees a DDP sale collected arrive as ordinary order lines
    on two service products the Odoo administrator creates and the publication
    names (one for duties, one for import fees); they count in the total. Both
    fields are plain fields of the sales order: the connector's existing rights
    on sales orders cover them, read and write on the total, read on the flag.
13. Rotation date type (added in 3.13.0). See the product section above.
14. Count reference on every series (added in 3.14.0). The connector applies
    a stock report or a movement through Odoo's inventory mode and names the
    adjustment in the context (`inventory_name`); the move Odoo creates is the
    trace a rerun finds, so a redelivered report is applied once. Odoo 18
    loses that name twice, in the auto-apply inverse (the context is replaced)
    and by suffixing the counting user's name; the bridge keeps the context
    through the inverse and makes the connector's reference the move's whole
    name, so the behaviour reads the same on 16, 18, 19 and 20.
15. Stock journal (added in 3.17.0). Every change of a quant's quantity or
    reservation passes through `stock.quant._update_available_quantity` or
    `_update_reserved_quantity` on every series; each call names the
    location it was given and, on 16's non-strict reservation, each location
    whose quant it reserved on. The transaction keeps the cells it named and
    its pre-commit writes them to `ezyflow.stock.journal` (product, location,
    instant) in one statement, one row per cell, id and instant taken at
    commit; a rolled-back change leaves none. A quant Odoo deletes at zero and an
    unreservation leave a row where they leave no quant or move line. Rows are
    written as the superuser whatever user moved the stock, read by the
    connector group for its companies' locations and shared ones only (a
    record rule per series, `ir.access` with its domain on 20; ADR 0014),
    never written by anyone else, and purged after seven
    days by the daily cron **EzyFlow: purge the stock journal**. The
    connector's stock level source reads them by id (ADR 0041).
16. Company partner marker (added in 3.18.0). `ezy_company_partner`, a
    boolean on the partner, off by default, set by the connector on a
    partner it creates as the company of a shop address (with **Is a
    Company**, which Odoo 20 recomputes from the VAT number). Shown on the
    partner form to administrators, who may tick it on a company a person
    created; the connector finds a company partner by it or by **Is a
    Company**. Odoo's own flag is never written by anyone else.
17. Shipped serial numbers (added in 3.19.0). Only the connector user,
    administrators and the superuser write `ezy_shipped_serials` on a
    transfer line, on an open or a done transfer alike; anyone else's write is
    refused. The freeze is not involved, no lot or quant follows from it, and
    a copy of the transfer does not carry it. The display switch (3.22.0) is
    no part of this guard: hidden or shown, the same people write it. Nor is
    the kit display (3.23.0): `ezy_shipped_serials_shown` is computed, nobody
    writes it.
18. Serial numbers captured by the warehouse (added in 3.19.0).
    `ezy_warehouse_serials`, a boolean on the product template, off by
    default, refused nowhere: tracking may be turned on afterwards and the
    value stays, the connector ignores it on a product tracked by lots or by
    serial numbers. Shown on the General Information tab of the product form,
    outside the Lots & Serial Numbers setting, hidden once Odoo tracks the
    product. A change moves the variants' write date on 16, like the other
    template fields the product source publishes.
19. Published picture (added in 3.20.0). `ezy_picture` on the variant is
    `image_256`, the variant's own image else its template's on every
    series, as it is when it is a JPEG or a PNG of at most 256 KB; anything
    else Pillow reads (a WEBP, which Odoo keeps as uploaded from 18, a GIF) is
    fitted in 256 pixels and written as a PNG, else a JPEG at quality 85,
    the first within 256 KB (`models/picture.py`). Nothing readable (an SVG)
    a picture above Odoo's 50-megapixel upload limit (never decoded), or
    nothing within 256 KB leaves it empty and sets `ezy_picture_withheld`;
    no image at all leaves both empty. Both are computed on each read, never
    stored, read-only, readable by the connector group only. A change of the template's image moves the variants'
    write date on 16 like the other template fields above; 18 and later do it
    themselves, and a variant's own image moves its own.
20. No outward step (added in 3.21.0). When a transfer is done Odoo runs one
    method, `_send_confirmation_email`, that acts outside Odoo: the
    confirmation email (`stock`), the confirmation SMS (`stock_sms`), the
    carrier's label and its check of the shipment (`delivery`, `stock_delivery`
    from 17), and what a carrier's own module adds there. For the connector
    user the bridge skips it whole, whatever the company's settings say; a
    person's validation runs it as Odoo wrote it, and a rule the company wrote
    on the transfer is not this step. The guard is set on the model's registry
    class in `_register_hook`, not as an override: `stock_delivery` installs
    itself, cannot be a dependency (it does not exist on 16) and loads after
    the bridge on 18 to 20, so an override would be asked after the carrier.
    With the carrier's call goes what it wrote: the cost on the transfer and,
    for a delivery method invoiced at real cost, the delivery line of the
    order. The guard is never removed: a rebuilt registry class gets a fresh
    one. The tests lift Odoo's test-mode skip of the SMS and watch the
    carrier below the bridge.
21. Warehouse reception (added in 3.25.0). `ezy_wms_reception` on the
    transfer: the reception number of the warehouse that a receipt books,
    written by the connector on a receipt it creates for goods the warehouse
    received with nothing announced (an unannounced receipt), which it also
    marks. Not copied, read-only on screen, shown on the transfer's
    form when set and searchable. At most one transfer of a company holds a
    given value: a partial unique index on `(company_id, ezy_wms_reception)`
    where the value is set, created in the model's `init()` with raw SQL so
    16 to 20 get the same one, and before it a check that refuses with a
    readable message; an empty value is stored as unset and never collides.
    Set once: the connector group alone sets it, at creation or on a transfer
    without one; nobody changes or clears it afterwards, administrators,
    superuser code and the connector included. The receipt is born held (the
    hold is forced at creation, the legacy blocked flag too under the glue)
    and its hold cannot be lifted by anyone (the field read-only on the form,
    a write refused), so it is never offered (behaviour 2), by Odoo or by a
    person; the connector confirms and validates it as any receipt. No right is added: the inventory user rights the group implies
    create a transfer and its moves on every series. Under the legacy glue
    the hold is the legacy module's blocked flag, which the glue refuses to
    clear on such a receipt; since the legacy module's eligibility is the
    move's substate, not that flag, the glue gives the moves of such a
    receipt the legacy "not concerned" substate (none where the state has no
    such one), so the legacy module never marks it ready for logistics.

## Conventions

Odoo 16, 18, 19 and 20, written to the APIs the series share:
`models.Constraint` (never `_sql_constraints`), `Domain` from `odoo.fields`,
`@api.model_create_multi`, series-less manifest version `x.y.z` (Odoo prepends
its own series when it records the installed version). A branch on
`odoo.release.version_info` is a last resort and carries a test on both series;
the one branch so far is `models/security.py`, which loads `security/odoo18/`
and `security/odoo19/` (ir.model.access rows and an ir.rule) or
`security/odoo20/` (ir.access rows), each with the `res_groups.xml` that hangs
the connector group where the series shows it (a privilege from 19, the module
category on 18)
because Odoo 20 merged the two models. The loader calls
`odoo.tools.convert.convert_file`, which Odoo does not document as public API: the
bridge test on each series is what proves it still works when a series is added.
`pre-commit` runs pylint-odoo, flake8 and isort on this folder.

English and French (ADR 0031). Every string a person sees goes through Odoo's
translation mechanism (`string=`, `help=`, selection labels, view text,
`env._()` in Python) and has its French line in `i18n/fr.po`, in the words of
the `_French_` lines of the connector's glossary; the bridge test `test_i18n.py`
fails on a term without one, on an empty one and on a stale one, so the pot
and the po move together. The help page is translated as a sibling file,
`static/description/index.fr.html`, kept to the English page's shape (same
headings, same tables and rows); `models/ir_module_module.py` serves it to a
French person. The committed pot is the union of the exports of every
supported series (a core model Odoo 20 renamed is a term of its own; the
README, exported by Odoo 20 as the module description, stays English as a
developer document). To regenerate it after adding a string, with the module
installed on a database of each series:

```
odoo i18n export -c <conf> -d <db> -l pot -o /tmp/pot<series>.pot ezyflow_bridge
msgcat --use-first /tmp/pot19.pot /tmp/pot20.pot -o i18n/ezyflow_bridge.pot
msgmerge --update --no-fuzzy-matching --backup=none i18n/fr.po i18n/ezyflow_bridge.pot
```

then fill the new `msgstr` lines by hand; never paste an export over the
committed `fr.po`. The module name **EzyFlow bridge** is a name and is never
translated.

## The legacy glue (3.15.0)

`odoo/ezyflow_bridge_legacy_glue` and `odoo/ezyflow_bridge_legacy_glue_cms`
ship in the bridge's zip and on the mirror, at the bridge's version, and Odoo
installs them on its own where the tenants' legacy logistics module (and the
EzyFlow NG CMS bridge) is present (ADR 0035).
The legacy module owns every mirrored value, eligibility and backorders; the
bridge's fields mirror them so the connector reads and writes the bridge's
fields only. On the move, the glue keeps the WMS state across a state change
the legacy module would reset it on, and keeps the quants' bookkeeping the
legacy module bypasses for a move in a logistics state (the 3.8.2 rule). Their
tests run on the legacy images of `odoo/legacy-image`.
