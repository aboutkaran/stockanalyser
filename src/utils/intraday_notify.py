"""Telegram message formatting for 2-3 day hold signals."""
from typing import Dict, List


def format_entry_signal(setup: Dict) -> str:
    """Format a BUY signal for Telegram."""
    symbol = setup.get("symbol", "")
    close = setup.get("close", 0)
    entry_low = setup.get("entry_low", 0)
    entry_high = setup.get("entry_high", 0)
    stop = setup.get("stop", 0)
    target = setup.get("target", 0)
    rr = setup.get("rr", 0)
    qty = setup.get("qty", 0)
    setup_type = setup.get("setup_type", "")
    thesis = setup.get("llm_thesis", "") or setup.get("thesis", "")

    return f"""🎯 <b>BUY: {symbol}</b> at ₹{close:.0f}

Buy between ₹{entry_low:.0f} and ₹{entry_high:.0f}
Stop: ₹{stop:.0f} | Target: ₹{target:.0f} | R:R 1:{rr:.1f}
Qty: {qty} shares (risk ₹{setup.get('risk_amount', 0):.0f})

Setup: {setup_type}
Why: {thesis}"""


def format_exit_signal(signal: Dict) -> str:
    """Format an EXIT signal for Telegram."""
    symbol = signal.get("symbol", "")
    entry_price = signal.get("entry_price", 0)
    current_price = signal.get("current_price", 0)
    pnl_pct = signal.get("pnl_pct", 0)
    reason = signal.get("reason", "")
    suggestion_date = signal.get("suggestion_date", "")

    emoji = "✅" if pnl_pct > 0 else "❌"
    pnl_str = f"+{pnl_pct}%" if pnl_pct > 0 else f"{pnl_pct}%"

    return f"""{emoji} <b>EXIT: {symbol}</b> at ₹{current_price:.0f}

Suggested at ₹{entry_price:.0f} on {suggestion_date}
P&L: {pnl_str}

Reason: {reason}"""


def format_hold_signal(signal: Dict) -> str:
    """Format a HOLD signal for Telegram."""
    symbol = signal.get("symbol", "")
    entry_price = signal.get("entry_price", 0)
    current_price = signal.get("current_price", 0)
    pnl_pct = signal.get("pnl_pct", 0)
    rsi = signal.get("rsi", 0)

    pnl_str = f"+{pnl_pct}%" if pnl_pct > 0 else f"{pnl_pct}%"

    return f"""⏸️ <b>HOLD: {symbol}</b>

Suggested at ₹{entry_price:.0f}, now ₹{current_price:.0f} ({pnl_str})
RSI: {rsi:.0f}, trend intact"""


def format_intraday_digest(
    exit_signals: List[Dict],
    hold_signals: List[Dict],
    entry_setups: List[Dict],
    total_scanned: int,
) -> str:
    """Format the complete intraday digest message."""
    parts = []

    # Exit signals
    exits = [s for s in exit_signals if s.get("action") == "EXIT"]
    if exits:
        parts.append("─── <b>EXITS</b> ───")
        for s in exits:
            parts.append(format_exit_signal(s))

    # Hold signals
    if hold_signals:
        parts.append("─── <b>HOLDS</b> ───")
        for s in hold_signals:
            parts.append(format_hold_signal(s))

    # Entry signals
    if entry_setups:
        parts.append("─── <b>NEW BUYS</b> ───")
        for s in entry_setups:
            parts.append(format_entry_signal(s))

    if not parts:
        return f"📊 <b>Trade Update</b>\n\nNo signals today. Scanned {total_scanned} stocks."

    header = f"📊 <b>Trade Update</b>\n\n"
    separator = "\n\n"
    footer = f"\n\n📊 Scanned {total_scanned} stocks"

    return header + separator.join(parts) + footer
