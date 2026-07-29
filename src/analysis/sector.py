from typing import Dict, List, Optional
import pandas as pd

from src.indicators.indicators import ema, rsi, compute_indicators


# NSE sector indices and their constituent mappings
SECTOR_INDICES = {
    "NIFTY BANK": "BANKNIFTY",
    "NIFTY IT": "NIFTY IT",
    "NIFTY FINANCIAL SERVICES": "FINNIFTY",
    "NIFTY FMCG": "NIFTY FMCG",
    "NIFTY PHARMA": "NIFTY PHARMA",
    "NIFTY AUTO": "NIFTY AUTO",
    "NIFTY METAL": "NIFTY METAL",
    "NIFTY REALTY": "NIFTY REALTY",
    "NIFTY ENERGY": "NIFTY ENERGY",
    "NIFTY MEDIA": "NIFTY MEDIA",
    "NIFTY PSU BANK": "NIFTY PSU BANK",
    "NIFTY PVT BANK": "NIFTY PVT BANK",
    "NIFTY CONSUMER DURABLES": "NIFTY CONSUMPTION",
}

# Stock to sector mapping (simplified)
STOCK_SECTOR = {
    "HDFCBANK": "NIFTY BANK",
    "ICICIBANK": "NIFTY BANK",
    "KOTAKBANK": "NIFTY BANK",
    "AXISBANK": "NIFTY BANK",
    "SBIN": "NIFTY BANK",
    "INDUSINDBK": "NIFTY BANK",
    "FEDERALBNK": "NIFTY BANK",
    "BANDHANBNK": "NIFTY BANK",
    "AUBANK": "NIFTY BANK",

    "TCS": "NIFTY IT",
    "INFY": "NIFTY IT",
    "WIPRO": "NIFTY IT",
    "HCLTECH": "NIFTY IT",
    "TECHM": "NIFTY IT",
    "LTIM": "NIFTY IT",
    "MPHASIS": "NIFTY IT",
    "COFORGE": "NIFTY IT",

    "ITC": "NIFTY FMCG",
    "HINDUNILVR": "NIFTY FMCG",
    "NESTLEIND": "NIFTY FMCG",
    "BRITANNIA": "NIFTY FMCG",
    "TATACONSUM": "NIFTY FMCG",
    "MARICO": "NIFTY FMCG",
    "DABUR": "NIFTY FMCG",
    "GODREJCP": "NIFTY FMCG",
    "EMAMILTD": "NIFTY FMCG",
    "UBL": "NIFTY FMCG",

    "SUNPHARMA": "NIFTY PHARMA",
    "DRREDDY": "NIFTY PHARMA",
    "CIPLA": "NIFTY PHARMA",
    "DIVISLAB": "NIFTY PHARMA",
    "LUPIN": "NIFTY PHARMA",
    "TORNTPHARM": "NIFTY PHARMA",
    "ALKEM": "NIFTY PHARMA",
    "AUROPHARMA": "NIFTY PHARMA",
    "GLENMARK": "NIFTY PHARMA",
    "IPCALAB": "NIFTY PHARMA",

    "MARUTI": "NIFTY AUTO",
    "TATAMOTORS": "NIFTY AUTO",
    "TMPV": "NIFTY AUTO",
    "M&M": "NIFTY AUTO",
    "BAJAJ-AUTO": "NIFTY AUTO",
    "HEROMOTOCO": "NIFTY AUTO",
    "EICHERMOT": "NIFTY AUTO",
    "TVSMOTOR": "NIFTY AUTO",
    "ASHOKLEY": "NIFTY AUTO",
    "MOTHERSON": "NIFTY AUTO",
    "BOSCHLTD": "NIFTY AUTO",
    "EXIDEIND": "NIFTY AUTO",
    "AMARARAJ": "NIFTY AUTO",

    "TATASTEEL": "NIFTY METAL",
    "HINDALCO": "NIFTY METAL",
    "JSWSTEEL": "NIFTY METAL",
    "VEDL": "NIFTY METAL",
    "NALCO": "NIFTY METAL",
    "NMDC": "NIFTY METAL",
    "SAIL": "NIFTY METAL",
    "JINDALSTEL": "NIFTY METAL",
    "NATIONALUM": "NIFTY METAL",
    "HINDZINC": "NIFTY METAL",

    "RELIANCE": "NIFTY ENERGY",
    "ONGC": "NIFTY ENERGY",
    "NTPC": "NIFTY ENERGY",
    "POWERGRID": "NIFTY ENERGY",
    "BPCL": "NIFTY ENERGY",
    "HINDPETRO": "NIFTY ENERGY",
    "IOC": "NIFTY ENERGY",
    "ADANIGREEN": "NIFTY ENERGY",
    "ADANIENSOL": "NIFTY ENERGY",
    "TATAPOWER": "NIFTY ENERGY",

    "LT": "NIFTY FINANCIAL SERVICES",
    "BAJFINANCE": "NIFTY FINANCIAL SERVICES",
    "BAJAJFINSV": "NIFTY FINANCIAL SERVICES",
    "HDFCLIFE": "NIFTY FINANCIAL SERVICES",
    "SBILIFE": "NIFTY FINANCIAL SERVICES",
    "ICICIPRULI": "NIFTY FINANCIAL SERVICES",
    "HDFCAMC": "NIFTY FINANCIAL SERVICES",
    "MUTHOOTFIN": "NIFTY FINANCIAL SERVICES",
    "MANAPPURAM": "NIFTY FINANCIAL SERVICES",
    "CHOLAFIN": "NIFTY FINANCIAL SERVICES",

    "ASIANPAINT": "NIFTY CONSUMER DURABLES",
    "TITAN": "NIFTY CONSUMER DURABLES",
    "VOLTAS": "NIFTY CONSUMER DURABLES",
    "BLUESTARLT": "NIFTY CONSUMER DURABLES",
    "RAJESHEXPO": "NIFTY CONSUMER DURABLES",
    "KALYANKJIL": "NIFTY CONSUMER DURABLES",

    "ULTRACEMCO": "NIFTY CONSUMPTION",
    "SHREECEM": "NIFTY CONSUMPTION",
    "GRASIM": "NIFTY CONSUMPTION",
    "ACC": "NIFTY CONSUMPTION",
    "AMBUJACEM": "NIFTY CONSUMPTION",
    "DALBHARAT": "NIFTY CONSUMPTION",
    "DEEPAKFERT": "NIFTY CONSUMPTION",
}


