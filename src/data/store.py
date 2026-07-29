import os
from datetime import date
from typing import Optional, List, Dict

import pandas as pd
import yaml


DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")
CONFIG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "config")


def ensure_data_dir() -> None:
    """Create data directory if it doesn't exist."""
    os.makedirs(DATA_DIR, exist_ok=True)


def load_config() -> dict:
    """Load rules.yaml configuration."""
    config_path = os.path.join(CONFIG_DIR, "rules.yaml")
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def load_watchlist() -> List[str]:
    """Load watchlist from watchlist.txt."""
    watchlist_path = os.path.join(CONFIG_DIR, "watchlist.txt")
    with open(watchlist_path, "r") as f:
        return [line.strip() for line in f if line.strip()]


def load_prices(symbol: str) -> pd.DataFrame:
    """Load price history for a symbol from prices.csv."""
    prices_path = os.path.join(DATA_DIR, "prices.csv")
    if not os.path.exists(prices_path):
        return pd.DataFrame(columns=["symbol", "date", "open", "high", "low", "close", "volume"])

    df = pd.read_csv(prices_path)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df[df["symbol"] == symbol].sort_values("date").reset_index(drop=True)


def append_prices(symbol: str, df: pd.DataFrame) -> None:
    """Append price data to prices.csv, avoiding duplicates."""
    ensure_data_dir()
    prices_path = os.path.join(DATA_DIR, "prices.csv")

    if os.path.exists(prices_path):
        existing = pd.read_csv(prices_path)
        existing["date"] = pd.to_datetime(existing["date"]).dt.date

        # Filter out existing data for this symbol and date range
        new_dates = df["date"].tolist()
        existing = existing[~((existing["symbol"] == symbol) & (existing["date"].isin(new_dates)))]
    else:
        existing = pd.DataFrame(columns=["symbol", "date", "open", "high", "low", "close", "volume"])

    new_data = df.copy()
    new_data.insert(0, "symbol", symbol)

    combined = pd.concat([existing, new_data], ignore_index=True)
    combined.to_csv(prices_path, index=False)


def load_instruments() -> pd.DataFrame:
    """Load instrument mapping from instruments.csv."""
    instruments_path = os.path.join(DATA_DIR, "instruments.csv")
    if not os.path.exists(instruments_path):
        return pd.DataFrame(columns=["symbol", "symboltoken", "exchange"])

    return pd.read_csv(instruments_path)


def save_instruments(df: pd.DataFrame) -> None:
    """Save instrument mapping to instruments.csv."""
    ensure_data_dir()
    instruments_path = os.path.join(DATA_DIR, "instruments.csv")
    df.to_csv(instruments_path, index=False)


def load_suggestions() -> pd.DataFrame:
    """Load all suggestions from suggestions.csv."""
    suggestions_path = os.path.join(DATA_DIR, "suggestions.csv")
    if not os.path.exists(suggestions_path):
        return pd.DataFrame(columns=[
            "id", "run_date", "symbol", "verdict", "entry_low", "entry_high",
            "stop", "target", "rr", "qty", "risk_amount", "snapshot_json",
            "thesis", "invalidation", "flags", "rules_version", "model"
        ])

    df = pd.read_csv(suggestions_path)
    df["run_date"] = pd.to_datetime(df["run_date"]).dt.date
    return df


def append_suggestion(suggestion: Dict) -> None:
    """Append a single suggestion to suggestions.csv."""
    ensure_data_dir()
    suggestions_path = os.path.join(DATA_DIR, "suggestions.csv")

    new_row = pd.DataFrame([suggestion])

    if os.path.exists(suggestions_path):
        existing = pd.read_csv(suggestions_path)
        # Check for duplicate ID
        if suggestion["id"] in existing["id"].values:
            return
        combined = pd.concat([existing, new_row], ignore_index=True)
    else:
        combined = new_row

    combined.to_csv(suggestions_path, index=False)


def load_outcomes() -> pd.DataFrame:
    """Load all outcomes from outcomes.csv."""
    outcomes_path = os.path.join(DATA_DIR, "outcomes.csv")
    if not os.path.exists(outcomes_path):
        return pd.DataFrame(columns=[
            "suggestion_id", "days_elapsed", "result", "return_pct",
            "max_favourable", "max_adverse", "graded_on"
        ])

    return pd.read_csv(outcomes_path)


def append_outcome(outcome: Dict) -> None:
    """Append a single outcome to outcomes.csv."""
    ensure_data_dir()
    outcomes_path = os.path.join(DATA_DIR, "outcomes.csv")

    new_row = pd.DataFrame([outcome])

    if os.path.exists(outcomes_path):
        existing = pd.read_csv(outcomes_path)
        combined = pd.concat([existing, new_row], ignore_index=True)
    else:
        combined = new_row

    combined.to_csv(outcomes_path, index=False)


def load_quarantine() -> pd.DataFrame:
    """Load quarantine list from quarantine.csv."""
    quarantine_path = os.path.join(DATA_DIR, "quarantine.csv")
    if not os.path.exists(quarantine_path):
        return pd.DataFrame(columns=["symbol", "date", "reason", "pct_move", "resolved"])

    df = pd.read_csv(quarantine_path)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def add_to_quarantine(symbol: str, reason: str, pct_move: float) -> None:
    """Add a symbol to quarantine."""
    ensure_data_dir()
    quarantine_path = os.path.join(DATA_DIR, "quarantine.csv")

    new_row = pd.DataFrame([{
        "symbol": symbol,
        "date": date.today(),
        "reason": reason,
        "pct_move": pct_move,
        "resolved": False
    }])

    if os.path.exists(quarantine_path):
        existing = pd.read_csv(quarantine_path)
        combined = pd.concat([existing, new_row], ignore_index=True)
    else:
        combined = new_row

    combined.to_csv(quarantine_path, index=False)


def is_quarantined(symbol: str) -> bool:
    """Check if a symbol is currently quarantined."""
    quarantine = load_quarantine()
    if quarantine.empty:
        return False
    return symbol in quarantine[~quarantine["resolved"]]["symbol"].values
