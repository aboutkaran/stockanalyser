import os
import json
from typing import Dict, List, Optional
from datetime import datetime, timedelta

import requests
import google.generativeai as genai


NEWS_SYSTEM_PROMPT = """You are an equity news analyst for Indian stock markets (NSE).
Your job is to analyze recent news about a stock and provide a sentiment assessment.

You have VETO POWER ONLY for trade candidates. You may recommend SKIP if:
- There is significant negative news (lawsuits, regulatory issues, management fraud)
- The company is facing major operational problems
- There are red flags in recent announcements
- The news sentiment contradicts the bullish technical setup

You may NOT recommend TAKE or upgrade a candidate. Only SKIP or neutral.

Provide your analysis in plain language. No jargon. Two or three sentences max.

IMPORTANT: Return ONLY valid JSON, no markdown, no extra text."""

VALID_VERDICTS = {"TAKE", "WATCH", "SKIP"}


def search_web(query: str, num_results: int = 5) -> List[Dict]:
    """Search the web for recent news.

    Args:
        query: Search query
        num_results: Number of results to return

    Returns:
        List of dicts with title, snippet, url
    """
    # This is a placeholder - in production you would use:
    # 1. Google Custom Search API (free tier: 100 queries/day)
    # 2. NewsAPI (free tier: 100 requests/day)
    # 3. Bing News Search API (free tier: 1000 queries/month)

    # For now, return empty list (will be enhanced with actual API)
    return []


def fetch_nse_announcements(symbol: str) -> List[Dict]:
    """Fetch recent announcements from NSE.

    Args:
        symbol: Stock symbol

    Returns:
        List of announcement dicts
    """
    # NSE API endpoint for corporate announcements
    url = f"https://www.nseindia.com/api/corporates-news?index=equities&symbol={symbol}"

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
    }

    try:
        session = requests.Session()
        # First hit the main page to get cookies
        session.get("https://www.nseindia.com", headers=headers, timeout=10)

        # Then fetch the API
        response = session.get(url, headers=headers, timeout=10)

        if response.status_code == 200:
            data = response.json()
            return data.get("data", [])[:10]  # Return top 10
    except Exception as e:
        print(f"Error fetching NSE announcements for {symbol}: {e}")

    return []


def analyze_news_sentiment(
    symbol: str,
    news_items: List[Dict],
    api_key: str,
    model: str = "gemini-1.5-flash",
) -> Dict:
    """Analyze news sentiment using Gemini.

    Args:
        symbol: Stock symbol
        news_items: List of news dicts with title/snippet
        api_key: Gemini API key
        model: Model to use

    Returns:
        Dict with:
        - sentiment: positive, negative, neutral
        - verdict: TAKE, WATCH, or SKIP
        - summary: Plain language summary
        - flags: List of flags
    """
    if not news_items:
        return {
            "sentiment": "neutral",
            "verdict": "WATCH",
            "summary": "No recent news found for this stock.",
            "flags": ["NO_NEWS"],
        }

    # Configure Gemini
    genai.configure(api_key=api_key)
    llm = genai.GenerativeModel(model, system_instruction=NEWS_SYSTEM_PROMPT)

    # Format news for prompt
    news_text = ""
    for i, item in enumerate(news_items[:5], 1):
        title = item.get("title", "")
        snippet = item.get("snippet", "")
        date = item.get("date", "")
        news_text += f"{i}. [{date}] {title}\n   {snippet}\n\n"

    prompt = f"""Analyze this recent news for {symbol}:

{news_text}

Provide your analysis as JSON:
{{
  "sentiment": "positive" or "negative" or "neutral",
  "verdict": "TAKE" or "WATCH" or "SKIP",
  "summary": "2-3 sentence plain language summary",
  "flags": ["any", "concerning", "flags"]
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
        verdict = result.get("verdict", "WATCH")
        if verdict not in VALID_VERDICTS:
            verdict = "WATCH"

        return {
            "sentiment": result.get("sentiment", "neutral"),
            "verdict": verdict,
            "summary": result.get("summary", ""),
            "flags": result.get("flags", []),
        }

    except json.JSONDecodeError:
        return {
            "sentiment": "neutral",
            "verdict": "WATCH",
            "summary": "",
            "flags": ["NEWS_PARSE_FAIL"],
        }
    except Exception as e:
        return {
            "sentiment": "neutral",
            "verdict": "WATCH",
            "summary": "",
            "flags": [f"NEWS_ERROR: {str(e)}"],
        }


def check_news_for_candidate(
    symbol: str,
    api_key: str,
    gemini_api_key: str,
    model: str = "gemini-1.5-flash",
) -> Dict:
    """Check news for a trade candidate.

    Args:
        symbol: Stock symbol
        api_key: News API key (optional)
        gemini_api_key: Gemini API key
        model: Model to use

    Returns:
        Dict with news analysis
    """
    # Fetch news from multiple sources
    news_items = []

    # Try NSE announcements
    nse_news = fetch_nse_announcements(symbol)
    for item in nse_news:
        news_items.append({
            "title": item.get("desc", ""),
            "snippet": item.get("desc", ""),
            "date": item.get("data", ""),
            "source": "NSE",
        })

    # Try web search
    web_news = search_web(f"{symbol} stock news India", num_results=5)
    for item in web_news:
        news_items.append({
            "title": item.get("title", ""),
            "snippet": item.get("snippet", ""),
            "date": "",
            "source": "Web",
        })

    # Analyze sentiment
    if gemini_api_key:
        return analyze_news_sentiment(symbol, news_items, gemini_api_key, model)
    else:
        return {
            "sentiment": "neutral",
            "verdict": "WATCH",
            "summary": "News analysis skipped (no API key).",
            "flags": ["NO_API_KEY"],
        }


def batch_check_news(
    symbols: List[str],
    api_key: str,
    gemini_api_key: str,
    model: str = "gemini-1.5-flash",
) -> Dict[str, Dict]:
    """Check news for multiple symbols.

    Args:
        symbols: List of stock symbols
        api_key: News API key
        gemini_api_key: Gemini API key
        model: Model to use

    Returns:
        Dict mapping symbol to news analysis
    """
    results = {}

    for symbol in symbols:
        results[symbol] = check_news_for_candidate(
            symbol, api_key, gemini_api_key, model
        )

    return results
