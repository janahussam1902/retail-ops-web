# 0001. Stock balance and movements

Status: accepted

We need the current stock quickly and the full history behind it.

`stock_movements` stores every change and is never edited. `stock_levels` stores
the current quantity. Both are written in the same transaction, with the
`stock_levels` row locked. A check constraint keeps the quantity at zero or above.

Each kind of change has its own reason. Only the till writes `sale`,
`sale_void` and `sale_return`, so a manual issue never looks like a sale. Movements of sales made
before migration `0021` keep the reason `issue`.

Stock rows are locked in product order, so two requests on the same products wait
for each other instead of deadlocking.

If the two ever differ, `GET /api/v1/stock/reconciliation` shows where.
