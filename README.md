# retail-ops-core

Backend for multi-branch retail: inventory, point of sale, purchasing, transfers
and daily sales reports. FastAPI, SQLAlchemy and PostgreSQL.

## Structure

```
src/retail_ops/
  app.py               application, routers, health checks
  core/                settings, database, security, errors
  identity/            users and login
  catalog/             products and locations
  inventory/           stock balances and movements
  pos/                 shifts, sales, payments
  fiscal/              VAT and e-receipt documents
  purchasing/          suppliers, orders, goods receipts
  transfers/           stock transfers between locations
  reporting/           daily sales
  analytics/           figures for the dashboard, insights and assistant; imported sales
  finance/             expenses
  imports/             Excel and CSV import
  ai/                  Gemini assistant, recommendations and transcription
  cli/                 seed command, sending e-receipts
  static/              till and branch board screens
js-tests/              tests of the screens' scripts
web/                   React app served at /app
migrations/            Alembic revisions
docs/adr/              design decisions
```

Each module has `api.py`, `service.py`, `schemas.py`, `models.py` and its own `tests/`.

## Running locally

With Docker:

```
cp .env.example .env          # fill in the passwords and the JWT secret
docker compose up --build
```

The API container runs `alembic upgrade head` before it starts. The API is on
http://localhost:8000, health on `/health/live` and `/health/ready`. OpenAPI is on
`/docs` when `RETAIL_OPS_ENVIRONMENT` is `local`, and off in production.

The API port is open on this machine only. Put a TLS proxy in front of it, or set
`RETAIL_OPS_API_ADDRESS` to reach it from other machines.

An existing database volume keeps its old password and its superuser role. Change it with
`ALTER ROLE retail_ops PASSWORD '...'` before setting `RETAIL_OPS_DB_PASSWORD`.

Without Docker, against a local PostgreSQL:

```
python -m venv .venv && source .venv/bin/activate
pip install -c constraints.txt -e ".[dev]"
export RETAIL_OPS_DATABASE_URL=postgresql+psycopg://retail_ops:retail_ops@localhost:5432/retail_ops
alembic upgrade head
RETAIL_OPS_ADMIN_PASSWORD=... RETAIL_OPS_OPERATOR_PASSWORD=... RETAIL_OPS_VIEWER_PASSWORD=... \
    python -m retail_ops.cli.seed
uvicorn retail_ops.app:app --reload
```

## Screens

The API serves two Arabic screens, plain HTML with no build step:

- `/ui/till.html`: open a shift, sell, print, drawer cash, close. Barcode scanners work in the search box.
- `/ui/manager.html`: sales, shifts, transfers and stock of today.

They use the same accounts and roles as the API. The token is kept in memory only, so a
reload asks for the password again; the cart is kept. Returns and voids need an admin.
Receipts print for branches that have a device, on 72 mm paper. Split payments and buyer
details are only in the API.

## Web app

`web/` holds a React app for managers and cashiers, served by the API at `/app/`
once built. The till screens under `/ui/` stay as they are.

- Dashboard: sales, gross profit, average receipt, money in and out, net, with the
  previous period of the same length; sales by day, money in and out, hours of the week,
  top products, categories and payment mix.
- AI insights: findings computed in the browser from the period's data (products running
  out, stock that does not sell, thin margins, products bought together, quiet hours and
  days, basket size, rising expenses), ranked by estimated monthly value. With a Gemini key
  on the server, "Analyse deeper" asks Gemini to reason over the same data.
- Assistant: a bar in the header (Ctrl K) that answers questions about any figure, opens
  screens and adds products to the sale. It understands misspelled, mixed Arabic and English
  and Egyptian Arabic, and takes voice. Without a key it runs an on-device engine; with one it
  uses Gemini with tools that read the same analytics.
- Point of sale with shifts, products (category and cost), inventory with days of cover,
  receiving goods with a suggested reorder, money in and out with expenses, Excel import and
  settings.
- Arabic and English, chosen by the user; light, dark or the system setting.

```
cd web
npm install
npm run dev        # http://localhost:5174/app/, the API on :8000 behind a proxy
npm run build      # writes src/retail_ops/static/app, which the API serves
npm test
```

The Docker image builds the app itself. The token is kept in memory, as on the till.

### Demo data

On a local database, after `python -m retail_ops.cli.seed`:

```
python -m retail_ops.cli.demo
```