def get_stock_sector(symbol: str) -> Optional[str]:
    """Get the sector index for a stock.

    Args:
        symbol: Stock symbol

    Returns:
        Sector index name or None
    """
    return STOCK_SECTOR.get(symbol)


def analyze_sector_strength(
    sector_df: pd.DataFrame,
    nifty_df: pd.DataFrame,
) -> Dict:
    """Analyze sector strength relative to NIFTY.

    Args:
        sector_df: Sector index price data
        nifty_df: NIFTY 50 price data

    Returns:
        Dict with sector strength metrics
    """
    if sector_df.empty or nifty_df.empty or len(sector_df) < 50:
        return {
            "sector_trend": "unknown",
            "sector_rs": 1.0,
            "sector_rsi": 50.0,
            "is_strong": False,
        }

    # Calculate sector indicators
    sector_close = sector_df["close"]
    sector_ema20 = ema(sector_close, 20).iloc[-1]
    sector_ema50 = ema(sector_close, 50).iloc[-1]
    sector_rsi_val = rsi(sector_close, 14).iloc[-1]

    # Relative strength vs NIFTY
    sector_returns = sector_close.pct_change().tail(63)
    nifty_returns = nifty_df["close"].pct_change().tail(63)

    if len(sector_returns) > 0 and len(nifty_returns) > 0:
        sector_cum = (1 + sector_returns).cumprod().iloc[-1]
        nifty_cum = (1 + nifty_returns).cumprod().iloc[-1]
        sector_rs = sector_cum / nifty_cum if nifty_cum != 0 else 1.0
    else:
        sector_rs = 1.0

    # Determine trend
    current_price = sector_close.iloc[-1]
    if current_price > sector_ema20 > sector_ema50:
        sector_trend = "strong_uptrend"
    elif current_price > sector_ema50:
        sector_trend = "uptrend"
    elif current_price < sector_ema20 < sector_ema50:
        sector_trend = "strong_downtrend"
    elif current_price < sector_ema50:
        sector_trend = "downtrend"
    else:
        sector_trend = "sideways"

    # Is sector strong?
    is_strong = (sector_rs > 1.0 and
                 sector_trend in ["strong_uptrend", "uptrend"] and
                 sector_rsi_val > 40 and sector_rsi_val < 70)

    return {
        "sector_trend": sector_trend,
        "sector_rs": round(sector_rs, 3),
        "sector_rsi": round(sector_rsi_val, 1),
        "is_strong": is_strong,
    }


def screen_sector(
    symbol: str,
    sector_data: Dict[str, pd.DataFrame],
    nifty_df: pd.DataFrame,
    config: dict,
) -> Dict:
    """Screen sector strength for a stock.

    Args:
        symbol: Stock symbol
        sector_data: Dict mapping sector names to price DataFrames
        nifty_df: NIFTY 50 data
        config: Configuration

    Returns:
        Dict with sector screening result
    """
    sector = get_stock_sector(symbol)

    if sector is None:
        return {
            "passes": True,  # No sector data, allow through
            "reason": None,
            "sector": None,
        }

    sector_df = sector_data.get(sector)

    if sector_df is None or sector_df.empty:
        return {
            "passes": True,  # No sector data, allow through
            "reason": None,
            "sector": sector,
        }

    analysis = analyze_sector_strength(sector_df, nifty_df)

    if not analysis["is_strong"]:
        return {
            "passes": False,
            "reason": f"sector_weak_{analysis['sector_trend']}",
            "sector": sector,
            "details": analysis,
        }

    return {
        "passes": True,
        "reason": None,
        "sector": sector,
        "details": analysis,
    }


def get_sector_recommendation(analysis: Dict) -> str:
    """Get plain language sector recommendation.

    Args:
        analysis: Sector analysis dict

    Returns:
        Plain language string
    """
    trend = analysis.get("sector_trend", "unknown")
    rs = analysis.get("sector_rs", 1.0)

    if trend == "strong_uptrend":
        return f"Sector in strong uptrend, outperforming NIFTY by {(rs-1)*100:.1f}%"
    elif trend == "uptrend":
        return f"Sector in uptrend, slightly outperforming NIFTY"
    elif trend == "strong_downtrend":
        return f"WARNING: Sector in strong downtrend, underperforming NIFTY by {(1-rs)*100:.1f}%"
    elif trend == "downtrend":
        return f"Sector in downtrend, underperforming NIFTY"
    else:
        return f"Sector moving sideways"
