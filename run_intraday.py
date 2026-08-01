#!/usr/bin/env python3
"""2-3 Day Hold Scanner.

Runs daily at 10 AM IST. Two phases:
1. Exit Review — check recently suggested stocks, recommend exit or hold
2. Entry Scan — find new buy setups for 2-3 day hold

Sends combined Telegram message with all signals.
"""
import os
import sys
import time
from datetime import date, timedelta

from dotenv import load_dotenv
load_dotenv()

import pandas as pd

from src.data.angelone import AngelOneDataSource
from src.data.datasource import DataSourceError
from src.indicators.indicators import compute_indicators
from src.data.store import (
    load_watchlist, load_instruments, append_prices,
)
from src.strategy.intraday_screener import find_entry_setups, check_exit_signals
from src.analysis.intraday_analyst import analyze_entry, analyze_exit
from src.utils.notify import send_telegram_message
from src.utils.intraday_notify import format_intraday_digest
from src.utils.journal import log_entry, log_exit
from src.utils.obsidian_reports import generate_dashboard, generate_daily_report, format_telegram_dashboard


def load_intraday_config():
    import yaml
    with open("config/intraday_rules.yaml") as f:
        return yaml.safe_load(f)


def get_recent_suggestions(days=5):
    """Load suggestions from last N days."""
    try:
        df = pd.read_csv("data/suggestions.csv")
        df["date"] = pd.to_datetime(df["date"])
        cutoff = date.today() - timedelta(days=days)
        recent = df[(df["verdict"] == "TAKE") & (df["date"] >= str(cutoff))]
        return recent.to_dict("records")
    except Exception:
        return []


