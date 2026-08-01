#!/usr/bin/env python3
"""Daily swing trading scanner.

This script runs the daily scanning pipeline:
1. Authenticate with Angel One
2. Check for market holiday
3. Fetch price data for all watchlist symbols
4. Sanity check for corporate actions
5. Compute indicators
6. Run gates 1-4
7. Check earnings proximity
8. Run LLM analysis (gate 5)
9. Log all candidates
10. Grade past suggestions
11. Send Telegram notification
12. Git commit changes
"""

import os
import sys
import json
import time
from datetime import date, timedelta

from dotenv import load_dotenv
load_dotenv()

import pandas as pd

from src.data.angelone import AngelOneDataSource
from src.data.datasource import DataSourceError
from src.indicators.indicators import compute_indicators
from src.strategy.screener import gate1_market_regime, screen_all
from src.data.store import (
    load_config, load_watchlist, load_prices, append_prices,
    load_instruments, add_to_quarantine, is_quarantined
)
from src.analysis.calendar_check import flag_earnings_candidates
from src.analysis.analyst import analyze_with_retry
from src.analysis.news_analyst import check_news_for_candidate
from src.analysis.sector import get_stock_sector, SECTOR_INDICES
from src.strategy.journal import create_suggestion, create_skip_suggestion, save_suggestions
from src.analysis.score import grade_suggestions
from src.utils.notify import send_telegram_message, format_daily_digest
from src.utils.journal import log_entry
from src.utils.obsidian_reports import generate_dashboard, generate_daily_report, format_telegram_dashboard


