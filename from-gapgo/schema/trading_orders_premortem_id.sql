-- trading_orders_premortem_id.sql
-- Hard join: stamp premortem_id on orders at submit so reconcile can link
-- postmortems deterministically (not fuzzy date/ticker/setup).
--
-- Idempotent. Safe to re-run.

ALTER TABLE trading_orders
    ADD COLUMN IF NOT EXISTS premortem_id uuid;

CREATE INDEX IF NOT EXISTS trading_orders_premortem_id_idx
    ON trading_orders (premortem_id)
    WHERE premortem_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS trading_orders_symbol_trade_date_idx
    ON trading_orders (symbol, trade_date);
