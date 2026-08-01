import json
import os
from typing import Dict, Optional

import requests

from src.analysis.rule_scorer import score_candidate


SYSTEM_PROMPT = """You are a swing trade reviewer for Indian equities (NSE). A
deterministic rule engine has pre-screened this candidate on trend, momentum,
relative strength, and reward-to-risk. Your job: catch problems the rules cannot see.

You have VETO POWER ONLY. You may downgrade to SKIP. You may not upgrade.

Reject ONLY if there is a CLEAR problem:
- Earnings within 5 days (gap risk)
- Stock crashed >10% in the last week
- RSI above 70 (overbought, likely to pull back)
- RSI below 35 (breaking down, likely to fall further)
- Stock is in a sector that has been consistently underperforming for weeks
- Price is far below all key EMAs with no sign of recovery

Do NOT reject for:
- General bearish market (individual stocks can outperform)
- Mild pullbacks (this IS a pullback entry strategy)
- Average volume
- RSI in the 40-65 range (healthy)

Write the thesis in one sentence.
State plainly what would prove the thesis wrong.

Default to TAKE unless you find a specific problem."""

VALID_VERDICTS = {"TAKE", "WATCH", "SKIP"}


def _build_prompt(candidate: Dict) -> str:
    return f"""Review this swing trade candidate:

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


def _parse_llm_response(text: str) -> Optional[Dict]:
    text = text.strip()
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0].strip()
    elif "```" in text:
        text = text.split("```")[1].split("```")[0].strip()
    result = json.loads(text)
    verdict = result.get("verdict", "SKIP")
    if verdict not in VALID_VERDICTS:
        verdict = "SKIP"
    return {
        "verdict": verdict,
        "thesis": result.get("thesis", ""),
        "invalidation": result.get("invalidation", ""),
        "flags": result.get("flags", []),
    }


def _call_openai_compatible(
    base_url: str,
    api_key: str,
    model: str,
    prompt: str,
    timeout: int = 30,
) -> Optional[str]:
    url = f"{base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 500,
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
    if resp.status_code == 200:
        return resp.json()["choices"][0]["message"]["content"]
    return None


def _try_gemini(candidate: Dict, api_key: str, model: str) -> Optional[Dict]:
    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        llm = genai.GenerativeModel(model, system_instruction=SYSTEM_PROMPT)
        prompt = _build_prompt(candidate)
        response = llm.generate_content(prompt)
        return _parse_llm_response(response.text)
    except Exception as e:
        error_str = str(e)
        if "429" in error_str or "quota" in error_str.lower():
            return None
        return {
            "verdict": "SKIP",
            "thesis": "",
            "invalidation": "",
            "flags": [f"GEMINI_ERROR: {str(e)[:100]}"],
        }


def _try_groq(candidate: Dict) -> Optional[Dict]:
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        return None
    try:
        prompt = _build_prompt(candidate)
        text = _call_openai_compatible(
            "https://api.groq.com/openai/v1",
            api_key,
            "llama-3.3-70b-versatile",
            prompt,
            timeout=20,
        )
        if text:
            return _parse_llm_response(text)
    except Exception:
        pass
    return None


def _try_cerebras(candidate: Dict) -> Optional[Dict]:
    api_key = os.environ.get("CEREBRAS_API_KEY")
    if not api_key:
        return None
    try:
        prompt = _build_prompt(candidate)
        text = _call_openai_compatible(
            "https://api.cerebras.ai/v1",
            api_key,
            "gpt-oss-120b",
            prompt,
            timeout=30,
        )
        if text:
            return _parse_llm_response(text)
    except Exception:
        pass
    return None


def analyze_with_retry(
    candidate: Dict,
    api_key: str,
    model: str = "gemini-2.0-flash",
    max_retries: int = 1,
) -> Dict:
    for attempt in range(max_retries + 1):
        # Try Groq first (fast, generous free tier)
        result = _try_groq(candidate)
        if result and "LLM_PARSE_FAIL" not in result.get("flags", []):
            result["flags"] = result.get("flags", []) + ["GROQ"]
            return result

        # Groq failed — try Cerebras
        result = _try_cerebras(candidate)
        if result and "LLM_PARSE_FAIL" not in result.get("flags", []):
            result["flags"] = result.get("flags", []) + ["CEREBRAS"]
            return result

        # Cerebras failed — try Gemini
        result = _try_gemini(candidate, api_key, model)
        if result and "LLM_PARSE_FAIL" not in result.get("flags", []):
            result["flags"] = result.get("flags", []) + ["GEMINI"]
            return result

        # All LLMs failed — use rule-based scorer
        return score_candidate(candidate)

    return score_candidate(candidate)
