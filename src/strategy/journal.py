import json
from datetime import date
from typing import Dict, List

from src.data.store import append_suggestion, load_config


def create_suggestion(
    symbol: str,
    run_date: date,
    verdict: str,
    trade_plan: Dict,
    thesis: str = "",
    invalidation: str = "",
    flags: List[str] = None,
    model: str = "",
) -> Dict:
    """Create a suggestion record.

    Args:
        symbol: Stock symbol
        run_date: Date of the run
        verdict: TAKE, WATCH, or SKIP
        trade_plan: Trade plan dictionary
        thesis: LLM thesis (if available)
        invalidation: What would prove thesis wrong
        flags: Any special flags
        model: LLM model used

    Returns:
        Suggestion dictionary
    """
    config = load_config()
    rules_version = config.get("version", "v1")

    # Create snapshot of all indicator values
    snapshot = {
        "close": trade_plan.get("close"),
        "entry_low": trade_plan.get("entry_low"),
        "entry_high": trade_plan.get("entry_high"),
        "stop": trade_plan.get("stop"),
        "target": trade_plan.get("target"),
        "rr": trade_plan.get("rr"),
        "qty": trade_plan.get("qty"),
        "risk_per_share": trade_plan.get("risk_per_share"),
        "reward_per_share": trade_plan.get("reward_per_share"),
        "swing_low_10d": trade_plan.get("swing_low_10d"),
        "high_20d": trade_plan.get("high_20d"),
        "atr14": trade_plan.get("atr14"),
    }

    # Create suggestion ID
    suggestion_id = f"{run_date.strftime('%Y%m%d')}-{symbol}"

    return {
        "id": suggestion_id,
        "run_date": run_date,
        "symbol": symbol,
        "verdict": verdict,
        "entry_low": trade_plan.get("entry_low"),
        "entry_high": trade_plan.get("entry_high"),
        "stop": trade_plan.get("stop"),
        "target": trade_plan.get("target"),
        "rr": trade_plan.get("rr"),
        "qty": trade_plan.get("qty"),
        "risk_amount": trade_plan.get("risk_amount"),
        "snapshot_json": json.dumps(snapshot),
        "thesis": thesis,
        "invalidation": invalidation,
        "flags": "|".join(flags) if flags else "",
        "rules_version": rules_version,
        "model": model,
    }


def save_suggestions(suggestions: List[Dict]) -> None:
    """Save all suggestions to CSV."""
    for suggestion in suggestions:
        append_suggestion(suggestion)


def create_skip_suggestion(
    symbol: str,
    run_date: date,
    reason: str,
    trade_plan: Dict = None,
) -> Dict:
    """Create a suggestion record for a skipped symbol.

    This ensures we log rejected candidates too.
    """
    config = load_config()
    rules_version = config.get("version", "v1")

    # Create minimal trade plan if not provided
    if trade_plan is None:
        trade_plan = {
            "close": 0,
            "entry_low": 0,
            "entry_high": 0,
            "stop": 0,
            "target": 0,
            "rr": 0,
            "qty": 0,
            "risk_amount": 0,
        }

    snapshot = {
        "rejection_reason": reason,
    }

    suggestion_id = f"{run_date.strftime('%Y%m%d')}-{symbol}"

    return {
        "id": suggestion_id,
        "run_date": run_date,
        "symbol": symbol,
        "verdict": "SKIP",
        "entry_low": trade_plan.get("entry_low", 0),
        "entry_high": trade_plan.get("entry_high", 0),
        "stop": trade_plan.get("stop", 0),
        "target": trade_plan.get("target", 0),
        "rr": trade_plan.get("rr", 0),
        "qty": trade_plan.get("qty", 0),
        "risk_amount": trade_plan.get("risk_amount", 0),
        "snapshot_json": json.dumps(snapshot),
        "thesis": "",
        "invalidation": "",
        "flags": reason,
        "rules_version": rules_version,
        "model": "",
    }
