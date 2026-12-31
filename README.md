# Yahoo Finance Stock, ETF & Crypto Signal + Backtest API

<p align="left"><img src="https://chengmun58.github.io/pulselab-studio-portfolio/icons/macro-backtest.png" alt="Yahoo Finance Stock, ETF & Crypto Signal + Backtest API" width="72" height="72" style="border-radius:14px;" /></p>

One-call quantitative market scanner and historical strategy backtester for **any global ticker supported by Yahoo Finance** — US Stocks & ETFs (`SPY`, `QQQ`, `NVDA`), Europe (`VGK`), Japan (`EWJ`), India (`INDA`), China/HK (`FXI`, `2800.HK`), Bursa Malaysia (`1155.KL`), Gold (`GLD`), Bonds (`TLT`), and Crypto (`BTC-USD`, `ETH-USD`).

## What It Computes Per Ticker
- **Live Technical Indicators:** `price`, `change1dPct`, `momentum20dPct`, `momentum60dPct`, `momentum1yPct`, `rsi14`, `smaFast`, `smaSlow`, `sma200`, `bollingerPctB`, `drawdown52wPct`, `volumeRatio20d`
- **Actionable Signal Classification:** `BUY_DIP`, `TREND_UP`, `TAKE_PROFIT`, or `WATCH` with a deterministic `signalScore (0–100)` and `reasons[]`
- **Real Historical Multi-Strategy Backtest (1Y / 2Y / 5Y):** Compares **Buy & Hold**, **SMA Trend Following**, **RSI Mean Reversion**, and **Bollinger Band Bounce** (with realistic per-side commissions) and outputs `totalReturnPct`, `cagrPct`, `maxDrawdownPct`, `sharpe`, `winRatePct`, `trades`, and `bestStrategy`.

## Input Parameters

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `symbols` | array | 14 global ETFs/stocks/crypto | Any list of Yahoo Finance symbols |
| `historyRange` | string | `"2y"` | Backtest lookback window: `"1y"`, `"2y"`, or `"5y"` |
| `fastMa` / `slowMa` | integer | `20` / `50` | Fast and slow moving average windows |
| `rsiBuyBelow` / `rsiSellAbove` | number | `34` / `68` | Entry & exit RSI thresholds for mean-reversion backtest |
| `commissionPct` | number | `0.1` | Per-side trading commission (%) applied in simulations |

## Example Output

```json
{
  "symbol": "GLD",
  "currency": "USD",
  "lastDate": "2026-12-29",
  "price": 324.24,
  "change1dPct": -1.45,
  "momentum60dPct": -14.71,
  "rsi14": 36.9,
  "drawdown52wPct": -34.62,
  "signal": "BUY_DIP",
  "signalScore": 80,
  "bestStrategy": "smaTrend",
  "bestStrategyReturnPct": 30.59,
  "buyHoldReturnPct": 17.8,
  "buyHoldMaxDrawdownPct": 34.89
}
```

## Quick Integration (Python & MCP AI Agents)

```python
from apify_client import ApifyClient

client = ApifyClient("<YOUR_APIFY_TOKEN>")
run = client.actor("pulselabbbb/global-macro-momentum-scanner").call(run_input={
    "symbols": ["SPY", "QQQ", "NVDA", "GLD", "TLT", "BTC-USD"],
    "historyRange": "2y",
})
for row in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(row["symbol"], row["signal"], row["signalScore"], "Best:", row["bestStrategy"], row["bestStrategyReturnPct"])
```

## Pricing & FAQ
- **Zero Start Fee (Pay-Per-Result):** `$0.00` start fee + `$0.002` per analyzed ticker & 2-year strategy backtest (`$2` per 1,000 tickers). Built-in `$2` default max-charge safety cap and zero proxy costs.
- **MCP AI Agent Ready:** Ships with `input_schema.json`, `output_schema.json`, and `dataset_schema.json` so LLM research agents can validate technical setups against real historical drawdowns in one tool call.
- **Disclaimer:** For quantitative research and educational backtesting only; not financial advice.
