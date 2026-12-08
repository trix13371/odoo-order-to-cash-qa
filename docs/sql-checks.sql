-- Read-only review queries for psql. Values come from evidence/business-run.json
-- or reports/demo/business-run.json. Pass numeric variables:
-- psql ... -v product_id=123 -v invoice_id=456 -v credit_id=457 -f docs/sql-checks.sql
BEGIN READ ONLY;

SELECT q.product_id, l.complete_name,
       SUM(q.quantity) AS on_hand, SUM(q.reserved_quantity) AS reserved
FROM stock_quant q
JOIN stock_location l ON l.id=q.location_id
WHERE q.product_id=:product_id AND l.usage='internal'
GROUP BY q.product_id, l.complete_name;

SELECT sm.id, sm.state, sm.product_uom_qty, sm.quantity,
       src.usage AS source, dst.usage AS destination, sm.origin_returned_move_id
FROM stock_move sm
JOIN stock_location src ON src.id=sm.location_id
JOIN stock_location dst ON dst.id=sm.location_dest_id
WHERE sm.product_id=:product_id
ORDER BY sm.id;

SELECT id, move_type, state, amount_total, amount_residual, reversed_entry_id
FROM account_move WHERE id IN (:invoice_id,:credit_id) ORDER BY id;

SELECT SUM(CASE WHEN move_type='out_refund' THEN -amount_total ELSE amount_total END) AS net_documents,
       SUM(amount_residual) AS residual_after_reconciliation
FROM account_move WHERE id IN (:invoice_id,:credit_id) AND state='posted';

ROLLBACK;
