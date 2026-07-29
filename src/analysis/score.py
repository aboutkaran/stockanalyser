from datetime import date, timedelta
from typing import Dict, List, Optional

import pandas as pd

from src.data.datasource import DataSource
from src.data.store import load_suggestions, append_outcome, load_outcomes


def grade_suggestion(
    suggestion: Dict,
    price_data: pd.DataFrame,
    grading_date: date,
) -> Dict:
    """Grade a single suggestion based on price action since entry.

    Args:
        suggestion: Suggestion dictionary
        price_data: Price data since suggestion date
        grading_date: Date to grade on

    Returns:
        Outcome dictionary
    """
    entry_date = pd.to_datetime(suggestion["run_date"]).date()
    entry_price = (suggestion["entry_low"] + suggestion["entry_high"]) / 2
    stop = suggestion["stop"]
    target = suggestion["target"]

    # Filter price data from entry date to grading date
    mask = (price_data["date"] >= entry_date) & (price_data["date"] <= grading_date)
    window_data = price_data[mask].sort_values("date")

    if window_data.empty:
        return None

    # Check bar by bar (chronological order)
    result = "OPEN"
    max_favourable = 0
    max_adverse = 0

    for _, row in window_data.iterrows():
        high = row["high"]
        low = row["low"]
        close = row["close"]

        # Calculate excursion from entry
        favourable = ((high - entry_price) / entry_price) * 100
        adverse = ((low - entry_price) / entry_price) * 100

        max_favourable = max(max_favourable, favourable)
        max_adverse = min(max_adverse, adverse)

        # Check if stop or target was hit
        if low <= stop:
            result = "LOSS"
            break
        elif high >= target:
            result = "WIN"
            break

    # If neither was hit and window is closed (10 or 20 trading days)
    days_elapsed = len(window_data)
    if result == "OPEN":
        if days_elapsed >= 20:
            result = "DRIFT"
        elif days_elapsed >= 10:
            result = "OPEN"  # Still open at 10-day mark

    # Calculate return percentage
    last_close = window_data.iloc[-1]["close"]
    return_pct = ((last_close - entry_price) / entry_price) * 100

    return {
        "suggestion_id": suggestion["id"],
        "days_elapsed": days_elapsed,
        "result": result,
        "return_pct": round(return_pct, 2),
        "max_favourable": round(max_favourable, 2),
        "max_adverse": round(max_adverse, 2),
        "graded_on": grading_date,
    }


def grade_suggestions(
    data_source: DataSource,
    lookback_days: List[int] = [10, 20],
) -> List[Dict]:
    """Grade all ungraded suggestions from N trading days ago.

    Args:
        data_source: Data provider
        lookback_days: List of trading day lookbacks to check

    Returns:
        List of outcomes
    """
    suggestions = load_suggestions()
    outcomes = load_outcomes()

    # Get already graded suggestion IDs
    graded_ids = set(outcomes["suggestion_id"].values) if not outcomes.empty else set()

    # Filter to TAKE suggestions only (not SKIP or WATCH)
    take_suggestions = suggestions[suggestions["verdict"] == "TAKE"]

    new_outcomes = []

    for _, suggestion in take_suggestions.iterrows():
        # Skip if already graded
        if suggestion["id"] in graded_ids:
            continue

        # Get suggestion date
        suggestion_date = pd.to_datetime(suggestion["run_date"]).date()

        # Check if this suggestion is old enough to grade
        today = date.today()
        days_since = (today - suggestion_date).days

        # Need at least 10 trading days (~14 calendar days)
        if days_since < 14:
            continue

        # Fetch price data since suggestion
        try:
            price_data = data_source.get_daily_bars(
                suggestion["symbol"],
                suggestion_date,
                today,
            )
        except Exception as e:
            print(f"Error fetching data for {suggestion['symbol']}: {e}")
            continue

        # Grade at 10 and 20 trading days
        for lookback in lookback_days:
            # Calculate grading date (approximate trading days)
            grading_date = suggestion_date + timedelta(days=int(lookback * 1.4))

            if grading_date > today:
                grading_date = today

            outcome = grade_suggestion(suggestion.to_dict(), price_data, grading_date)

            if outcome is not None:
                new_outcomes.append(outcome)

    # Save new outcomes
    for outcome in new_outcomes:
        append_outcome(outcome)

    return new_outcomes


def compute_weekly_stats(outcomes: pd.DataFrame) -> Dict:
    """Compute weekly statistics from outcomes.

    Args:
        outcomes: Outcomes DataFrame

    Returns:
        Statistics dictionary
    """
    if outcomes.empty:
        return {
            "total_suggested": 0,
            "wins": 0,
            "losses": 0,
            "drifted": 0,
            "avg_win_pct": 0,
            "avg_loss_pct": 0,
            "net_pnl": 0,
            "hit_rate": 0,
            "realised_rr": 0,
            "llm_vetoed": 0,
            "gate4_rejected": 0,
            "avg_max_adverse": 0,
            "avg_stop_distance": 0,
            "stop_analysis": "",
            "account_size": 100000,
        }

    # Filter to graded results only (not OPEN)
    graded = outcomes[outcomes["result"].isin(["WIN", "LOSS", "DRIFT"])]

    wins = graded[graded["result"] == "WIN"]
    losses = graded[graded["result"] == "LOSS"]
    drifted = graded[graded["result"] == "DRIFT"]

    total = len(graded)
    win_count = len(wins)
    loss_count = len(losses)

    win_rate = win_count / total * 100 if total > 0 else 0

    avg_win = wins["return_pct"].mean() if not wins.empty else 0
    avg_loss = abs(losses["return_pct"].mean()) if not losses.empty else 0

    # Realised RR (average win / average loss)
    realised_rr = avg_win / avg_loss if avg_loss > 0 else 0

    # Average max adverse excursion
    avg_max_adverse = abs(graded["max_adverse"].mean()) if not graded.empty else 0

    # Net PnL (simplified: assume 1% risk per trade)
    account_size = 100000
    risk_per_trade = account_size * 0.01
    net_pnl = 0

    for _, row in wins.iterrows():
        net_pnl += risk_per_trade * (row["return_pct"] / 100)

    for _, row in losses.iterrows():
        net_pnl -= risk_per_trade

    return {
        "total_suggested": total,
        "wins": win_count,
        "losses": loss_count,
        "drifted": len(drifted),
        "avg_win_pct": round(avg_win, 1),
        "avg_loss_pct": round(avg_loss, 1),
        "net_pnl": round(net_pnl, 0),
        "hit_rate": round(win_rate, 0),
        "realised_rr": round(realised_rr, 1),
        "avg_max_adverse": round(avg_max_adverse, 1),
        "avg_stop_distance": 0,  # TODO: Calculate from suggestions
        "stop_analysis": "",
        "account_size": account_size,
    }
