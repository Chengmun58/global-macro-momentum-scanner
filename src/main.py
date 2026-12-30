"""
Global Stock, ETF & Crypto Signal Scanner + Historical Strategy Backtester (Apify Actor).

Fetches real historical daily OHLCV candles from Yahoo Finance for any global symbols
(US Stocks/ETFs, Europe, Japan, India, China/HK, Bursa Malaysia .KL, Gold, Crypto)
and computes:
- Live RSI(14), SMA(20/50/200), Bollinger Bands %B, 52W Drawdown, 60D/1Y Momentum
- Composite Signal & Action Score (0-100)
- Exact multi-strategy historical backtests (Buy & Hold, SMA Trend, RSI Reversion, Bollinger Bounce)
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import math
import sys
import urllib.parse
from typing import Any

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore

try:
    from apify import Actor
except ImportError:  # pragma: no cover
    Actor = None  # type: ignore

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("global-macro-scanner")
HEADERS = {"User-Agent": "Mozilla/5.0 GlobalMacroScanner/1.0"}


async def http_get_json(client: Any, url: str, timeout: float = 12.0) -> Any:
    if client is not None:
        resp = await client.get(url, timeout=timeout, headers=HEADERS)
        resp.raise_for_status()
        return resp.json()
    import urllib.request

    def _sync():
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    return await asyncio.to_thread(_sync)


def calc_sma(values: list[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) < period or period < 1:
        return out
    wsum = sum(values[:period])
    out[period - 1] = wsum / period
    for i in range(period, len(values)):
        wsum += values[i] - values[i - period]
        out[i] = wsum / period
    return out


def calc_rsi(values: list[float], period: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return out
    gains, losses = [], []
    for i in range(1, period + 1):
        d = values[i] - values[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    ag = sum(gains) / period
    al = sum(losses) / period
    out[period] = 100.0 if al == 0 else 100.0 - (100.0 / (1.0 + ag / al))
    for i in range(period + 1, len(values)):
        d = values[i] - values[i - 1]
        ag = (ag * (period - 1) + max(d, 0.0)) / period
        al = (al * (period - 1) + max(-d, 0.0)) / period
        out[i] = 100.0 if al == 0 else 100.0 - (100.0 / (1.0 + ag / al))
    return out


def calc_bollinger(values: list[float], period: int = 20, k: float = 2.0):
    sma = calc_sma(values, period)
    up: list[float | None] = [None] * len(values)
    lo: list[float | None] = [None] * len(values)
    pb: list[float | None] = [None] * len(values)
    for i in range(period - 1, len(values)):
        m = sma[i]
        assert m is not None
        var = sum((x - m) ** 2 for x in values[i - period + 1 : i + 1]) / period
        sd = math.sqrt(var)
        u, l = m + k * sd, m - k * sd
        up[i], lo[i] = u, l
        pb[i] = (values[i] - l) / (u - l) if u > l else 0.5
    return sma, up, lo, pb


def curve_stats(eq: list[float], trades_pnl: list[float], tdpy: int = 252) -> dict[str, Any]:
    if len(eq) < 2 or eq[0] <= 0:
        return {"totalReturnPct": 0.0, "cagrPct": 0.0, "maxDrawdownPct": 0.0, "sharpe": 0.0, "winRatePct": 0.0, "trades": 0}
    tot = (eq[-1] / eq[0] - 1.0) * 100.0
    yrs = max(len(eq) / tdpy, 0.1)
    cagr = ((eq[-1] / eq[0]) ** (1.0 / yrs) - 1.0) * 100.0 if eq[-1] > 0 else -100.0
    pk, mdd = eq[0], 0.0
    rets = []
    for i, v in enumerate(eq):
        if v > pk:
            pk = v
        dd = (pk - v) / pk * 100.0 if pk > 0 else 0.0
        if dd > mdd:
            mdd = dd
        if i > 0 and eq[i - 1] > 0:
            rets.append(v / eq[i - 1] - 1.0)
    mean_r = sum(rets) / len(rets) if rets else 0.0
    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in rets) / len(rets)) if rets else 0.0
    sharpe = (mean_r / std_r) * math.sqrt(tdpy) if std_r > 0 else 0.0
    wins = sum(1 for p in trades_pnl if p > 0)
    wr = (wins / len(trades_pnl) * 100.0) if trades_pnl else (100.0 if tot > 0 else 0.0)
    return {
        "totalReturnPct": round(tot, 2),
        "cagrPct": round(cagr, 2),
        "maxDrawdownPct": round(mdd, 2),
        "sharpe": round(sharpe, 2),
        "winRatePct": round(wr, 1),
        "trades": len(trades_pnl),
    }


def run_backtests(
    closes: list[float],
    is_crypto: bool,
    fast_ma: int,
    slow_ma: int,
    rsi_buy: float,
    rsi_sell: float,
    fee: float,
) -> dict[str, dict[str, Any]]:
    n = len(closes)
    start = max(slow_ma, 20)
    if n <= start + 10:
        return {}
    tdpy = 365 if is_crypto else 252
    sma_f = calc_sma(closes, fast_ma)
    sma_s = calc_sma(closes, slow_ma)
    rsi14 = calc_rsi(closes, 14)
    _, bb_up, bb_lo, _ = calc_bollinger(closes, 20, 2.0)

    cap = 10000.0
    # 1. Buy & Hold
    sh = (cap * (1 - fee)) / closes[start]
    bh_eq = [sh * closes[i] for i in range(start, n)]
    bh = curve_stats(bh_eq, [bh_eq[-1] - cap], tdpy)

    # 2. SMA Trend
    cash, sh, ent = cap, 0.0, 0.0
    eq_sma, pnl_sma = [], []
    for i in range(start, n):
        p = closes[i]
        f, s = sma_f[i], sma_s[i]
        if f is not None and s is not None:
            if sh == 0 and f > s:
                sh, ent, cash = (cash * (1 - fee)) / p, p, 0.0
            elif sh > 0 and f < s:
                cash = sh * p * (1 - fee)
                pnl_sma.append(p - ent)
                sh = 0.0
        eq_sma.append(cash + sh * p)
    if sh > 0:
        pnl_sma.append(closes[-1] - ent)
    sma = curve_stats(eq_sma, pnl_sma, tdpy)

    # 3. RSI Reversion
    cash, sh, ent = cap, 0.0, 0.0
    eq_rsi, pnl_rsi = [], []
    for i in range(start, n):
        p = closes[i]
        r = rsi14[i]
        if r is not None:
            if sh == 0 and r < rsi_buy:
                sh, ent, cash = (cash * (1 - fee)) / p, p, 0.0
            elif sh > 0 and r > rsi_sell:
                cash = sh * p * (1 - fee)
                pnl_rsi.append(p - ent)
                sh = 0.0
        eq_rsi.append(cash + sh * p)
    if sh > 0:
        pnl_rsi.append(closes[-1] - ent)
    rsi_s = curve_stats(eq_rsi, pnl_rsi, tdpy)

    # 4. Bollinger Bounce
    cash, sh, ent = cap, 0.0, 0.0
    eq_bb, pnl_bb = [], []
    for i in range(start, n):
        p = closes[i]
        if bb_lo[i] is not None and bb_up[i] is not None:
            if sh == 0 and p <= bb_lo[i]:
                sh, ent, cash = (cash * (1 - fee)) / p, p, 0.0
            elif sh > 0 and p >= bb_up[i]:
                cash = sh * p * (1 - fee)
                pnl_bb.append(p - ent)
                sh = 0.0
        eq_bb.append(cash + sh * p)
    if sh > 0:
        pnl_bb.append(closes[-1] - ent)
    bb = curve_stats(eq_bb, pnl_bb, tdpy)

    return {"buyHold": bh, "smaTrend": sma, "rsiReversion": rsi_s, "bollingerBounce": bb}


async def analyze_symbol(
    client: Any,
    symbol: str,
    history_range: str,
    fast_ma: int,
    slow_ma: int,
    rsi_buy: float,
    rsi_sell: float,
    fee: float,
    ts_utc: str,
) -> dict[str, Any] | None:
    enc = urllib.parse.quote(symbol.strip(), safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range={history_range}&interval=1d"
    try:
        data = await http_get_json(client, url)
        res = data["chart"]["result"][0]
    except Exception as e:
        logger.warning("Failed to fetch %s: %s", symbol, e)
        return None

    meta = res.get("meta") or {}
    timestamps = res.get("timestamp") or []
    quote = (res.get("indicators") or {}).get("quote", [{}])[0]
    raw_c = quote.get("close") or []
    raw_v = quote.get("volume") or []

    dates, closes, vols = [], [], []
    for i in range(len(timestamps)):
        c = raw_c[i] if i < len(raw_c) else None
        if c is None or math.isnan(c) or c <= 0:
            continue
        dates.append(dt.datetime.fromtimestamp(timestamps[i], tz=dt.timezone.utc).strftime("%Y-%m-%d"))
        closes.append(float(c))
        vols.append(float(raw_v[i]) if i < len(raw_v) and raw_v[i] is not None else 0.0)

    if len(closes) < max(slow_ma + 10, 65):
        return None

    last_p = closes[-1]
    chg1d = (last_p / closes[-2] - 1.0) * 100.0
    mom20 = (last_p / closes[-21] - 1.0) * 100.0
    mom60 = (last_p / closes[-61] - 1.0) * 100.0
    mom1y = (last_p / closes[-252] - 1.0) * 100.0 if len(closes) >= 252 else (last_p / closes[0] - 1.0) * 100.0

    sma_f = calc_sma(closes, fast_ma)[-1]
    sma_s = calc_sma(closes, slow_ma)[-1]
    sma200 = calc_sma(closes, 200)[-1] if len(closes) >= 200 else None
    rsi14 = calc_rsi(closes, 14)[-1]
    _, _, _, pb_arr = calc_bollinger(closes, 20, 2.0)
    pct_b = pb_arr[-1]

    hi_52w = max(closes[-252:] if len(closes) >= 252 else closes)
    dd_52w = (last_p / hi_52w - 1.0) * 100.0
    avg_v = sum(vols[-21:-1]) / 20.0 if len(vols) >= 21 else 0.0
    vol_ratio = (vols[-1] / avg_v) if avg_v > 0 else 1.0

    score = 50
    reasons: list[str] = []
    if rsi14 is not None:
        if rsi14 <= 32:
            score += 24
            reasons.append(f"Deeply oversold RSI({rsi14:.1f})")
        elif rsi14 <= 40:
            score += 12
            reasons.append(f"Low RSI({rsi14:.1f})")
        elif rsi14 >= 72:
            score -= 22
            reasons.append(f"Overbought RSI({rsi14:.1f})")
    if pct_b is not None:
        if pct_b <= 0.12:
            score += 16
            reasons.append("Touching lower Bollinger Band")
        elif pct_b >= 0.92:
            score -= 14
            reasons.append("Touching upper Bollinger Band")
    if sma_f and sma_s:
        if sma_f > sma_s and last_p > sma_f:
            score += 10
            reasons.append(f"Bullish trend (MA{fast_ma} > MA{slow_ma})")
        elif sma_f < sma_s and last_p < sma_s:
            score -= 6
            reasons.append(f"Bearish trend (MA{fast_ma} < MA{slow_ma})")
    if sma200 and last_p > sma200:
        score += 6
        reasons.append("Above MA200")
    if dd_52w <= -15:
        score += 8
        reasons.append(f"52W pullback {dd_52w:.1f}%")
    if mom60 > 5:
        score += 6
        reasons.append(f"Strong 60D momentum ({mom60:+.1f}%)")

    score = max(0, min(100, int(round(score))))
    if score >= 72:
        signal = "BUY_DIP"
    elif score >= 60 and sma_f and sma_s and sma_f > sma_s:
        signal = "TREND_UP"
    elif score <= 34 or (rsi14 is not None and rsi14 >= 72):
        signal = "TAKE_PROFIT"
    else:
        signal = "WATCH"

    is_crypto = symbol.upper().endswith("-USD")
    bt = run_backtests(closes, is_crypto, fast_ma, slow_ma, rsi_buy, rsi_sell, fee)
    best_name, best_ret = max(((k, v["totalReturnPct"]) for k, v in bt.items()), key=lambda kv: kv[1])

    return {
        "symbol": symbol.upper(),
        "currency": meta.get("currency", "USD"),
        "exchange": meta.get("exchangeName", ""),
        "lastDate": dates[-1],
        "price": round(last_p, 4),
        "change1dPct": round(chg1d, 2),
        "momentum20dPct": round(mom20, 2),
        "momentum60dPct": round(mom60, 2),
        "momentum1yPct": round(mom1y, 2),
        "rsi14": round(rsi14, 1) if rsi14 is not None else None,
        "smaFast": round(sma_f, 4) if sma_f else None,
        "smaSlow": round(sma_s, 4) if sma_s else None,
        "sma200": round(sma200, 4) if sma200 else None,
        "bollingerPctB": round(pct_b, 2) if pct_b is not None else None,
        "drawdown52wPct": round(dd_52w, 2),
        "volumeRatio20d": round(vol_ratio, 2),
        "signal": signal,
        "signalScore": score,
        "reasons": reasons,
        "bestStrategy": best_name,
        "bestStrategyReturnPct": best_ret,
        "buyHoldReturnPct": bt["buyHold"]["totalReturnPct"],
        "buyHoldMaxDrawdownPct": bt["buyHold"]["maxDrawdownPct"],
        "backtestDetails": bt,
        "scannedAtUtc": ts_utc,
    }


async def run_scan(actor_input: dict[str, Any]) -> list[dict[str, Any]]:
    symbols = actor_input.get("symbols") or ["SPY", "QQQ", "NVDA", "GLD", "TLT", "INDA", "VGK", "1155.KL", "BTC-USD", "ETH-USD"]
    history_range = str(actor_input.get("historyRange", "2y"))
    fast_ma = int(actor_input.get("fastMa", 20))
    slow_ma = int(actor_input.get("slowMa", 50))
    rsi_buy = float(actor_input.get("rsiBuyBelow", 34))
    rsi_sell = float(actor_input.get("rsiSellAbove", 68))
    fee = float(actor_input.get("commissionPct", 0.1)) / 100.0
    ts_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    client_ctx = httpx.AsyncClient(follow_redirects=True) if httpx is not None else None
    try:
        client = await client_ctx.__aenter__() if client_ctx is not None else None
        tasks = [
            analyze_symbol(client, sym, history_range, fast_ma, slow_ma, rsi_buy, rsi_sell, fee, ts_utc)
            for sym in symbols
        ]
        results = [r for r in await asyncio.gather(*tasks) if r is not None]
    finally:
        if client_ctx is not None:
            await client_ctx.__aexit__(None, None, None)

    results.sort(key=lambda x: x["signalScore"], reverse=True)
    return results


async def main() -> None:
    if Actor is not None:
        async with Actor:
            actor_input = await Actor.get_input() or {}
            rows = await run_scan(actor_input)
            if rows:
                await Actor.push_data(rows)
            Actor.log.info(f"Scanned & backtested {len(rows)} global symbols.")
    else:
        rows = await run_scan({})
        print(json.dumps(rows[:4], indent=2))
        print(f"Total scanned & backtested symbols: {len(rows)}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
