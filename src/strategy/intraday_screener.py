"""Intraday screener for 2-3 day hold trades.

Finds entry setups (pullback + breakout) and checks exit signals
for recently suggested stocks.
"""
from typing import Dict, List, Optional
import pandas as pd
import numpy as np


def find_entry_setups(candidates: List[Dict], config: Dict) -> List[Dict]:
    """Find stocks ready for 2-3 day hold entry.

    Args:
        candidates: List of dicts with computed indicators
        config: intraday_rules.yaml config

    Returns:
        List of setup dicts with entry details
    """
    entry_cfg = config.get("entry", {})
    setups = []

    for c in candidates:
        df = c.get("df")
        if df is None or len(df) < 30:
            continue

        symbol = c.get("symbol", "")
        close = df["close"].iloc[-1]
        rsi = c.get("rsi14", 50)
        adx = c.get("adx14", 0)
        atr = c.get("atr14", 0)
        vol_ratio = c.get("vol_ratio", 1.0)
        ema20 = c.get("ema20", 0)
        ema50 = c.get("ema50", 0)
        high_20d = c.get("high_20d", 0)
        turnover = c.get("turnover", 0)

        if close < entry_cfg.get("min_price", 50):
            continue
        if turnover < entry_cfg.get("min_turnover_cr", 10) * 1e7:
            continue

        setup = None

        # Pullback setup: uptrend + dip + healthy RSI
        if ema20 > ema50 and high_20d > 0:
            pullback_pct = (high_20d - close) / high_20d * 100
            if (entry_cfg.get("pullback_min_pct", 2) <= pullback_pct <= entry_cfg.get("pullback_max_pct", 8)
                    and entry_cfg.get("pullback_rsi_min", 40) <= rsi <= entry_cfg.get("pullback_rsi_max", 60)
                    and adx >= entry_cfg.get("min_adx", 15)
                    and vol_ratio >= entry_cfg.get("min_vol_ratio", 0.6)):

                stop_dist = atr * entry_cfg.get("atr_stop_multiple", 1.5)
                stop = close - stop_dist
                target_dist = stop_dist * entry_cfg.get("min_rr", 2.0)
                target = close + target_dist
                rr = target_dist / stop_dist if stop_dist > 0 else 0

                if rr >= entry_cfg.get("min_rr", 2.0):
                    risk_amount = config.get("account", {}).get("size", 100000) * config.get("account", {}).get("risk_per_trade_pct", 0.01)
                    qty = int(risk_amount / stop_dist) if stop_dist > 0 else 0

                    setup = {
                        "symbol": symbol,
                        "setup_type": "PULLBACK",
                        "close": close,
                        "entry_low": close - close * 0.005,
                        "entry_high": close + close * 0.005,
                        "stop": round(stop, 2),
                        "target": round(target, 2),
                        "rr": round(rr, 2),
                        "qty": qty,
                        "risk_amount": round(risk_amount, 0),
                        "risk_per_share": round(stop_dist, 2),
                        "rsi14": rsi,
                        "adx14": adx,
                        "atr14": atr,
                        "vol_ratio": vol_ratio,
                        "ema20": ema20,
                        "ema50": ema50,
                        "pullback_pct": round(pullback_pct, 1),
                        "thesis": f"Pullback {pullback_pct:.1f}% in uptrend, RSI {rsi:.0f}, ADX {adx:.0f}",
                    }

        # Breakout setup: new high + volume + momentum
        if close >= high_20d * 0.99 and vol_ratio >= entry_cfg.get("breakout_vol_ratio", 1.5):
            if rsi >= entry_cfg.get("breakout_rsi_min", 55) and ema20 > ema50:
                stop_dist = atr * entry_cfg.get("atr_stop_multiple", 1.5)
                stop = close - stop_dist
                target_dist = stop_dist * entry_cfg.get("min_rr", 2.0)
                target = close + target_dist
                rr = target_dist / stop_dist if stop_dist > 0 else 0

                if rr >= entry_cfg.get("min_rr", 2.0):
                    risk_amount = config.get("account", {}).get("size", 100000) * config.get("account", {}).get("risk_per_trade_pct", 0.01)
                    qty = int(risk_amount / stop_dist) if stop_dist > 0 else 0

                    setup = {
                        "symbol": symbol,
                        "setup_type": "BREAKOUT",
                        "close": close,
                        "entry_low": close - close * 0.005,
                        "entry_high": close + close * 0.005,
                        "stop": round(stop, 2),
                        "target": round(target, 2),
                        "rr": round(rr, 2),
                        "qty": qty,
                        "risk_amount": round(risk_amount, 0),
                        "risk_per_share": round(stop_dist, 2),
                        "rsi14": rsi,
                        "adx14": adx,
                        "atr14": atr,
                        "vol_ratio": vol_ratio,
                        "ema20": ema20,
                        "ema50": ema50,
                        "pullback_pct": 0,
                        "thesis": f"Breakout above 20-day high, volume {vol_ratio:.1f}x, RSI {rsi:.0f}",
                    }

        if setup:
            setups.append(setup)

    setups.sort(key=lambda x: x.get("rr", 0), reverse=True)
    return setups


def check_exit_signals(
    recent_suggestions: List[Dict],
    current_data: Dict[str, Dict],
    config: Dict,
) -> List[Dict]:
    """Check if recently suggested stocks should be exited.

    Args:
        recent_suggestions: List of suggestions from last 5 days
        current_data: Dict of symbol -> current indicators
        config: intraday_rules.yaml config

    Returns:
        List of exit/hold signals
    """
    exit_cfg = config.get("exit", {})
    signals = []

    for sug in recent_suggestions:
        symbol = sug.get("symbol", "")
        entry_price = sug.get("entry_low", 0)
        suggestion_date = sug.get("date", "")

        current = current_data.get(symbol)
        if not current:
            continue

        close = current.get("close", 0)
        rsi = current.get("rsi14", 50)
        ema20 = current.get("ema20", 0)
        vol_ratio = current.get("vol_ratio", 1.0)

        pnl_pct = ((close - entry_price) / entry_price * 100) if entry_price > 0 else 0

        action = "HOLD"
        reason = ""

        # Exit conditions
        if rsi >= exit_cfg.get("overbought_rsi", 70):
            action = "EXIT"
            reason = f"RSI overbought at {rsi:.0f}"
        elif close < ema20 and vol_ratio < 0.8:
            action = "EXIT"
            reason = f"Price below EMA20, low volume"
        elif rsi <= exit_cfg.get("weak_rsi", 35):
            action = "EXIT"
            reason = f"RSI weak at {rsi:.0f}, momentum fading"

        signals.append({
            "symbol": symbol,
            "action": action,
            "entry_price": entry_price,
            "current_price": close,
            "pnl_pct": round(pnl_pct, 1),
            "rsi": rsi,
            "reason": reason,
            "suggestion_date": suggestion_date,
        })

    return signals
