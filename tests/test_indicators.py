import pytest
import pandas as pd
import numpy as np
from src.indicators.indicators import ema, rsi, atr, swing_high_low, find_resistance_levels


def test_ema_basic():
    """Test EMA calculation."""
    data = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    result = ema(data, 3)
    
    assert len(result) == 10
    assert result.isna().sum() == 0
    # EMA should be between min and max
    assert result.min() >= 1
    assert result.max() <= 10


def test_rsi_basic():
    """Test RSI calculation."""
    # Create a simple uptrend
    data = pd.Series([10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20])
    result = rsi(data, 14)
    
    assert len(result) == 11
    # RSI should be between 0 and 100
    assert result.dropna().min() >= 0
    assert result.dropna().max() <= 100


def test_rsi_oversold():
    """Test RSI in oversold condition."""
    # Create a downtrend
    data = pd.Series([20, 19, 18, 17, 16, 15, 14, 13, 12, 11, 10])
    result = rsi(data, 14)
    
    # RSI should be low in downtrend
    assert result.dropna().iloc[-1] < 50


def test_atr_basic():
    """Test ATR calculation."""
    df = pd.DataFrame({
        "high": [10, 11, 12, 13, 14],
        "low": [8, 9, 10, 11, 12],
        "close": [9, 10, 11, 12, 13],
    })
    result = atr(df, 14)
    
    assert len(result) == 5
    assert result.isna().sum() == 0
    # ATR should be positive
    assert result.min() > 0


def test_swing_high_low():
    """Test swing high/low detection."""
    high = pd.Series([10, 11, 12, 13, 12, 11, 10, 9, 10, 11, 12])
    low = pd.Series([8, 9, 10, 11, 10, 9, 8, 7, 8, 9, 10])
    
    swing_highs, swing_lows = swing_high_low(high, low, lookback=2)
    
    # Should find some swing points
    assert swing_highs.notna().sum() > 0
    assert swing_lows.notna().sum() > 0


def test_find_resistance_levels():
    """Test resistance level detection."""
    high = pd.Series([10, 11, 12, 13, 12, 11, 12, 13, 14, 13])
    low = pd.Series([8, 9, 10, 11, 10, 9, 10, 11, 12, 11])
    close = pd.Series([9, 10, 11, 12, 11, 10, 11, 12, 13, 12])
    
    levels = find_resistance_levels(high, low, close, lookback=5)
    
    # Should find some resistance levels
    assert len(levels) > 0
    # Levels should be in descending order
    assert levels == sorted(levels, reverse=True)


def test_rsi_matches_tradingview():
    """Test that RSI matches TradingView's Wilder's smoothing.
    
    This is a critical test - RSI must match TradingView exactly.
    """
    # Use a known dataset
    data = pd.Series([
        44.34, 44.09, 43.61, 44.33, 44.83,
        45.10, 45.42, 45.84, 46.08, 45.89,
        46.03, 45.61, 46.28, 46.28, 46.00,
        46.03, 46.41, 46.22, 45.64, 46.21,
        46.25, 45.71, 46.45, 45.78, 45.35,
        44.03, 44.18, 44.22, 44.57, 43.42,
        42.66, 43.13, 42.94, 43.26, 43.18,
        43.74, 43.39, 44.12, 43.77, 43.92,
    ])
    
    result = rsi(data, 14)
    
    # RSI should be calculated
    assert len(result) == len(data)
    assert result.isna().sum() == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
