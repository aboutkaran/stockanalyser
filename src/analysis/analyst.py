import json
import os
from typing import Dict, Optional

import google.generativeai as genai


SYSTEM_PROMPT = """You are reviewing a swing trade candidate for an Indian equity (NSE). A
deterministic rule engine has already approved this setup on trend, momentum,
relative strength, and reward-to-risk grounds. Your job is narrow: catch MAJOR problems
the rules cannot see.

You have VETO POWER ONLY. You may downgrade to SKIP. You may not upgrade, and you
may not suggest any other symbol.

ONLY reject the candidate if there is a CLEAR and SERIOUS problem:
- Results are announced within 5 days (prices gap unpredictably around these)
- The stock has crashed more than 15% in the last week
- There is obvious data corruption or inconsistency

Do NOT reject for:
- General market weakness
- Sector concerns
- Mildly bearish indicators
- Being near support/resistance
- Low volume

Write the thesis in plain language. Two or three sentences.
State plainly what would prove the thesis wrong.

Default to TAKE unless there is a CLEAR reason to SKIP."""

VALID_VERDICTS = {"TAKE", "WATCH", "SKIP"}


def analyze_candidate(
    candidate: Dict,
    api_key: str,
    model: str = "gemini-2.0-flash",
) -> Dict:
    """Analyze a trade candidate using Gemini LLM.

    Args:
        candidate: Dictionary with computed indicators and trade plan
        api_key: Gemini API key
        model: Model to use

    Returns:
        Dict with:
        - verdict: TAKE, WATCH, or SKIP
        - thesis: Plain language explanation
        - invalidation: What would prove thesis wrong
        - flags: List of flags
    """
    # Configure Gemini
    genai.configure(api_key=api_key)
    llm = genai.GenerativeModel(model, system_instruction=SYSTEM_PROMPT)

    # Prepare candidate data for LLM (computed values only, no raw series)
    prompt = f"""Review this swing trade candidate:

Symbol: {candidate.get('symbol')}
Current Price: ₹{candidate.get('close')}
Entry Zone: ₹{candidate.get('entry_low')} to ₹{candidate.get('entry_high')}
Stop Loss: ₹{candidate.get('stop')}
Target: ₹{candidate.get('target')}
Risk-Reward Ratio: {candidate.get('rr')}
Position Size: {candidate.get('qty')} shares
Risk Amount: ₹{candidate.get('risk_amount')}

Technical Indicators:
- RSI (14): {candidate.get('rsi14')}
- ATR (14): {candidate.get('atr14')}
- 20-day EMA: {candidate.get('ema20')}
- 50-day EMA: {candidate.get('ema50')}
- 200-day EMA: {candidate.get('ema200')}
- Relative Strength vs NIFTY (3m): {candidate.get('rs_3m_vs_nifty')}
- Volume Today vs 20-day Avg: {candidate.get('vol_today', 0) / candidate.get('vol20avg', 1):.2f}x

Recent Price Action:
- 20-day High: ₹{candidate.get('high_20d')}
- Current pullback from high: {((candidate.get('high_20d', 0) - candidate.get('close', 0)) / candidate.get('high_20d', 1) * 100):.1f}%
- 10-day Swing Low: ₹{candidate.get('swing_low_10d')}

Earnings Proximity: {candidate.get('earnings_flag', 'None')}

Provide your analysis as JSON with:
{{
  "verdict": "TAKE" or "WATCH" or "SKIP",
  "thesis": "2-3 sentence plain language explanation",
  "invalidation": "What would prove this wrong",
  "flags": ["any", "flags"]
}}"""

    try:
        response = llm.generate_content(prompt)

        # Parse JSON response
        text = response.text.strip()

        # Try to extract JSON from response
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()

        result = json.loads(text)

        # Validate verdict
        verdict = result.get("verdict", "SKIP")
        if verdict not in VALID_VERDICTS:
            verdict = "SKIP"

        return {
            "verdict": verdict,
            "thesis": result.get("thesis", ""),
            "invalidation": result.get("invalidation", ""),
            "flags": result.get("flags", []),
        }

    except json.JSONDecodeError:
        return {
            "verdict": "SKIP",
            "thesis": "",
            "invalidation": "",
            "flags": ["LLM_PARSE_FAIL"],
        }
    except Exception as e:
        error_str = str(e)
        if "429" in error_str or "quota" in error_str.lower():
            return {
                "verdict": "TAKE",
                "thesis": "LLM quota exceeded - passing through without review",
                "invalidation": "",
                "flags": ["LLM_QUOTA_EXCEEDED"],
            }
        return {
            "verdict": "SKIP",
            "thesis": "",
            "invalidation": "",
            "flags": [f"LLM_ERROR: {str(e)}"],
        }


def analyze_with_retry(
    candidate: Dict,
    api_key: str,
    model: str = "gemini-2.0-flash",
    max_retries: int = 1,
) -> Dict:
    """Analyze a candidate with retry on malformed response.

    Args:
        candidate: Trade candidate
        api_key: Gemini API key
        model: Model to use
        max_retries: Number of retries

    Returns:
        Analysis result dict
    """
    for attempt in range(max_retries + 1):
        result = analyze_candidate(candidate, api_key, model)

        # If we got a valid response (not parse fail), return it
        if "LLM_PARSE_FAIL" not in result.get("flags", []):
            return result

    # All retries failed
    return {
        "verdict": "SKIP",
        "thesis": "",
        "invalidation": "",
        "flags": ["LLM_PARSE_FAIL"],
    }
