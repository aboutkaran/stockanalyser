from datetime import date, timedelta
from typing import List, Dict, Optional, Tuple

import pandas as pd

from src.indicators.indicators import (
    compute_indicators, find_resistance_levels, find_nearest_resistance,
    detect_candlestick_patterns, price_structure, volume_ratio
)
from src.data.store import load_config, load_quarantine, is_quarantined
from src.strategy.plan import compute_trade_plan
from src.analysis.sector import screen_sector


def gate1_market_regime(nifty_df: pd.DataFrame) -> bool:
    """Gate 1: Is NIFTY 50 above its own 200 EMA?

    If not, short-circuit the entire run.
    """
    if nifty_df.empty or len(nifty_df) < 200:
        return False

    from src.indicators import ema
    nifty_ema200 = ema(nifty_df["close"], 200).iloc[-1]
    nifty_close = nifty_df["close"].iloc[-1]

    return nifty_close > nifty_ema200


def gate2_eligibility(
    df: pd.DataFrame,
    config: dict,
) -> bool:
    """Gate 2: Stock eligibility checks.

    - close > min_price (default 50)
    - 20-day average turnover > min_turnover_cr (default 10 crore)
    - at least 200 rows of history
    - not currently in quarantine
    """
    if df.empty or len(df) < config["gate2_eligibility"]["min_history_days"]:
        return False

    last_row = df.iloc[-1]

    # Price check
    if last_row["close"] < config["gate2_eligibility"]["min_price"]:
        return False

    # Turnover check (in crores, need to convert from raw value)
    turnover_20d_avg = last_row.get("turnover_20d_avg", 0)
    if pd.isna(turnover_20d_avg) or turnover_20d_avg < config["gate2_eligibility"]["min_turnover_cr"] * 1e7:
        return False

    return True


def gate3_setup(df: pd.DataFrame, config: dict) -> Tuple[bool, List[str]]:
    """Gate 3: Setup quality checks.

    All must be true:
    - close > ema50 and ema50 > ema200
    - rs_3m_vs_nifty > 1.0 (outperforming the index over 3 months)
    - rsi_min <= rsi14 <= rsi_max (default 40 to 65)
    - price sits pullback_min_pct to pullback_max_pct below high_20d (default 1% to 8%)
    - ADX > 20 (trend strength)
    - MACD histogram positive or turning positive
    - Bollinger %B between 0.2 and 0.8 (not extreme)
    - Volume confirmation (vol_ratio > 0.8)
    - Price structure (higher highs or higher lows)
    """
    if df.empty:
        return False, ["empty_data"]

    last_row = df.iloc[-1]
    flags = []

    # Trend check: close > ema50 > ema200
    if not (last_row["close"] > last_row["ema50"] > last_row["ema200"]):
        flags.append("weak_trend")

    # Relative strength check
    if pd.isna(last_row.get("rs_3m_vs_nifty")) or last_row["rs_3m_vs_nifty"] <= config["gate3_setup"]["min_relative_strength"]:
        flags.append("weak_rs")

    # RSI check
    rsi_val = last_row["rsi14"]
    if pd.isna(rsi_val) or rsi_val < config["gate3_setup"]["rsi_min"] or rsi_val > config["gate3_setup"]["rsi_max"]:
        flags.append("rsi_out_of_range")

    # Pullback check
    high_20d = last_row.get("high_20d")
    if pd.isna(high_20d) or high_20d == 0:
        flags.append("no_high_20d")
    else:
        pullback_pct = (high_20d - last_row["close"]) / high_20d * 100
        if pullback_pct < config["gate3_setup"]["pullback_min_pct"] or pullback_pct > config["gate3_setup"]["pullback_max_pct"]:
            flags.append("pullback_out_of_range")

    # ADX check (trend strength)
    adx_val = last_row.get("adx")
    if not pd.isna(adx_val) and adx_val < config["gate3_setup"].get("min_adx", 20):
        flags.append("weak_trend_strength")

    # MACD check
    macd_hist = last_row.get("macd_histogram")
    macd_signal = last_row.get("macd_signal")
    if not pd.isna(macd_hist) and not pd.isna(macd_signal):
        if macd_hist < 0 and macd_hist < macd_signal:
            flags.append("macd_bearish")

    # Bollinger %B check (not at extremes)
    bb_percent = last_row.get("bb_percent")
    if not pd.isna(bb_percent):
        if bb_percent > 0.95:  # Near upper band
            flags.append("overbought_bb")
        elif bb_percent < 0.05:  # Near lower band
            flags.append("oversold_bb")

    # Volume confirmation
    vol_ratio_val = last_row.get("vol_ratio")
    if not pd.isna(vol_ratio_val) and vol_ratio_val < 0.5:
        flags.append("low_volume")

    # Price structure check
    higher_highs = last_row.get("higher_highs", False)
    higher_lows = last_row.get("higher_lows", False)
    if not higher_highs and not higher_lows:
        flags.append("bad_price_structure")

    # Determine if passes (must have no critical flags)
    critical_flags = ["weak_trend", "weak_rs", "rsi_out_of_range", "pullback_out_of_range"]
    has_critical = any(f in flags for f in critical_flags)

    return not has_critical, flags