def main():
    config = load_intraday_config()
    watchlist = load_watchlist()
    instruments = load_instruments()

    api_key = os.environ.get("ANGEL_API_KEY")
    client_code = os.environ.get("ANGEL_CLIENT_CODE")
    mpin = os.environ.get("ANGEL_MPIN")
    totp_secret = os.environ.get("ANGEL_TOTP_SECRET")
    telegram_bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    telegram_chat_id = os.environ.get("TELEGRAM_CHAT_ID")

    if not all([api_key, client_code, mpin, totp_secret]):
        print("Error: Missing Angel One credentials")
        sys.exit(1)

    # Step 1: Authenticate
    print("Step 1: Authenticating with Angel One...")
    try:
        data_source = AngelOneDataSource(api_key, client_code, mpin, totp_secret)
        data_source.authenticate()
    except DataSourceError as e:
        print(f"Authentication failed: {e}")
        sys.exit(1)

    # Step 2: Fetch price data
    today = date.today()
    print(f"Step 2: Fetching price data for {today}...")
    price_data = {}

    for symbol in watchlist:
        try:
            instrument_row = instruments[instruments["symbol"] == symbol]
            if instrument_row.empty:
                continue
            symbol_token = instrument_row.iloc[0]["symboltoken"]

            start_date = today - timedelta(days=60)
            df = data_source.get_daily_bars(symbol, start_date, today, symbol_token)

            if df is not None and not df.empty:
                append_prices(symbol, df)
                price_data[symbol] = df
                print(f"  {symbol}: OK ({len(df)} bars)")
            time.sleep(0.3)
        except Exception as e:
            print(f"  {symbol}: ERROR {e}")

    # Fetch NIFTY for indicators
    nifty_df = None
    try:
        nifty_token_row = instruments[instruments["symbol"] == "NIFTY 50"]
        nifty_token = nifty_token_row.iloc[0]["symboltoken"] if not nifty_token_row.empty else "99926000"
        nifty_df = data_source.get_daily_bars("NIFTY 50", today - timedelta(days=400), today, nifty_token)
    except Exception:
        pass

    # Step 3: Compute indicators
    print("Step 3: Computing indicators...")
    candidates = []
    for symbol, df in price_data.items():
        if len(df) < 30:
            continue
        try:
            df = compute_indicators(df, nifty_df)
            last = df.iloc[-1]
            candidates.append({
                "symbol": symbol,
                "df": df,
                "close": last.get("close", 0),
                "rsi14": last.get("rsi14", 50),
                "adx14": last.get("adx", 0),
                "atr14": last.get("atr14", 0),
                "ema20": last.get("ema20", 0),
                "ema50": last.get("ema50", 0),
                "vol_ratio": last.get("vol_ratio", 1.0),
                "high_20d": last.get("high_20d", 0),
                "turnover": last.get("turnover", 0),
                "bb_percent": last.get("bb_percent", 0.5),
            })
        except Exception as e:
            print(f"  {symbol}: indicator error {e}")

    # Step 4: Exit Review
    print("Step 4: Running exit review...")
    recent_suggestions = get_recent_suggestions(days=5)
    current_data = {c["symbol"]: c for c in candidates}
    exit_signals = check_exit_signals(recent_suggestions, current_data, config)

    # LLM review for exit signals
    for signal in exit_signals:
        if signal.get("action") == "HOLD":
            continue
        position = {
            "entry_price": signal.get("entry_price", 0),
            "current_price": signal.get("current_price", 0),
            "pnl_pct": signal.get("pnl_pct", 0),
            "hold_days": 2,
            "rsi": signal.get("rsi", 50),
            "ema20": current_data.get(signal["symbol"], {}).get("ema20", 0),
            "vol_ratio": current_data.get(signal["symbol"], {}).get("vol_ratio", 1),
        }
        llm_result = analyze_exit(position)
        signal["action"] = llm_result.get("action", signal["action"])
        signal["reason"] = llm_result.get("reason", signal["reason"])

    exits = [s for s in exit_signals if s.get("action") == "EXIT"]
    holds = [s for s in exit_signals if s.get("action") == "HOLD"]

    # Log exits to journal
    print("  Logging exits to journal...")
    for exit_signal in exits:
        symbol = exit_signal.get("symbol", "")
        # Find the open position for this symbol
        from src.utils.journal import get_open_positions
        open_pos = get_open_positions()
        matching = open_pos[open_pos["symbol"] == symbol]
        if not matching.empty:
            trade_id = matching.iloc[0]["id"]
            log_exit(trade_id, exit_signal.get("current_price", 0))

    # Step 5: Entry Scan
    print("Step 5: Running entry scan...")
    setups = find_entry_setups(candidates, config)
    print(f"  Found {len(setups)} raw setups")

    # LLM review for entries
    approved_setups = []
    for setup in setups[:config.get("llm", {}).get("max_candidates", 3) + 2]:
        print(f"  Analyzing {setup['symbol']}...")
        result = analyze_entry(setup)
        if result.get("verdict") == "TAKE":
            setup["llm_thesis"] = result.get("thesis", "")
            approved_setups.append(setup)
        time.sleep(1)

    approved_setups = approved_setups[:config.get("llm", {}).get("max_candidates", 3)]
    print(f"  {len(approved_setups)} entries approved by LLM")

    # Log entries to journal
    print("  Logging entries to journal...")
    for setup in approved_setups:
        log_entry(
            symbol=setup["symbol"],
            source="intraday",
            entry_price=setup.get("close", 0),
            qty=setup.get("qty", 0),
            stop=setup.get("stop", 0),
            target=setup.get("target", 0),
            thesis=setup.get("llm_thesis", ""),
        )

    # Step 6: Send Telegram
    print("Step 6: Sending Telegram notification...")
    message = format_intraday_digest(exits, holds, approved_setups, len(watchlist))

    # Generate reports
    print("  Generating reports...")
    generate_dashboard()
    generate_daily_report()
    dashboard_msg = format_telegram_dashboard()

    if telegram_bot_token and telegram_chat_id:
        send_telegram_message(telegram_bot_token, telegram_chat_id, message)
        send_telegram_message(telegram_bot_token, telegram_chat_id, dashboard_msg)
    else:
        print("No Telegram credentials - printing message:")
        print(message)
        print(dashboard_msg)

    # Step 7: Log
    print("Step 7: Logging signals...")
    log_data = []
    for s in approved_setups:
        log_data.append({
            "date": today,
            "symbol": s["symbol"],
            "type": "ENTRY",
            "setup": s["setup_type"],
            "price": s["close"],
            "stop": s["stop"],
            "target": s["target"],
            "rr": s["rr"],
        })
    for s in exits:
        log_data.append({
            "date": today,
            "symbol": s["symbol"],
            "type": "EXIT",
            "price": s["current_price"],
            "pnl_pct": s["pnl_pct"],
            "reason": s["reason"],
        })

    if log_data:
        log_df = pd.DataFrame(log_data)
        log_path = "data/intraday_signals.csv"

        # Dedup: check for existing entries today
        if os.path.exists(log_path):
            existing = pd.read_csv(log_path)
            existing["date"] = pd.to_datetime(existing["date"]).dt.date
            today_date = today
            # Remove existing entries for today (will be re-added)
            existing = existing[existing["date"] != today_date]
            log_df = pd.concat([existing, log_df], ignore_index=True)
            log_df.to_csv(log_path, index=False)
        else:
            log_df.to_csv(log_path, index=False)

    # Step 8: Git commit
    print("Step 8: Committing changes...")
    try:
        os.system("git add data/*.csv Trading/")
        os.system(f'git commit -m "Intraday scan: {today}"')
        os.system("git push")
    except Exception as e:
        print(f"Git error: {e}")

    print("Intraday scan complete!")


if __name__ == "__main__":
    main()
