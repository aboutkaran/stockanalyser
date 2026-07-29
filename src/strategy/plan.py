import math
from typing import Optional, Dict, List

import pandas as pd

from src.indicators.indicators import find_resistance_levels, find_nearest_resistance


def compute_trade_plan(df: pd.DataFrame, config: dict) -> Optional[Dict]:
    """Compute entry, stop, target, and position size for a symbol.

    Args:
        df: DataFrame with indicators computed
        config: Configuration dictionary

    Returns:
        Trade plan dict or None if trade not viable
    """
    if df.empty or len(df) < 20:
        return None

    last_row = df.iloc[-1]
    close = last_row["close"]
    atr14 = last_row.get("atr14")
    high_20d = last_row.get("high_20d")

    # Use last 10-day low if swing_low_10d is NaN
    swing_low_10d = last_row.get("swing_low_10d")
    if pd.isna(swing_low_10d):
        swing_low_10d = df["low"].tail(10).min()

    # Skip if key indicators are missing
    if pd.isna(atr14) or pd.isna(swing_low_10d) or pd.isna(high_20d):
        return None

    # Entry calculation
    entry_mid = close
    entry_band_pct = config["gate4_viability"]["entry_band_pct"]
    entry_low = entry_mid * (1 - entry_band_pct)
    entry_high = entry_mid * (1 + entry_band_pct)

    # Stop calculation
    # Stop = min(swing_low_10d * 0.995, entry_mid - atr_multiple * atr14)
    # whichever gives MORE room
    atr_multiple = config["gate4_viability"]["atr_multiple"]
    stop_from_swing = swing_low_10d * 0.995
    stop_from_atr = entry_mid - atr_multiple * atr14

    # Use whichever gives MORE room (higher stop = more room)
    stop = max(stop_from_swing, stop_from_atr)

    # Ensure stop is below entry
    if stop >= entry_mid:
        stop = entry_mid - atr_multiple * atr14

    # Target calculation
    # Find resistance levels
    resistance_levels = find_resistance_levels(df["high"], df["low"], df["close"])
    target = find_nearest_resistance(close, resistance_levels)

    # If no resistance found within reason, use 2.5x risk
    risk = entry_mid - stop
    if target is None or target <= entry_mid:
        target = entry_mid + (2.5 * risk)

    # Risk-reward calculation
    reward = target - entry_mid
    if risk <= 0:
        return None

    rr = reward / risk

    # Position sizing
    account_size = config["account"]["size"]
    risk_per_trade_pct = config["account"]["risk_per_trade_pct"]
    risk_budget = account_size * risk_per_trade_pct
    qty = math.floor(risk_budget / risk)

    if qty < 1:
        return None

    return {
        "symbol": last_row.get("symbol", ""),
        "close": close,
        "entry_low": round(entry_low, 2),
        "entry_high": round(entry_high, 2),
        "stop": round(stop, 2),
        "target": round(target, 2),
        "rr": round(rr, 2),
        "qty": qty,
        "risk_amount": round(risk * qty, 2),
        "risk_per_share": round(risk, 2),
        "reward_per_share": round(reward, 2),
        "swing_low_10d": round(swing_low_10d, 2),
        "high_20d": round(high_20d, 2),
        "atr14": round(atr14, 2),
    }
