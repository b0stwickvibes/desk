# Running the research in a Claude Code cloud session

## Before you start
- Create the environment in your personal claude.ai account, not the TPH org. Anyone who can use it can read the keys.
- Claude's GitHub connection needs access to the private repo `b0stwickvibes/desk`.
- Key: a separate Alpaca paper account is cleanest. The `gap-go-v2` key is also paper and works, but it is gap-go's
  account: copy it, do not regenerate it in Alpaca (that could cut off gap-go).

## Set up once (claude.ai/code, environment settings)
1. Environment variables: `ALPACA_API_KEY` and `ALPACA_SECRET_KEY`, one `NAME=value` per line, **paper-account key**.
   Anyone who can use the environment can read these values.
2. Network access: Limited, keep "Allow package managers" checked, and add these allowed domains:
   `data.alpaca.markets`, `data-api.binance.vision`, `api.exchange.coinbase.com`
3. Setup script: `python3 -m pip install alpaca-py==0.43.4 numpy==2.4.6 pandas==3.0.3`  (same pins as `requirements.txt`)
4. Connectors: leave Robinhood off. The Mac's deny rules do not apply in the cloud.

## First run
    python3 research/cloud_check.py

## What runs
- QQQ 5-minute breakout: `sh research/aziz-orb-qqq/run.sh` (fetches bars, then reproduces the verdict)
- BTC Saturday check: `python3 research/crypto5y-001/reproduce.py`

## What does not run in the cloud
Variant 470 (closed, failed). Its code is here and reads `V470_RUN`, but the pipeline needs a large data folder
and an asset snapshot laid out by hand, and it has not been rebuilt or tested end to end.
