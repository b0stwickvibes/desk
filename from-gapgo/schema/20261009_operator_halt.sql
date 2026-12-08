-- Apply before deploying the operator halt guard. Missing storage blocks entries.
-- Applies to shared Alpaca equity execution only, not Robinhood or Solana workers.
CREATE TABLE IF NOT EXISTS public.trading_operator_halt (
    id integer PRIMARY KEY CHECK (id = 1),
    halted boolean NOT NULL DEFAULT false
);
ALTER TABLE public.trading_operator_halt ENABLE ROW LEVEL SECURITY;
-- No anon/authenticated policies: only backend service-role can use this table.
REVOKE ALL ON public.trading_operator_halt FROM anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON public.trading_operator_halt TO service_role;
INSERT INTO public.trading_operator_halt(id, halted) VALUES (1, false)
ON CONFLICT (id) DO NOTHING;