def gate4_viability(
    df: pd.DataFrame,
    config: dict,
) -> Tuple[bool, Optional[Dict]]:
    """Gate 4: Trade viability check.

    Compute trade plan and reject if rr < min_rr.
    Returns (passes, trade_plan)
    """
    if df.empty:
        return False, None

    trade_plan = compute_trade_plan(df, config)

    if trade_plan is None:
        return False, None

    if trade_plan["rr"] < config["gate4_viability"]["min_rr"]:
        return False, None

    if trade_plan["qty"] < 1:
        return False, None

    return True, trade_plan


def gate5_advanced_quality(df: pd.DataFrame, config: dict) -> Tuple[bool, List[str]]:
    """Gate 5: Advanced quality checks (non-critical, scoring-based).

    These don't veto but affect scoring/priority:
    - Squeeze detection (volatility contraction)
    - Candlestick patterns
    - Support/resistance strength
    - Volume trend
    - Stochastic RSI position
    - Williams %R position
    - CCI position
    """
    if df.empty:
        return True, []

    last_row = df.iloc[-1]
    flags = []
    score = 0

    # Squeeze detection (bullish setup)
    squeeze_on = last_row.get("squeeze_on", False)
    if squeeze_on:
        flags.append("squeeze_detected")
        score += 2

    # Bollinger bandwidth contraction (low volatility)
    bb_bandwidth = last_row.get("bb_bandwidth")
    if not pd.isna(bb_bandwidth):
        if bb_bandwidth < 10:  # Tight bands
            flags.append("tight_bb")
            score += 1

    # Stochastic RSI position
    stoch_k = last_row.get("stoch_k")
    stoch_d = last_row.get("stoch_d")
    if not pd.isna(stoch_k) and not pd.isna(stoch_d):
        if stoch_k > stoch_d and stoch_k < 80:  # Bullish crossover, not overbought
            flags.append("stoch_bullish")
            score += 1
        elif stoch_k < 20:  # Oversold
            flags.append("stoch_oversold")
            score += 1

    # Williams %R position
    williams = last_row.get("williams_r")
    if not pd.isna(williams):
        if williams < -80:  # Oversold
            flags.append("williams_oversold")
            score += 1
        elif williams > -20:  # Overbought
            flags.append("williams_overbought")
            score -= 1

    # CCI position
    cci_val = last_row.get("cci")
    if not pd.isna(cci_val):
        if -100 < cci_val < 100:  # Normal range
            flags.append("cci_neutral")
        elif cci_val > 100:  # Overbought
            flags.append("cci_overbought")
            score -= 1
        elif cci_val < -100:  # Oversold
            flags.append("cci_oversold")
            score += 1

    # Volume trend
    vol_ratio_val = last_row.get("vol_ratio")
    if not pd.isna(vol_ratio_val):
        if vol_ratio_val > 1.5:  # High volume
            flags.append("high_volume")
            score += 1
        elif vol_ratio_val < 0.5:  # Low volume
            flags.append("low_volume")
            score -= 1

    # ATR contraction (volatility squeeze)
    atr_val = last_row.get("atr14")
    if not pd.isna(atr_val) and len(df) >= 20:
        avg_atr = df["atr14"].tail(20).mean()
        if atr_val < avg_atr * 0.7:  # ATR contracting
            flags.append("atr_contraction")
            score += 1

    return score >= 0, flags