adds products with categories and costs, ten weeks of sales for every branch, weekly
purchases and monthly expenses. It refuses to run outside local environments or on a
database that has sales. The history is written to the tables directly: it moves no stock
and writes no receipt documents.

## Authentication

`POST /api/v1/auth/token` takes `username` (email) and `password` and returns a
bearer token. `GET /api/v1/auth/me` returns the current user and their locations.

| Endpoint | admin | operator | viewer |
| --- | --- | --- | --- |
| Create or edit products, create locations and suppliers | yes | no | no |
| Stock adjustments, reconciliation, void a sale, return goods, list shifts | yes | no | no |
| Users and their locations, fiscal devices and tax profiles, audit log | yes | no | no |
| Stock receipts and issues, shifts, sales, purchase orders, transfers | yes | yes | no |
| Read stock, sales, orders, transfers, reports | yes | yes | yes |

Operators and viewers only reach the locations assigned to them. Anything else
returns 403, and a user with no locations sees only products, suppliers and branch names. Assign them with:

```
PUT /api/v1/auth/user-locations
{"email": "operator@example.com", "location_ids": [1, 2]}
```

This replaces the user's current list. A transfer is visible to both ends; the
source dispatches or cancels it and the destination receives it.

| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/auth/password` | Change your own password |
| GET, POST | `/api/v1/auth/users` | List or add users |
| PATCH | `/api/v1/auth/users/{id}` | Change the role, reset the password, disable or enable |
| GET | `/api/v1/audit` | Who changed what, newest first |

A new password or a disabled account ends the user's open sessions. Admins cannot
change their own role or disable themselves.

Every change made through the API adds a row to `audit_log` in the same transaction.
Passwords and buyer details are left out.

**Upgrading:** after migration `0020` existing operators and viewers have no
locations until an admin assigns them.

Ten failed logins for one email from one address, or 50 from one address (a /64 in IPv6), block
further attempts with 429 until 15 minutes have passed. Behind a reverse proxy set
`FORWARDED_ALLOW_IPS` to the proxy's address, otherwise all users share its limit.

Request bodies are limited to 256 KB.

`RETAIL_OPS_ENVIRONMENT` defaults to `production`, which needs a JWT secret of at
least 32 characters. Use `local` for development.

## Catalogue

Products have a SKU and an optional barcode, both unique. Price changes are saved
with the old price, the new price and the user. Inactive products cannot be sold
or ordered, but can still be received from a transfer, returned or adjusted.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/v1/products/by-barcode/{barcode}` | Find a product by barcode |
| GET | `/api/v1/products` | List products, `limit` up to 1000 (default 500) and `offset` |
| PATCH | `/api/v1/products/{id}` | Edit a product |
| GET | `/api/v1/products/{id}/price-history` | Price changes |
| PUT | `/api/v1/locations/{id}/address` | Address printed on receipts |

## Inventory

`stock_levels` has the current quantity per location and product.
`stock_movements` has every change with its reason, reference and user. Both are
written in one transaction with the stock row locked. Quantity cannot go below
zero.

Manual receipts, issues and adjustments need a `client_reference` and a `note`. Sending the same
reference again returns the first movement; with other values it returns 409.

`GET /api/v1/stock` takes `limit` (default 500, up to 1000) and `offset`.

`GET /api/v1/stock/reconciliation` lists products where the two do not match.

## Point of sale

A shift belongs to one cashier at one branch. Amounts are in piastres. Sales are
numbered per branch (`B1-000001`).

