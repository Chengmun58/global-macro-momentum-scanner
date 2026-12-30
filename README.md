# Global Stock, ETF & Crypto Signal Scanner + Strategy Backtester

One-call quantitative scanner & historical backtesting API for **any global ticker supported by Yahoo Finance** (US Stocks/ETFs, Europe, Japan, India, China/HK, Bursa Malaysia `.KL`, Gold `GLD`, Bonds `TLT`, Crypto `BTC-USD`).

## What It Returns Per Ticker
- **Live Technical Indicators:** `price`, `change1dPct`, `momentum20dPct`, `momentum60dPct`, `momentum1yPct`, `rsi14`, `smaFast`, `smaSlow`, `sma200`, `bollingerPctB`, `drawdown52wPct`, `volumeRatio20d`
- **Actionable Signal Classification:** `BUY_DIP`, `TREND_UP`, `TAKE_PROFIT`, or `WATCH` with a composite `signalScore (0–100)` and human-readable `reasons`
- **Real Historical Multi-Strategy Backtest (1Y / 2Y / 5Y):** Compares **Buy & Hold**, **SMA Trend Following**, **RSI Mean Reversion**, and **Bollinger Band Bounce** (including per-side commissions) and outputs `totalReturnPct`, `cagrPct`, `maxDrawdownPct`, `sharpe`, `winRatePct`, and `bestStrategy`.

## Zero Proxy Cost & Built for AI Agents / n8n / Make
- Direct public market data endpoints — zero residential proxies required.
- Structured JSON Schema & Dataset Overview Table for instant Apify Store previews and MCP AI Agent tool calls.

## Disclaimer
For quantitative research and educational backtesting only. Not financial advice.
