"""Trade journal — tracks all trades in portfolio.csv with compounding capital."""
import os
import math
from datetime import date
from typing import Dict, List, Optional

import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")
PORTFOLIO_PATH = os.path.join(DATA_DIR, "portfolio.csv")

PORTFOLIO_COLUMNS = [
    "id", "symbol", "type", "source", "entry_date", "entry_price",
    "qty", "stop", "target", "capital_at_entry", "status",
    "exit_date", "exit_price", "pnl_amount", "pnl_pct", "thesis",
]


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def load_portfolio() -> pd.DataFrame:
    """Load portfolio.csv. Returns empty DataFrame if not exists."""
    if not os.path.exists(PORTFOLIO_PATH):
        return pd.DataFrame(columns=PORTFOLIO_COLUMNS)
    df = pd.read_csv(PORTFOLIO_PATH)
    for col in ["entry_date", "exit_date"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.date
    return df


def save_portfolio(df: pd.DataFrame) -> None:
    """Save portfolio DataFrame to CSV."""
    _ensure_data_dir()
    df.to_csv(PORTFOLIO_PATH, index=False)


def get_current_capital() -> float:
    """Get current capital (₹1,00,000 starting + P&L from closed trades)."""
    df = load_portfolio()
    if df.empty:
        return 100000.0

    closed = df[df["status"] == "CLOSED"]
    if closed.empty:
        return 100000.0

    total_pnl = closed["pnl_amount"].sum()
    return 100000.0 + total_pnl


def log_entry(
    symbol: str,
    source: str,
    entry_price: float,
    qty: int,
    stop: float,
    target: float,
    thesis: str = "",
    entry_date: Optional[date] = None,
) -> Dict:
    """Log a new trade entry. Returns the trade record. Skips if already exists."""
    if entry_date is None:
        entry_date = date.today()

    trade_id = f"{entry_date}-{symbol}-{source}"

    df = load_portfolio()

    # Dedup check
    if trade_id in df["id"].values:
        print(f"  Journal: {trade_id} already exists, skipping")
        return df[df["id"] == trade_id].iloc[0].to_dict()

    capital = get_current_capital()

    record = {
        "id": trade_id,
        "symbol": symbol,
        "type": "ENTRY",
        "source": source,
        "entry_date": entry_date,
        "entry_price": entry_price,
        "qty": qty,
        "stop": stop,
        "target": target,
        "capital_at_entry": capital,
        "status": "OPEN",
        "exit_date": None,
        "exit_price": None,
        "pnl_amount": None,
        "pnl_pct": None,
        "thesis": thesis,
    }

    df = pd.concat([df, pd.DataFrame([record])], ignore_index=True)
    save_portfolio(df)
    print(f"  Journal: Logged {trade_id} (qty={qty}, capital={capital:.0f})")
    return record


def log_exit(
    trade_id: str,
    exit_price: float,
    exit_date: Optional[date] = None,
) -> Optional[Dict]:
    """Update an existing trade with exit data. Returns updated record or None."""
    if exit_date is None:
        exit_date = date.today()

    df = load_portfolio()

    if trade_id not in df["id"].values:
        print(f"  Journal: {trade_id} not found, cannot log exit")
        return None

    row = df[df["id"] == trade_id].iloc[0]

    if row["status"] == "CLOSED":
        print(f"  Journal: {trade_id} already closed, skipping")
        return row.to_dict()

    entry_price = row["entry_price"]
    qty = row["qty"]
    pnl_amount = (exit_price - entry_price) * qty
    pnl_pct = ((exit_price - entry_price) / entry_price) * 100

    idx = df[df["id"] == trade_id].index[0]
    df.at[idx, "exit_date"] = exit_date
    df.at[idx, "exit_price"] = exit_price
    df.at[idx, "pnl_amount"] = round(pnl_amount, 2)
    df.at[idx, "pnl_pct"] = round(pnl_pct, 2)
    df.at[idx, "status"] = "CLOSED"
    df.at[idx, "type"] = "EXIT"

    save_portfolio(df)
    result = "WIN" if pnl_amount > 0 else "LOSS"
    print(f"  Journal: Closed {trade_id} at ₹{exit_price:.0f} → {result} ₹{pnl_amount:.0f} ({pnl_pct:.1f}%)")
    return df.loc[idx].to_dict()


def get_open_positions() -> pd.DataFrame:
    """Get all open positions."""
    df = load_portfolio()
    return df[df["status"] == "OPEN"].copy()


def get_closed_positions() -> pd.DataFrame:
    """Get all closed positions."""
    df = load_portfolio()
    return df[df["status"] == "CLOSED"].copy()


def get_stats() -> Dict:
    """Compute portfolio statistics."""
    df = load_portfolio()
    closed = df[df["status"] == "CLOSED"]
    open_pos = df[df["status"] == "OPEN"]

    current_capital = get_current_capital()
    total_trades = len(closed)
    wins = len(closed[closed["pnl_amount"] > 0])
    losses = len(closed[closed["pnl_amount"] <= 0])

    avg_win = closed[closed["pnl_amount"] > 0]["pnl_pct"].mean() if wins > 0 else 0
    avg_loss = closed[closed["pnl_amount"] <= 0]["pnl_pct"].mean() if losses > 0 else 0

    win_rate = (wins / total_trades * 100) if total_trades > 0 else 0
    net_pnl = closed["pnl_amount"].sum() if not closed.empty else 0

    # Best/worst trades
    if not closed.empty:
        best_idx = closed["pnl_pct"].idxmax()
        worst_idx = closed["pnl_pct"].idxmin()
        best_trade = f"{closed.loc[best_idx, 'symbol']} {closed.loc[best_idx, 'pnl_pct']:+.1f}%"
        worst_trade = f"{closed.loc[worst_idx, 'symbol']} {closed.loc[worst_idx, 'pnl_pct']:+.1f}%"
    else:
        best_trade = "N/A"
        worst_trade = "N/A"

    # Current exposure
    if not open_pos.empty:
        exposure = sum(open_pos["entry_price"] * open_pos["qty"])
    else:
        exposure = 0

    return {
        "current_capital": current_capital,
        "initial_capital": 100000.0,
        "total_pnl": net_pnl,
        "total_pnl_pct": ((current_capital - 100000) / 100000) * 100,
        "total_trades": total_trades,
        "wins": wins,
        "losses": losses,
        "win_rate": win_rate,
        "avg_win_pct": avg_win,
        "avg_loss_pct": avg_loss,
        "net_pnl": net_pnl,
        "best_trade": best_trade,
        "worst_trade": worst_trade,
        "open_count": len(open_pos),
        "exposure": exposure,
        "exposure_pct": (exposure / current_capital * 100) if current_capital > 0 else 0,
    }
