"""Rule-based scoring fallback when LLM is unavailable.

Scores candidates on a 0-10 scale based on technical indicators.
Higher score = higher conviction trade.
"""
from typing import Dict


def score_candidate(candidate: Dict) -> Dict:
    score = 5.0
    flags = []
    reasons = []

    rsi = candidate.get("rsi14", 50)
    if 45 <= rsi <= 60:
        score += 1.5
        reasons.append(f"RSI healthy at {rsi:.0f}")
    elif 40 <= rsi <= 65:
        score += 0.5
    elif rsi > 65:
        score -= 1.5
        flags.append("RSI_OVERBOUGHT")
    elif rsi < 40:
        score -= 1.5
        flags.append("RSI_WEAK")

    rs = candidate.get("rs_3m_vs_nifty", 1.0)
    if rs >= 1.1:
        score += 1.5
        reasons.append(f"Strong RS {rs:.2f}x")
    elif rs >= 1.0:
        score += 0.5
    elif rs < 0.9:
        score -= 1.0
        flags.append("WEAK_RS")

    vol = candidate.get("vol20avg", 0)
    vol_today = candidate.get("vol_today", 0)
    if vol > 0:
        vol_ratio = vol_today / vol
        if vol_ratio >= 1.5:
            score += 1.0
            reasons.append("Strong volume")
        elif vol_ratio >= 1.0:
            score += 0.3
        elif vol_ratio < 0.5:
            score -= 0.5
            flags.append("LOW_VOLUME")

    rr = candidate.get("rr", 0)
    if rr >= 3.0:
        score += 1.5
        reasons.append(f"Excellent R:R {rr:.1f}")
    elif rr >= 2.0:
        score += 0.5
    elif rr < 1.5:
        score -= 1.0
        flags.append("LOW_RR")

    adx = candidate.get("adx14", 0)
    if adx >= 25:
        score += 0.5
        reasons.append(f"Strong trend ADX {adx:.0f}")
    elif adx < 15:
        score -= 0.5
        flags.append("WEAK_TREND")

    bb_pct = candidate.get("bb_pct", 0.5)
    if bb_pct < 0.2 or bb_pct > 0.8:
        score += 0.5
        reasons.append("Squeeze detected")

    score = max(0, min(10, score))

    thesis = ". ".join(reasons) if reasons else "Technical setup meets minimum criteria"
    verdict = "TAKE" if score >= 7.0 else "SKIP"

    return {
        "score": score,
        "verdict": verdict,
        "thesis": f"[Rule-scored {score:.1f}/10] {thesis}",
        "invalidation": "Stop loss hit or RSI drops below 35",
        "flags": flags,
    }


def score_candidates(candidates: list) -> list:
    scored = []
    for c in candidates:
        result = score_candidate(c)
        result["symbol"] = c.get("symbol", "")
        result["candidate"] = c
        scored.append(result)
    return sorted(scored, key=lambda x: x["score"], reverse=True)