def main():
    """Run the daily scanning pipeline."""
    # Load configuration
    config = load_config()
    watchlist = load_watchlist()
    instruments = load_instruments()

    # Get secrets from environment
    api_key = os.environ.get("ANGEL_API_KEY")
    client_code = os.environ.get("ANGEL_CLIENT_CODE")
    mpin = os.environ.get("ANGEL_MPIN")
    totp_secret = os.environ.get("ANGEL_TOTP_SECRET")
    gemini_api_key = os.environ.get("GEMINI_API_KEY")
    groq_api_key = os.environ.get("GROQ_API_KEY")
    cerebras_api_key = os.environ.get("CEREBRAS_API_KEY")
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

    # Step 2: Check for market holiday (no new bar available)
    today = date.today()
    print(f"Step 2: Checking market status for {today}...")

    # Try to fetch NIFTY data to check if market is open
    try:
        nifty_token_row = instruments[instruments["symbol"] == "NIFTY 50"]
        nifty_token = nifty_token_row.iloc[0]["symboltoken"] if not nifty_token_row.empty else "99926000"
        nifty_data = data_source.get_daily_bars("NIFTY 50", today - timedelta(days=5), today, nifty_token)
        if nifty_data.empty:
            print("No new bar for today - market holiday. Exiting silently.")
            sys.exit(0)
    except DataSourceError:
        print("Could not fetch market data - assuming holiday. Exiting silently.")
        sys.exit(0)

    # Step 3: Fetch price data for all symbols
    print(f"Step 3: Fetching price data for {len(watchlist)} symbols...")
    price_data = {}
    failed_symbols = []

    for symbol in watchlist:
        try:
            # Get instrument token
            instrument_row = instruments[instruments["symbol"] == symbol]
            if instrument_row.empty:
                print(f"  {symbol}: No instrument token found, skipping")
                failed_symbols.append(symbol)
                continue

            symbol_token = instrument_row.iloc[0]["symboltoken"]

            # Fetch 250 days of history for indicators
            start_date = today - timedelta(days=400)
            df = data_source.get_daily_bars(symbol, start_date, today, symbol_token)

            if df.empty:
                print(f"  {symbol}: No data returned")
                failed_symbols.append(symbol)
                continue

            # Sanity check: any close moved >20% vs previous close
            if len(df) > 1:
                df["pct_change"] = df["close"].pct_change() * 100
                max_move = df["pct_change"].abs().max()
                if max_move > config["sanity"]["max_daily_move_pct"]:
                    add_to_quarantine(symbol, "CORPORATE_ACTION", max_move)
                    print(f"  {symbol}: Quarantined - moved {max_move:.1f}%")
                    continue

            # Append to prices.csv
            append_prices(symbol, df)
            price_data[symbol] = df
            print(f"  {symbol}: OK ({len(df)} bars)")
            time.sleep(0.5)

        except Exception as e:
            print(f"  {symbol}: Error - {e}")
            failed_symbols.append(symbol)
            continue

    # Step 4: Fetch NIFTY data for gate 1
    print("Step 4: Fetching NIFTY data for market regime check...")
    try:
        nifty_start = today - timedelta(days=400)
        nifty_token = instruments[instruments["symbol"] == "NIFTY 50"]["symboltoken"].values[0] if not instruments[instruments["symbol"] == "NIFTY 50"].empty else "99926000"
        nifty_df = data_source.get_daily_bars("NIFTY 50", nifty_start, today, nifty_token)
    except DataSourceError as e:
        print(f"Error fetching NIFTY data: {e}")
        nifty_df = pd.DataFrame()
    except Exception as e:
        print(f"Error fetching NIFTY data: {e}")
        nifty_df = pd.DataFrame()

    # Step 4b: Fetch sector index data
    print("Step 4b: Fetching sector index data...")
    sector_data = {}
    unique_sectors = set()
    for symbol in watchlist:
        sector = get_stock_sector(symbol)
        if sector:
            unique_sectors.add(sector)

    for sector in unique_sectors:
        try:
            api_symbol = SECTOR_INDICES.get(sector, sector)
            sector_token_row = instruments[instruments["symbol"] == api_symbol]
            if sector_token_row.empty:
                print(f"  {sector}: No instrument token found")
                continue
            sector_token = str(sector_token_row.iloc[0]["symboltoken"])
            sector_df = data_source.get_daily_bars(api_symbol, nifty_start, today, sector_token)
            if not sector_df.empty:
                sector_data[sector] = sector_df
                print(f"  {sector}: OK")
            time.sleep(0.5)
            time.sleep(0.5)
        except Exception as e:
            print(f"  {sector}: Error - {e}")

    # Step 5: Run gates 1-4
    print("Step 5: Running screening gates...")
    results = screen_all(watchlist, price_data, nifty_df, config, sector_data)

    # Step 6: Gate 1 check (temporarily bypassed)
    if not results["gate1_pass"]:
        print("Gate 1: NIFTY below 200 EMA - continuing anyway (temporarily bypassed)")
    else:
        print(f"Gate 1: PASSED - {len(results['survivors'])} candidates survived")

    # Step 7: Check earnings proximity for survivors
    print("Step 7: Checking earnings proximity...")
    candidates_with_earnings = []
    for symbol, trade_plan, flags, score in results["survivors"]:
        candidate = {**trade_plan, "symbol": symbol, "gate_flags": flags, "score": score}
        candidates_with_earnings.append(candidate)

    candidates_with_earnings = flag_earnings_candidates(
        candidates_with_earnings, data_source, config
    )

    # Step 8: Check news for survivors
    print("Step 8: Checking news sentiment...")
    candidates_with_news = []
    news_vetoed = 0

    if gemini_api_key:
        for candidate in candidates_with_earnings:
            # Skip if earnings nearby
            if candidate.get("has_earnings_near"):
                candidates_with_news.append(candidate)
                continue

            # Check news
            print(f"  Checking news for {candidate['symbol']}...")
            news_result = check_news_for_candidate(
                candidate["symbol"],
                api_key=None,  # Will use NSE + web search
                gemini_api_key=gemini_api_key,
            )

            candidate["news_sentiment"] = news_result.get("sentiment", "neutral")
            candidate["news_verdict"] = news_result.get("verdict", "WATCH")
            candidate["news_summary"] = news_result.get("summary", "")
            candidate["news_flags"] = news_result.get("flags", [])

            if news_result.get("verdict") == "SKIP":
                news_vetoed += 1

            candidates_with_news.append(candidate)
    else:
        print("  No Gemini API key - skipping news analysis")
        candidates_with_news = candidates_with_earnings

    # Step 9: Run LLM analysis (gate 5)
    print("Step 9: Running LLM analysis...")
    suggestions = []
    llm_vetoed = 0

    has_llm = any([gemini_api_key, groq_api_key, cerebras_api_key])

    if has_llm:
        for candidate in candidates_with_news:
            # Skip if earnings nearby
            if candidate.get("has_earnings_near"):
                suggestion = create_skip_suggestion(
                    candidate["symbol"],
                    today,
                    candidate.get("earnings_flag", "EARNINGS_NEAR"),
                    candidate
                )
                suggestions.append(suggestion)
                llm_vetoed += 1
                continue

            # Skip if news vetoed
            if candidate.get("news_verdict") == "SKIP":
                suggestion = create_skip_suggestion(
                    candidate["symbol"],
                    today,
                    "NEWS_VETO",
                    candidate
                )
                suggestions.append(suggestion)
                news_vetoed += 1
                continue

            # Run LLM analysis
            print(f"  Analyzing {candidate['symbol']}...")
            analysis = analyze_with_retry(candidate, gemini_api_key)
            time.sleep(1)  # Rate limit: avoid hitting Groq TPM cap

            # Combine flags
            all_flags = candidate.get("gate_flags", []) + analysis.get("flags", []) + candidate.get("news_flags", [])

            if analysis["verdict"] == "TAKE":
                suggestion = create_suggestion(
                    candidate["symbol"],
                    today,
                    "TAKE",
                    candidate,
                    thesis=analysis["thesis"],
                    invalidation=analysis["invalidation"],
                    flags=all_flags,
                    model=config["llm"]["model"],
                )
                suggestions.append(suggestion)
            else:
                suggestion = create_skip_suggestion(
                    candidate["symbol"],
                    today,
                    "LLM_VETO",
                    candidate
                )
                suggestions.append(suggestion)
                llm_vetoed += 1
    else:
        print("  No LLM API keys found - skipping LLM analysis")

    # Step 10: Log all candidates (including rejects)
    print("Step 10: Logging all candidates...")
    # Add skip suggestions for symbols that didn't pass gates
    for symbol, reason in results["rejected"].items():
        suggestion = create_skip_suggestion(symbol, today, reason)
        suggestions.append(suggestion)

    save_suggestions(suggestions)

    # Step 10b: Log TAKE suggestions to journal
    print("Step 10b: Logging TAKE suggestions to journal...")
    for suggestion in suggestions:
        if suggestion.get("verdict") == "TAKE":
            log_entry(
                symbol=suggestion["symbol"],
                source="swing",
                entry_price=suggestion.get("close", 0),
                qty=suggestion.get("qty", 0),
                stop=suggestion.get("stop", 0),
                target=suggestion.get("target", 0),
                thesis=suggestion.get("thesis", ""),
            )

    # Step 10c: Generate reports
    print("Step 10c: Generating reports...")
    generate_dashboard()
    generate_daily_report(today)

    # Step 11: Grade past suggestions
    print("Step 11: Grading past suggestions...")
    new_outcomes = grade_suggestions(data_source)

    # Step 12: Send Telegram notification
    print("Step 12: Sending Telegram notification...")
    take_suggestions = [s for s in suggestions if s["verdict"] == "TAKE"]

    # Sort by score (highest first) and limit to top 5
    take_suggestions.sort(key=lambda x: x.get("score", 0), reverse=True)
    max_suggestions = config.get("llm", {}).get("max_candidates_per_run", 5)
    top_suggestions = take_suggestions[:max_suggestions]

    print(f"  {len(take_suggestions)} TAKE candidates, sending top {len(top_suggestions)}")

    # Send daily digest with suggestions
    message = format_daily_digest(
        top_suggestions,
        results["rejected"],
        results["quarantined"],
        True,
        len(watchlist),
    )

    # Send beautiful dashboard
    dashboard_msg = format_telegram_dashboard()

    if telegram_bot_token and telegram_chat_id:
        send_telegram_message(telegram_bot_token, telegram_chat_id, message)
        send_telegram_message(telegram_bot_token, telegram_chat_id, dashboard_msg)
    else:
        print("No Telegram credentials - printing message instead:")
        print(message)
        print(dashboard_msg)

    # Step 13: Git commit changes
    print("Step 13: Committing changes...")
    try:
        os.system("git add data/*.csv Trading/")
        os.system(f'git commit -m "Daily scan: {today}"')
        os.system("git push")
    except Exception as e:
        print(f"Git commit failed: {e}")

    print("Daily scan complete!")


if __name__ == "__main__":
    main()