- Payments must cover the total. Card payments cannot exceed it; extra cash is change.
- Send a `client_reference` to retry a sale safely. The same sale returns 200 with the first one, also after the shift is closed. Another basket, payment, cashier or buyer returns 409. References are unique per branch.
- Expected cash = opening float + cash sales - change - cash refunds + cash put in - cash taken out.
- A card payment can carry the `terminal_reference` printed by the card machine.
- The expected cash and the difference are saved when the shift closes.
- A sale can be voided by an admin while its shift is open. The whole sale is refunded: `refund_card_minor` goes back to the card (default: what was paid by card) and the rest is cash.
- Goods can be returned later, in full or in part, also after the shift is closed. The cash comes out of the open shift given in `shift_id`, at the branch that sold them. The card part cannot pass what was paid by card. Units and amounts returned before are counted.
- A shift can name its `device_id` when a branch has several tills. Otherwise the first active device is used.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/v1/pos/devices` | Active devices of a branch |
| POST | `/api/v1/pos/shifts` | Open a shift |
| GET | `/api/v1/pos/shifts` | List shifts with expected cash and difference |
| GET | `/api/v1/pos/shifts/current` | Current shift at a location |
| POST | `/api/v1/pos/shifts/{id}/close` | Close a shift with the counted cash |
| POST | `/api/v1/pos/shifts/{id}/cash` | Put cash in the drawer or take it out |
| POST | `/api/v1/pos/sales` | Create a sale |
| GET | `/api/v1/pos/sales` | Find sales by branch, shift, reference or time |
| GET | `/api/v1/pos/sales/{id}` | Get a sale |
| GET | `/api/v1/pos/sales/{id}/receipt` | Receipt as text for the printer |
| POST | `/api/v1/pos/sales/{id}/void` | Void a sale |
| GET, POST | `/api/v1/pos/sales/{id}/returns` | Returns of a sale |

Times in filters need an offset, for example `since=2026-12-14T00:00:00+02:00`.

## E-receipts

A branch with an active row in `pos_devices` gets a receipt document with each
sale. Tax comes from the product's `product_fiscal_profiles` row for that day and
is saved on the sale line.

| Variable | Description |
| --- | --- |
| `RETAIL_OPS_FISCAL_MODE` | `shadow` (default) or `required` |
| `RETAIL_OPS_SELLER_RIN` | Tax registration number |
| `RETAIL_OPS_SELLER_NAME` | Trade name |
| `RETAIL_OPS_SELLER_ACTIVITY_CODE` | ETA activity code |

`shadow` sells without a device or a tax profile. `required` needs the seller
variables to start, and refuses the sale if the device, the branch address, the tax
profile or its item code is missing.

| Method | Path | Description |
| --- | --- | --- |
| GET, POST | `/api/v1/fiscal/devices` | Devices of the branches |
| PATCH | `/api/v1/fiscal/devices/{id}` | Retire or reactivate a device |
| PUT | `/api/v1/fiscal/products/{id}/profile` | Tax and item code of a product from a given day |
| GET | `/api/v1/fiscal/products/{id}/profiles` | All its profiles |
| GET | `/api/v1/fiscal/documents` | Documents and their state |

Documents follow the ETA receipt v1.2 and its UUID rules. A void or a return writes a
return receipt that points to the original. `buyer` on a sale is optional below
EGP 150,000; from there the id and name are required.

Documents written before migration `0021` had a wrong UUID. The migration marks the
pending ones `expired`.

### Sending to ETA

`python -m retail_ops.cli.send_receipts` sends the pending documents and reads back the
result of the sent ones. ETA takes a receipt for 24 hours, so run it every few minutes;
`docker compose --profile eta up` does that.

Set `RETAIL_OPS_ETA_ENVIRONMENT` to `preprod` or `production` and
`RETAIL_OPS_ETA_CREDENTIALS_FILE` to a JSON file with the keys of each device:

```
{"POS-1": {"client_id": "...", "client_secret": "...", "preshared_key": "..."}}
```

Compose reads it from `eta.json` next to `docker-compose.yml`, which git ignores.
`preprod` uses ETA's own root certificate; point `SSL_CERT_FILE` to it.

A document moves from `pending` to `submitted`, then `accepted` or `rejected` with the
reason in `last_error`. If ETA cannot be reached it stays `pending` for the next run.

Still open: a run against ETA preprod, the payment code for split payments (`O`),
signing (sent empty, ETA does not check it yet), and correcting a rejected receipt.

## Analytics

`GET /api/v1/analytics/dataset?from=YYYY-MM-DD&to=YYYY-MM-DD[&location_id=]` returns, for the
period and the one before it: totals, day by day figures, weekday and hour cells, every active
product with quantity, revenue, profit, stock and last sale, categories, pairs of products bought
together, payment mix and expenses by category. Days follow `RETAIL_OPS_BUSINESS_TIMEZONE`. Voided
sales are left out and returns are taken off the day they happen. A product's cost is the cost of
its latest received purchase line, else `cost_minor` on the product. Periods longer than a year are
cut to the last 366 days.

Products now carry `category` and `cost_minor`, set on create and `PATCH`.

## Expenses

Money a branch spends that is not stock. Operators add them, admins delete them.

| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/expenses` | Add an expense |
| GET | `/api/v1/expenses?from=&to=` | Expenses of a period, newest first |
| DELETE | `/api/v1/expenses/{id}` | Delete an expense |

