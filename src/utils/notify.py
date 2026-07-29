import os
import requests
from typing import List, Dict


def send_telegram_message(
    bot_token: str,
    chat_id: str,
    message: str,
) -> bool:
    """Send a message via Telegram Bot API. Splits if over 4096 chars.

    Args:
        bot_token: Telegram bot token
        chat_id: Telegram chat ID
        message: Message text

    Returns:
        True if sent successfully, False otherwise
    """
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    max_len = 4096
    sent_any = False

    chunks = []
    while len(message) > max_len:
        split_pos = message.rfind("\n\n---\n\n", 0, max_len)
        if split_pos <= 0:
            split_pos = message.rfind("\n", 0, max_len)
        if split_pos <= 0:
            split_pos = max_len
        chunks.append(message[:split_pos])
        message = message[split_pos:].lstrip("\n")
    chunks.append(message)

    for chunk in chunks:
        payload = {
            "chat_id": chat_id,
            "text": chunk,
            "parse_mode": "HTML",
        }
        try:
            response = requests.post(url, json=payload, timeout=30)
            if response.status_code == 200:
                sent_any = True
            else:
                print(f"Telegram error {response.status_code}: {response.text[:200]}")
        except Exception as e:
            print(f"Telegram send failed: {e}")

    return sent_any


def format_suggestion_message(suggestion: Dict) -> str:
    """Format a single trade suggestion for Telegram.

    Args:
        suggestion: Trade suggestion dict

    Returns:
        Formatted message string
    """
    symbol = suggestion.get("symbol", "")
    close = suggestion.get("close", 0)
    entry_low = suggestion.get("entry_low", 0)
    entry_high = suggestion.get("entry_high", 0)
    stop = suggestion.get("stop", 0)
    target = suggestion.get("target", 0)
    rr = suggestion.get("rr", 0)
    qty = suggestion.get("qty", 0)
    risk_per_share = suggestion.get("risk_per_share", 0)
    risk_amount = suggestion.get("risk_amount", 0)
    thesis = suggestion.get("thesis", "")
    invalidation = suggestion.get("invalidation", "")

    message = f"""<b>{symbol}</b>  ₹{close:.2f}

Buy between ₹{entry_low:.0f} and ₹{entry_high:.0f}
Sell if it falls to ₹{stop:.0f}
Sell if it reaches ₹{target:.0f}

Risking ₹{risk_per_share:.0f}/share to make ₹{target - close:.0f}. About 1 risked per {rr:.1f} earned.
Buy {qty} shares. Worst case loss ₹{risk_amount:.0f} (1% of capital).

Why: {thesis}

Wrong if: {invalidation}"""

    return message


def format_daily_digest(
    suggestions: List[Dict],
    rejected: Dict,
    quarantined: List[str],
    gate1_pass: bool,
    total_scanned: int,
) -> str:
    """Format the daily digest message.

    Args:
        suggestions: List of TAKE suggestions
        rejected: Dict of symbol -> rejection reason
        quarantined: List of quarantined symbols
        gate1_pass: Whether NIFTY passed gate 1
        total_scanned: Total symbols scanned

    Returns:
        Formatted message string
    """
    if not gate1_pass:
        return "⚠️ <b>Market Regime: BEARISH</b>\n\nNIFTY 50 is below its 200 EMA. No trades today."

    if not suggestions:
        message = f"📊 <b>Daily Scan Complete</b>\n\n"
        message += f"Scanned {total_scanned} symbols. Nothing today.\n"

        if quarantined:
            message += f"\nQuarantined: {', '.join(quarantined[:3])}"
            if len(quarantined) > 3:
                message += f" and {len(quarantined) - 3} more"

        return message

    # Format each suggestion
    messages = []
    for suggestion in suggestions:
        messages.append(format_suggestion_message(suggestion))

    header = f"🎯 <b>{len(suggestions)} Trade Suggestion{'s' if len(suggestions) > 1 else ''}</b>\n\n"
    separator = "\n\n---\n\n"

    footer = f"\n\n📊 Scanned {total_scanned} symbols"
    if quarantined:
        footer += f". Quarantined {len(quarantined)} (splits/bonuses)"

    return header + separator.join(messages) + footer


def format_weekly_digest(stats: Dict) -> str:
    """Format the weekly digest message.

    Args:
        stats: Statistics dictionary

    Returns:
        Formatted message string
    """
    message = f"""📈 <b>Weekly Performance Report</b>

<b>Last 30 days</b>
Suggested: {stats.get('total_suggested', 0)}
Wins: {stats.get('wins', 0)}  avg +{stats.get('avg_win_pct', 0):.1f}%
Losses: {stats.get('losses', 0)}  avg -{stats.get('avg_loss_pct', 0):.1f}%
Drifted: {stats.get('drifted', 0)}
Net: +₹{stats.get('net_pnl', 0):,.0f} on ₹{stats.get('account_size', 100000):,.0f}
Hit rate: {stats.get('hit_rate', 0):.0f}%   Realised RR: {stats.get('realised_rr', 0):.1f}

<b>Gate Stats</b>
LLM vetoed: {stats.get('llm_vetoed', 0)}
Rejected at gate 4: {stats.get('gate4_rejected', 0)}

<b>Stop Distance Check</b>
avg max_adverse: {stats.get('avg_max_adverse', 0):.1f}%
avg stop distance: {stats.get('avg_stop_distance', 0):.1f}%
{stats.get('stop_analysis', '')}"""

    return message
