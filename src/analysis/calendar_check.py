from datetime import date, timedelta
from typing import Optional, List, Dict

from src.data.datasource import DataSource
from src.data.store import load_config


def check_earnings_proximity(
    symbol: str,
    data_source: DataSource,
    config: dict,
) -> Dict:
    """Check if earnings are coming up soon for a symbol.

    Args:
        symbol: Stock symbol
        data_source: Data provider
        config: Configuration dictionary

    Returns:
        Dict with:
        - has_earnings_near: bool
        - earnings_date: date or None
        - days_until: int or None
        - flag: str or None
    """
    earnings_date = data_source.get_earnings_date(symbol)

    if earnings_date is None:
        return {
            "has_earnings_near": False,
            "earnings_date": None,
            "days_until": None,
            "flag": None,
        }

    today = date.today()
    days_until = (earnings_date - today).days

    blackout_days = config["calendar"]["earnings_blackout_days"]
    has_earnings_near = 0 <= days_until <= blackout_days

    flag = None
    if has_earnings_near:
        flag = f"EARNINGS_IN_{days_until}D"

    return {
        "has_earnings_near": has_earnings_near,
        "earnings_date": earnings_date,
        "days_until": days_until,
        "flag": flag,
    }


def flag_earnings_candidates(
    candidates: List[Dict],
    data_source: DataSource,
    config: dict,
) -> List[Dict]:
    """Add earnings proximity flags to candidates.

    Args:
        candidates: List of candidate dicts with 'symbol' key
        data_source: Data provider
        config: Configuration dictionary

    Returns:
        List of candidates with added 'earnings_flag' and 'has_earnings_near' keys
    """
    flagged = []

    for candidate in candidates:
        symbol = candidate["symbol"]
        earnings_check = check_earnings_proximity(symbol, data_source, config)

        candidate_copy = candidate.copy()
        candidate_copy["earnings_flag"] = earnings_check["flag"]
        candidate_copy["has_earnings_near"] = earnings_check["has_earnings_near"]
        candidate_copy["earnings_date"] = earnings_check["earnings_date"]
        candidate_copy["days_until_earnings"] = earnings_check["days_until"]

        flagged.append(candidate_copy)

    return flagged