## Excel import

Admins bring in `products`, `stock` (counts), `sales` (history) or `expenses` from an `.xlsx`
or `.csv` file of up to 20,000 rows. Columns are matched by name in Arabic or English,
spelling slips included, and the mapping can be changed before importing.

| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/imports/{kind}/preview` | `file`: the matched columns, the first 50 rows, rows with problems |
| POST | `/api/v1/imports/{kind}/commit` | `file`, `mapping` (JSON), `location_id`: import |
| GET | `/api/v1/imports/{kind}/template` | A sheet with the expected columns |

Products are matched by SKU, created or updated, and their stock at the branch set by an
adjustment when the file has a stock column. Stock counts become adjustments. Past sales go to
`imported_sales`, which feeds the analytics only. A row with a problem is skipped and reported;
the others are imported. Uploads to these paths may be up to 5 MB.

## AI assistant

Set `RETAIL_OPS_GEMINI_API_KEY` (and optionally `RETAIL_OPS_GEMINI_MODEL`, default
`gemini-3.8-flash`). The key stays on the server. Without it the endpoints answer 503
`ai_not_configured` and the web app uses its on-device engine.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/v1/ai/status` | Whether a key is set, and the model |
| POST | `/api/v1/ai/chat` | `message`, `history`, `lang`, `location_id`: an answer, screen actions and tables |
| POST | `/api/v1/ai/recommend` | `from`, `to`, `lang`, `local`: ranked recommendations |
| POST | `/api/v1/ai/transcribe` | `file` (audio), `lang`: the text spoken |

The model reads data only through tools that run with the caller's role and branches, and
returns screen changes (open a page, add to the cart, switch theme or language) as actions the
app carries out. Every call is in the audit log by name, without the text. Sales figures are
sent to Google with each question; on Gemini's paid tier new projects store requests by default.

## Purchasing

An order is `open`, `partially_received`, `received`, `closed` or `cancelled`. Close a
partly received order when the rest will not arrive. A receipt
cannot exceed what is left on a line, and an order with received stock cannot be
cancelled. Each receipt needs a `client_reference`; the same one sent again returns
the first receipt.

| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/purchasing/suppliers` | Add a supplier |
| GET | `/api/v1/purchasing/suppliers` | List suppliers |
| POST | `/api/v1/purchasing/orders` | Create an order |
| GET | `/api/v1/purchasing/orders` | List orders |
| GET | `/api/v1/purchasing/orders/{id}` | Get an order |
| POST | `/api/v1/purchasing/orders/{id}/receipts` | Receive stock |
| POST | `/api/v1/purchasing/orders/{id}/close` | Close a short delivery |
| POST | `/api/v1/purchasing/orders/{id}/cancel` | Cancel an order |

## Transfers

Dispatch takes the stock out of the source and receive adds it to the
destination. A dispatched transfer cannot be cancelled.

| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/transfers` | Create a transfer |
| GET | `/api/v1/transfers` | List transfers |
| GET | `/api/v1/transfers/{id}` | Get a transfer |
| POST | `/api/v1/transfers/{id}/dispatch` | Dispatch |
| POST | `/api/v1/transfers/{id}/receive` | Receive |
| POST | `/api/v1/transfers/{id}/cancel` | Cancel |

## Reports

`GET /api/v1/reports/sales/daily` returns sales count, total, cash and card per
branch. Cash is after change. A void counts on the day of the sale, and cash and card
follow how it was refunded. Returns are counted on the day the goods came back and are
not taken off the total. Days follow `RETAIL_OPS_BUSINESS_TIMEZONE`
(`Africa/Cairo`).

## Tests

```
pytest
ruff check src migrations
node --test js-tests/*.mjs
```

Tests use SQLite by default. Set `RETAIL_OPS_TEST_DATABASE_URL` to an empty
PostgreSQL database to run the concurrency tests too. The tests drop all tables
in that database.

## Migrations

```
alembic upgrade head
alembic revision --autogenerate -m "message"
```

## Dependencies

`constraints.txt` holds the exact versions that CI and the image use. To update it on
Linux with Python 3.12:

```
pip-compile --upgrade --extra dev --strip-extras --no-header --no-annotate -o constraints.txt pyproject.toml
```
