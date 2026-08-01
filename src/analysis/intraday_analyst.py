"""LLM analysis for 2-3 day hold trades.

Separate prompts for entry review and exit review.
"""
import json
import os
from typing import Dict, Optional

import requests

from src.analysis.rule_scorer import score_candidate


ENTRY_PROMPT = """You are reviewing a 2-3 day swing trade for Indian equities (NSE).
The stock will be bought today and held for 2-3 days.

You have VETO POWER ONLY. Reject if:
- Market is bearish (NIFTY below 200 EMA)
- Stock is overbought (RSI > 65)
- Volume is very low (below 0.5x average)
- Earnings within 3 days
- Stock is in a weak sector

Do NOT reject for:
- General market weakness (individual stocks can outperform)
- Mild pullbacks (this IS a pullback entry)
- RSI in 40-60 range (healthy)

Write the thesis in 2-3 sentences: why this setup looks good, what the technical picture shows, and what could go wrong.
Default to TAKE unless there is a clear problem.
Reply with JSON: {"verdict": "TAKE" or "SKIP", "thesis": "2-3 sentence explanation", "invalidation": "what kills it"}"""

EXIT_PROMPT = """You are reviewing a stock that was suggested for a 2-3 day hold.
The stock was suggested at a certain price and you need to decide: should the user EXIT or HOLD?

Current situation:
- Entry price: ₹{entry_price}
- Current price: ₹{current_price}
- P&L: {pnl_pct}%
- Days held: {hold_days}
- RSI: {rsi}
- Price vs EMA20: {price_vs_ema}
- Volume trend: {volume_trend}

Rules:
- EXIT if: RSI > 70, price below EMA20 for 2+ days, volume declining sharply
- HOLD if: trend intact, RSI 40-65, price above key EMAs
- Consider EXIT if: profit > 3% and momentum slowing

Write 2-3 sentences: current technical picture, why to hold or exit, and what to watch.
Reply with JSON: {{"action": "EXIT" or "HOLD", "reason": "2-3 sentence explanation"}}"""


def _parse_llm_response(text: str) -> Optional[Dict]:
    text = text.strip()
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0].strip()
    elif "```" in text:
        text = text.split("```")[1].split("```")[0].strip()
    return json.loads(text)


def _call_openai_compatible(base_url: str, api_key: str, model: str, system_prompt: str, user_prompt: str, timeout: int = 20) -> Optional[str]:
    url = f"{base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 300,
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
    if resp.status_code == 200:
        return resp.json()["choices"][0]["message"]["content"]
    return None


def analyze_entry(candidate: Dict) -> Dict:
    """Review an entry candidate using LLM."""
    prompt = f"""Review this 2-3 day swing trade:

Symbol: {candidate.get('symbol')}
Setup: {candidate.get('setup_type')}
Current Price: ₹{candidate.get('close')}
Entry Zone: ₹{candidate.get('entry_low'):.0f} to ₹{candidate.get('entry_high'):.0f}
Stop Loss: ₹{candidate.get('stop')}
Target: ₹{candidate.get('target')}
R:R: {candidate.get('rr')}
RSI(14): {candidate.get('rsi14')}
ADX(14): {candidate.get('adx14')}
Volume: {candidate.get('vol_ratio', 1):.1f}x average
Thesis: {candidate.get('thesis')}"""

    # Try Groq first
    groq_key = os.environ.get("GROQ_API_KEY")
    if groq_key:
        try:
            text = _call_openai_compatible(
                "https://api.groq.com/openai/v1", groq_key,
                "llama-3.3-70b-versatile", ENTRY_PROMPT, prompt,
            )
            if text:
                result = _parse_llm_response(text)
                verdict = result.get("verdict", "SKIP")
                if verdict not in {"TAKE", "SKIP"}:
                    verdict = "SKIP"
                return {
                    "verdict": verdict,
                    "thesis": result.get("thesis", ""),
                    "invalidation": result.get("invalidation", ""),
                    "flags": ["GROQ"],
                }
        except Exception:
            pass

    # Fallback: rule-based
    return score_candidate(candidate)


def analyze_exit(position: Dict) -> Dict:
    """Review an open position using LLM."""
    prompt = EXIT_PROMPT.format(
        entry_price=position.get("entry_price", 0),
        current_price=position.get("current_price", 0),
        pnl_pct=position.get("pnl_pct", 0),
        hold_days=position.get("hold_days", 0),
        rsi=position.get("rsi", 50),
        price_vs_ema="above" if position.get("current_price", 0) > position.get("ema20", 0) else "below",
        volume_trend="normal" if position.get("vol_ratio", 1) >= 0.8 else "declining",
    )

    groq_key = os.environ.get("GROQ_API_KEY")
    if groq_key:
        try:
            text = _call_openai_compatible(
                "https://api.groq.com/openai/v1", groq_key,
                "llama-3.3-70b-versatile", EXIT_PROMPT, prompt,
            )
            if text:
                result = _parse_llm_response(text)
                action = result.get("action", "HOLD")
                if action not in {"EXIT", "HOLD"}:
                    action = "HOLD"
                return {
                    "action": action,
                    "reason": result.get("reason", ""),
                    "flags": ["GROQ"],
                }
        except Exception:
            pass

    # Fallback: rule-based exit
    rsi = position.get("rsi", 50)
    pnl = position.get("pnl_pct", 0)
    if rsi > 70 or pnl > 3:
        return {"action": "EXIT", "reason": f"RSI {rsi:.0f}, P&L {pnl:.1f}%", "flags": ["RULE"]}
    return {"action": "HOLD", "reason": "Trend intact", "flags": ["RULE"]}
