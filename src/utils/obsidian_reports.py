"""Obsidian report generation and beautiful Telegram formatting."""
import os
import math
from datetime import date, timedelta
from typing import Dict, List, Optional

import pandas as pd

from src.utils.journal import (
    load_portfolio, get_stats, get_open_positions, get_closed_positions,
    get_current_capital, PORTFOLIO_PATH,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
TRADING_DIR = os.path.join(REPO_ROOT, "Trading")
DAILY_DIR = os.path.join(TRADING_DIR, "Daily")
WEEKLY_DIR = os.path.join(TRADING_DIR, "Weekly")
MONTHLY_DIR = os.path.join(TRADING_DIR, "Monthly")


def _ensure_dirs():
    os.makedirs(TRADING_DIR, exist_ok=True)
    os.makedirs(DAILY_DIR, exist_ok=True)
    os.makedirs(WEEKLY_DIR, exist_ok=True)
    os.makedirs(MONTHLY_DIR, exist_ok=True)


def _pnl_emoji(pnl):
    if pnl is None:
        return ""
    return "+" if pnl > 0 else ""


def _status_emoji(pnl):
    if pnl is None:
        return ""
    return "✅" if pnl > 0 else "❌"


# ═══════════════════════════════════════════════════════════════
# OBSIDIAN MARKDOWN REPORTS
# ═══════════════════════════════════════════════════════════════


def generate_dashboard():
    """Generate Trading/Dashboard.md with current portfolio status."""
    _ensure_dirs()
    stats = get_stats()
    open_pos = get_open_positions()
    closed = get_closed_positions()

    now = date.today()
    cap = stats["current_capital"]
    pnl_pct = stats["total_pnl_pct"]
    pnl_emoji = "+" if pnl_pct >= 0 else ""

    lines = [
        "---",
        f"updated: {now}",
        f"capital: {cap:.0f}",
        f"pnl_pct: {pnl_pct:.2f}",
        f"open_positions: {stats['open_count']}",
        f"closed_trades: {stats['total_trades']}",
        f"win_rate: {stats['win_rate']:.1f}",
        "tags: [trading, dashboard]",
        "---",
        "",
        "# 📊 Trading Dashboard",
        "",
    ]

    # Capital summary
    if pnl_pct >= 0:
        lines.append(f"> [!success] Portfolio: ₹{cap:,.0f} (+{pnl_pct:.2f}%)")
    else:
        lines.append(f"> [!warning] Portfolio: ₹{cap:,.0f} ({pnl_pct:.2f}%)")
    lines.append(f"> Started with ₹1,00,000 on 01 Aug 2026")
    lines.append("")

    # Open positions
    if not open_pos.empty:
        lines.append("## Open Positions")
        lines.append("")
        lines.append("| Stock | Entry | Current | P&L | Days | Stop | Target |")
        lines.append("|:------|------:|--------:|----:|-----:|-----:|-------:|")
        for _, row in open_pos.iterrows():
            days = (now - row["entry_date"]).days if pd.notna(row["entry_date"]) else 0
            lines.append(
                f"| {row['symbol']} | ₹{row['entry_price']:.0f} | — | — "
                f"| {days} | ₹{row['stop']:.0f} | ₹{row['target']:.0f} |"
            )
        lines.append("")
        exposure = stats["exposure"]
        lines.append(f"> [!info] Exposure: ₹{exposure:,.0f} ({stats['exposure_pct']:.1f}% of capital)")
        lines.append("")
    else:
        lines.append("## Open Positions")
        lines.append("")
        lines.append("> [!tip] No open positions")
        lines.append("")

    # Recent closed trades (last 10)
    recent = closed.tail(10).iloc[::-1] if not closed.empty else pd.DataFrame()
    if not recent.empty:
        lines.append("## Recent Trades")
        lines.append("")
        lines.append("| Stock | Entry | Exit | P&L | Result |")
        lines.append("|:------|------:|-----:|----:|:-------|")
        for _, row in recent.iterrows():
            emoji = _status_emoji(row["pnl_amount"])
            result = "WIN" if row["pnl_amount"] > 0 else "LOSS"
            lines.append(
                f"| {row['symbol']} | ₹{row['entry_price']:.0f} | ₹{row['exit_price']:.0f} "
                f"| {emoji}₹{row['pnl_amount']:.0f} ({row['pnl_pct']:+.1f}%) | {result} |"
            )
        lines.append("")

    # Stats
    lines.append("## Stats")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|:-------|------:|")
    lines.append(f"| Total Trades | {stats['total_trades']} |")
    lines.append(f"| Win Rate | {stats['win_rate']:.1f}% |")
    lines.append(f"| Avg Win | +{stats['avg_win_pct']:.1f}% |")
    lines.append(f"| Avg Loss | {stats['avg_loss_pct']:.1f}% |")
    lines.append(f"| Best Trade | {stats['best_trade']} |")
    lines.append(f"| Worst Trade | {stats['worst_trade']} |")
    lines.append(f"| Net P&L | ₹{stats['net_pnl']:,.0f} |")
    lines.append("")

    # Mermaid chart
    if stats["total_trades"] > 0:
        lines.append("## Win/Loss")
        lines.append("")
        lines.append("```mermaid")
        lines.append("pie title Trade Results")
        lines.append(f'    "Wins" : {stats["wins"]}')
        lines.append(f'    "Losses" : {stats["losses"]}')
        lines.append("```")
        lines.append("")

    path = os.path.join(TRADING_DIR, "Dashboard.md")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    print(f"  Dashboard updated: {path}")


def generate_daily_report(today: Optional[date] = None):
    """Generate Trading/Daily/{date}.md snapshot."""
    _ensure_dirs()
    if today is None:
        today = date.today()

    stats = get_stats()
    open_pos = get_open_positions()

    lines = [
        f"# Daily Scan — {today}",
        "",
        f"**Capital**: ₹{stats['current_capital']:,.0f} ({stats['total_pnl_pct']:+.2f}%)",
        f"**Open Positions**: {stats['open_count']}",
        "",
    ]

    if not open_pos.empty:
        lines.append("## Open Positions")
        lines.append("")
        lines.append("| Stock | Entry | Stop | Target |")
        lines.append("|:------|------:|-----:|-------:|")
        for _, row in open_pos.iterrows():
            lines.append(f"| {row['symbol']} | ₹{row['entry_price']:.0f} | ₹{row['stop']:.0f} | ₹{row['target']:.0f} |")
        lines.append("")

    path = os.path.join(DAILY_DIR, f"{today}.md")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    print(f"  Daily report: {path}")


# ═══════════════════════════════════════════════════════════════
# WEEKLY & MONTHLY REPORTS
# ═══════════════════════════════════════════════════════════════


def generate_weekly_report(week_date: Optional[date] = None):
    """Generate Trading/Weekly/W{NN}-{YYYY}.md"""
    _ensure_dirs()
    if week_date is None:
        week_date = date.today()

    # Get week boundaries (Monday to Sunday)
    start = week_date - timedelta(days=week_date.weekday())
    end = start + timedelta(days=6)
    week_num = week_date.isocalendar()[1]

    df = load_portfolio()
    week_trades = df[
        (df["entry_date"] >= start) & (df["entry_date"] <= end)
    ].copy()

    closed = week_trades[week_trades["status"] == "CLOSED"]
    open_pos = week_trades[week_trades["status"] == "OPEN"]
    wins = len(closed[closed["pnl_amount"] > 0])
    losses = len(closed[closed["pnl_amount"] <= 0])
    net_pnl = closed["pnl_amount"].sum() if not closed.empty else 0

    lines = [
        "---",
        f"week: {week_num}",
        f"year: {week_date.year}",
        f"start_date: {start}",
        f"end_date: {end}",
        f"capital_start: 100000",
        f"net_pnl: {net_pnl:.0f}",
        "tags: [trading, weekly]",
        "---",
        "",
        f"# 📈 Week {week_num} Summary ({start.strftime('%d %b')} - {end.strftime('%d %b')})",
        "",
    ]

    if net_pnl >= 0:
        lines.append(f"> [!success] +₹{net_pnl:,.0f} this week")
    else:
        lines.append(f"> [!warning] ₹{net_pnl:,.0f} this week")
    lines.append("")

    # Trades this week
    if not week_trades.empty:
        lines.append("## Suggested This Week")
        lines.append("")
        lines.append("| Stock | Date | Entry | Stop | Target | Status | P&L |")
        lines.append("|:------|:-----|------:|-----:|-------:|:-------|----:|")
        for _, row in week_trades.iterrows():
            if row["status"] == "CLOSED":
                emoji = _status_emoji(row["pnl_amount"])
                status = f"{emoji} CLOSED"
                pnl = f"{row['pnl_pct']:+.1f}%"
            else:
                status = "🟢 OPEN"
                pnl = "—"
            entry_date = row["entry_date"] if pd.notna(row["entry_date"]) else ""
            lines.append(
                f"| {row['symbol']} | {entry_date} | ₹{row['entry_price']:.0f} "
                f"| ₹{row['stop']:.0f} | ₹{row['target']:.0f} | {status} | {pnl} |"
            )
        lines.append("")

    # Results pie
    if (wins + losses) > 0:
        lines.append("## Results")
        lines.append("")
        lines.append("```mermaid")
        lines.append(f"pie title Week {week_num} Results")
        lines.append(f'    "Wins" : {wins}')
        lines.append(f'    "Losses" : {losses}')
        if not open_pos.empty:
            lines.append(f'    "Open" : {len(open_pos)}')
        lines.append("```")
        lines.append("")

    # Stats
    total_trades = len(closed)
    avg_win = closed[closed["pnl_amount"] > 0]["pnl_pct"].mean() if wins > 0 else 0
    avg_loss = closed[closed["pnl_amount"] <= 0]["pnl_pct"].mean() if losses > 0 else 0

    lines.append("## Stats")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|:-------|------:|")
    lines.append(f"| Suggestions | {len(week_trades)} |")
    lines.append(f"| Win Rate | {(wins / total_trades * 100) if total_trades > 0 else 0:.1f}% |")
    lines.append(f"| Avg Win | +{avg_win:.1f}% |")
    lines.append(f"| Avg Loss | {avg_loss:.1f}% |")
    lines.append(f"| Net P&L | ₹{net_pnl:,.0f} |")
    lines.append("")

    path = os.path.join(WEEKLY_DIR, f"W{week_num}-{week_date.year}.md")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    print(f"  Weekly report: {path}")
    return path


def generate_monthly_report(month_date: Optional[date] = None):
    """Generate Trading/Monthly/{YYYY-MM}.md"""
    _ensure_dirs()
    if month_date is None:
        month_date = date.today()

    year = month_date.year
    month = month_date.month
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        end = date(year, month + 1, 1) - timedelta(days=1)

    df = load_portfolio()
    month_trades = df[
        (df["entry_date"] >= start) & (df["entry_date"] <= end)
    ].copy()

    closed = month_trades[month_trades["status"] == "CLOSED"]
    wins = len(closed[closed["pnl_amount"] > 0])
    losses = len(closed[closed["pnl_amount"] <= 0])
    net_pnl = closed["pnl_amount"].sum() if not closed.empty else 0

    lines = [
        "---",
        f"month: {month_date.strftime('%B %Y')}",
        f"start_date: {start}",
        f"end_date: {end}",
        f"net_pnl: {net_pnl:.0f}",
        "tags: [trading, monthly]",
        "---",
        "",
        f"# 📊 Monthly Report — {month_date.strftime('%B %Y')}",
        "",
    ]

    if net_pnl >= 0:
        lines.append(f"> [!success] +₹{net_pnl:,.0f} this month")
    else:
        lines.append(f"> [!warning] ₹{net_pnl:,.0f} this month")
    lines.append("")

    if not month_trades.empty:
        lines.append("## All Trades This Month")
        lines.append("")
        lines.append("| Stock | Date | Entry | Exit | P&L | Result |")
        lines.append("|:------|:-----|------:|-----:|----:|:-------|")
        for _, row in month_trades.iterrows():
            if row["status"] == "CLOSED":
                emoji = _status_emoji(row["pnl_amount"])
                result = "WIN" if row["pnl_amount"] > 0 else "LOSS"
                exit_price = f"₹{row['exit_price']:.0f}"
            else:
                emoji = "🟢"
                result = "OPEN"
                exit_price = "—"
            entry_date = row["entry_date"] if pd.notna(row["entry_date"]) else ""
            lines.append(
                f"| {row['symbol']} | {entry_date} | ₹{row['entry_price']:.0f} "
                f"| {exit_price} | {emoji} {row['pnl_pct']:+.1f}% | {result} |"
            )
        lines.append("")

    total_trades = len(closed)
    avg_win = closed[closed["pnl_amount"] > 0]["pnl_pct"].mean() if wins > 0 else 0
    avg_loss = closed[closed["pnl_amount"] <= 0]["pnl_pct"].mean() if losses > 0 else 0

    lines.append("## Stats")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|:-------|------:|")
    lines.append(f"| Total Trades | {len(month_trades)} |")
    lines.append(f"| Closed | {total_trades} |")
    lines.append(f"| Win Rate | {(wins / total_trades * 100) if total_trades > 0 else 0:.1f}% |")
    lines.append(f"| Avg Win | +{avg_win:.1f}% |")
    lines.append(f"| Avg Loss | {avg_loss:.1f}% |")
    lines.append(f"| Net P&L | ₹{net_pnl:,.0f} |")
    lines.append("")

    path = os.path.join(MONTHLY_DIR, f"{year}-{month:02d}.md")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    print(f"  Monthly report: {path}")
    return path


# ═══════════════════════════════════════════════════════════════
# TELEGRAM FORMATTING (Simple & Clean)
# ═══════════════════════════════════════════════════════════════


def format_telegram_dashboard() -> str:
    """Generate simple Telegram dashboard."""
    stats = get_stats()
    open_pos = get_open_positions()

    cap = stats["current_capital"]
    pnl_pct = stats["total_pnl_pct"]
    pnl_sign = "+" if pnl_pct >= 0 else ""

    lines = ["📊 Dashboard", "", f"Capital: ₹{cap:,.0f} ({pnl_sign}{pnl_pct:.1f}%)"]

    if not open_pos.empty:
        lines.append("")
        lines.append("Open:")
        for _, row in open_pos.iterrows():
            lines.append(f"{row['symbol']} at ₹{row['entry_price']:.0f}, stop ₹{row['stop']:.0f}, target ₹{row['target']:.0f}")

    closed_stats = get_closed_positions()
    if not closed_stats.empty:
        lines.append("")
        lines.append("Closed:")
        for _, row in closed_stats.iterrows():
            emoji = "+" if row["pnl_amount"] > 0 else ""
            lines.append(f"{row['symbol']} {emoji}{row['pnl_pct']:.1f}%")

    lines.append("")
    lines.append(f"Win rate: {stats['win_rate']:.0f}%")

    return "\n".join(lines)


def format_telegram_weekly(week_num: int, year: int, week_trades: pd.DataFrame) -> str:
    """Generate simple Telegram weekly report."""
    closed = week_trades[week_trades["status"] == "CLOSED"]
    wins = len(closed[closed["pnl_amount"] > 0])
    losses = len(closed[closed["pnl_amount"] <= 0])
    net_pnl = closed["pnl_amount"].sum() if not closed.empty else 0

    # Get date range from trades
    if not week_trades.empty:
        start = week_trades["entry_date"].min()
        end = week_trades["entry_date"].max()
        date_range = f"{start.strftime('%d %b')} - {end.strftime('%d %b')}"
    else:
        from datetime import timedelta
        today = date.today()
        start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=6)
        date_range = f"{start.strftime('%d %b')} - {end.strftime('%d %b')}"

    lines = [
        f"📈 {date_range}",
        "",
        f"Started: ₹1,00,000",
        f"Now: ₹{get_current_capital():,.0f}",
        f"Profit: ₹{net_pnl:+,.0f}",
    ]

    if not week_trades.empty:
        lines.append("")
        lines.append("Trades:")
        for _, row in week_trades.iterrows():
            if row["status"] == "CLOSED":
                pnl = row.get("pnl_pct", 0) or 0
                result = "WIN" if row["pnl_amount"] > 0 else "LOSS"
                lines.append(f"{row['symbol']} {pnl:+.1f}% ({result})")
            else:
                lines.append(f"{row['symbol']} OPEN")

    win_rate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0
    lines.append("")
    lines.append(f"Win rate: {win_rate:.0f}%")

    return "\n".join(lines)


def format_telegram_monthly(month_name: str, month_trades: pd.DataFrame) -> str:
    """Generate simple Telegram monthly report."""
    closed = month_trades[month_trades["status"] == "CLOSED"]
    wins = len(closed[closed["pnl_amount"] > 0])
    losses = len(closed[closed["pnl_amount"] <= 0])
    net_pnl = closed["pnl_amount"].sum() if not closed.empty else 0

    lines = [
        f"📊 {month_name}",
        "",
        f"Net P&L: ₹{net_pnl:+,.0f}",
        f"Trades: {wins + losses}",
    ]

    if not month_trades.empty:
        lines.append("")
        for _, row in month_trades.iterrows():
            if row["status"] == "CLOSED":
                pnl = row.get("pnl_pct", 0) or 0
                result = "WIN" if row["pnl_amount"] > 0 else "LOSS"
                lines.append(f"{row['symbol']} {pnl:+.1f}% ({result})")
            else:
                lines.append(f"{row['symbol']} OPEN")

    win_rate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0
    lines.append("")
    lines.append(f"Win rate: {win_rate:.0f}%")

    return "\n".join(lines)