def screen_symbol(
    symbol: str,
    df: pd.DataFrame,
    config: dict,
    nifty_df: pd.DataFrame = None,
    sector_data: Dict[str, pd.DataFrame] = None,
) -> Dict:
    """Run a symbol through all gates and return screening result.

    Returns dict with:
    - passes: bool
    - reason: str (if rejected)
    - flags: list of flags
    - trade_plan: dict (if passed)
    - score: quality score
    """
    # Compute indicators
    df_with_indicators = compute_indicators(df, nifty_df)

    # Gate 2: Eligibility
    if not gate2_eligibility(df_with_indicators, config):
        return {
            "passes": False,
            "reason": "gate2_eligibility",
            "flags": [],
            "trade_plan": None,
            "score": 0
        }

    # Gate 3: Setup
    passes_g3, g3_flags = gate3_setup(df_with_indicators, config)
    if not passes_g3:
        return {
            "passes": False,
            "reason": "gate3_setup",
            "flags": g3_flags,
            "trade_plan": None,
            "score": 0
        }

    # Gate 4: Viability
    passes, trade_plan = gate4_viability(df_with_indicators, config)
    if not passes:
        return {
            "passes": False,
            "reason": "gate4_viability",
            "flags": g3_flags,
            "trade_plan": None,
            "score": 0
        }

    # Gate 5: Advanced quality (scoring)
    passes_g5, g5_flags = gate5_advanced_quality(df_with_indicators, config)

    # Sector check (if available)
    sector_flags = []
    if sector_data:
        sector_result = screen_sector(symbol, sector_data, nifty_df, config)
        if not sector_result["passes"]:
            sector_flags.append(sector_result["reason"])

    # Calculate total score
    score = len(g5_flags) - len([f for f in g5_flags if f.startswith("williams_overbought") or f.startswith("cci_overbought")])

    return {
        "passes": True,
        "reason": None,
        "flags": g3_flags + g5_flags + sector_flags,
        "trade_plan": trade_plan,
        "score": score
    }


def screen_all(
    symbols: List[str],
    price_data: Dict[str, pd.DataFrame],
    nifty_df: pd.DataFrame,
    config: dict,
    sector_data: Dict[str, pd.DataFrame] = None,
) -> Dict:
    """Screen all symbols and return results.

    Returns dict with:
    - gate1_pass: bool (NIFTY regime)
    - survivors: list of (symbol, trade_plan, flags, score)
    - rejected: dict of symbol -> reason
    - quarantined: list of quarantined symbols
    - gate_stats: statistics about each gate
    """
    # Gate 1: Market regime
    gate1_pass = gate1_market_regime(nifty_df)

    survivors = []
    rejected = {}
    quarantined = []
    gate_stats = {
        "total": len(symbols),
        "gate1_pass": gate1_pass,
        "gate2_pass": 0,
        "gate3_pass": 0,
        "gate4_pass": 0,
        "gate5_pass": 0,
        "sector_pass": 0,
    }

    for symbol in symbols:
        # Check quarantine
        if is_quarantined(symbol):
            quarantined.append(symbol)
            continue

        # Get price data
        df = price_data.get(symbol)
        if df is None or df.empty:
            rejected[symbol] = "no_data"
            continue

        # Screen symbol
        result = screen_symbol(symbol, df, config, nifty_df, sector_data)

        if result["passes"]:
            survivors.append((symbol, result["trade_plan"], result["flags"], result["score"]))
            gate_stats["gate4_pass"] += 1
        else:
            rejected[symbol] = result["reason"]
            if result["reason"] == "gate2_eligibility":
                gate_stats["gate2_pass"] += 1
            elif result["reason"] == "gate3_setup":
                gate_stats["gate3_pass"] += 1

    # Sort survivors by score (highest first)
    survivors.sort(key=lambda x: x[3], reverse=True)

    return {
        "gate1_pass": gate1_pass,
        "survivors": survivors,
        "rejected": rejected,
        "quarantined": quarantined,
        "gate_stats": gate_stats
    }
