#!/usr/bin/env python3
"""Weekly performance digest.

This script runs the weekly digest pipeline:
1. Grade all pending suggestions
2. Compute performance statistics
3. Send weekly digest via Telegram
"""

import os
import sys
from datetime import date

from src.data.angelone import AngelOneDataSource
from src.data.datasource import DataSourceError
from src.data.store import load_config, load_outcomes
from src.analysis.score import grade_suggestions, compute_weekly_stats
from src.utils.notify import send_telegram_message, format_weekly_digest


def main():
    """Run the weekly digest pipeline."""
    # Load configuration
    config = load_config()

    # Get secrets from environment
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

    # Step 2: Grade all pending suggestions
    print("Step 2: Grading past suggestions...")
    new_outcomes = grade_suggestions(data_source)
    print(f"  Graded {len(new_outcomes)} new outcomes")

    # Step 3: Compute statistics
    print("Step 3: Computing statistics...")
    outcomes = load_outcomes()
    stats = compute_weekly_stats(outcomes)

    # Step 4: Send weekly digest
    print("Step 4: Sending weekly digest...")
    message = format_weekly_digest(stats)

    if telegram_bot_token and telegram_chat_id:
        send_telegram_message(telegram_bot_token, telegram_chat_id, message)
    else:
        print("No Telegram credentials - printing message instead:")
        print(message)

    # Step 5: Git commit changes
    print("Step 5: Committing changes...")
    try:
        os.system("git add data/*.csv")
        os.system(f'git commit -m "Weekly digest: {date.today()}"')
        os.system("git push")
    except Exception as e:
        print(f"Git commit failed: {e}")

    print("Weekly digest complete!")


if __name__ == "__main__":
    main()
