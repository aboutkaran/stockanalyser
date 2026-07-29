import pandas as pd
import numpy as np
from typing import List, Tuple, Dict


def ema(series: pd.Series, span: int) -> pd.Series:
    """Exponential Moving Average matching TradingView's default."""
    return series.ewm(span=span, adjust=False).mean()


def sma(series: pd.Series, period: int) -> pd.Series:
    """Simple Moving Average."""
    return series.rolling(window=period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's RSI matching TradingView's default.

    Uses Wilder's smoothing (EMA with alpha=1/period), NOT simple moving average.
    An SMA-based RSI differs by 5-10 points and will not match TradingView.
    """
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    return 100 - (100 / (1 + avg_gain / avg_loss))


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average True Range with Wilder's smoothing.

    Args:
        df: DataFrame with columns: high, low, close
        period: ATR period (default 14)
    """
    high = df["high"]
    low = df["low"]
    close = df["close"]

    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()

    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr_val = tr.ewm(alpha=1/period, adjust=False).mean()
    return atr_val


def swing_high_low(high: pd.Series, low: pd.Series, lookback: int = 10) -> Tuple[pd.Series, pd.Series]:
    """Detect swing highs and lows over a rolling window.

    A swing high is a high that is higher than the lookback bars on either side.
    A swing low is a low that is lower than the lookback bars on either side.

    Returns:
        Tuple of (swing_highs, swing_lows) as Series with NaN where no swing
    """
    swing_highs = pd.Series(np.nan, index=high.index)
    swing_lows = pd.Series(np.nan, index=low.index)

    for i in range(lookback, len(high)):
        window_high = high.iloc[i - lookback:i + 1]
        window_low = low.iloc[i - lookback:i + 1]

        if high.iloc[i] == window_high.max():
            swing_highs.iloc[i] = high.iloc[i]

        if low.iloc[i] == window_low.min():
            swing_lows.iloc[i] = low.iloc[i]

    return swing_highs, swing_lows


def find_resistance_levels(high: pd.Series, low: pd.Series, close: pd.Series, lookback: int = 20) -> List[float]:
    """Find resistance levels using recent swing highs and price clustering.

    Returns a sorted list of resistance levels (descending).
    """
    swing_highs, _ = swing_high_low(high, low, lookback=5)

    recent_highs = swing_highs.dropna().tail(lookback)
    if recent_highs.empty:
        return []

    levels = recent_highs.values.tolist()

    # Cluster nearby levels (within 1% of each other)
    clustered = []
    for level in sorted(levels, reverse=True):
        if not clustered or abs(level - clustered[-1]) / clustered[-1] > 0.01:
            clustered.append(level)

    return clustered


def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """MACD indicator matching TradingView's default.

    Returns:
        Tuple of (macd_line, signal_line, histogram)
    """
    ema_fast = ema(series, fast)
    ema_slow = ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def stochastic_rsi(series: pd.Series, rsi_period: int = 14, stoch_period: int = 14,
                   k_smooth: int = 3, d_smooth: int = 3) -> Tuple[pd.Series, pd.Series]:
    """Stochastic RSI matching TradingView's default.

    Returns:
        Tuple of (K line, D line)
    """
    rsi_val = rsi(series, rsi_period)
    stoch_rsi = (rsi_val - rsi_val.rolling(window=stoch_period).min()) / \
                (rsi_val.rolling(window=stoch_period).max() - rsi_val.rolling(window=stoch_period).min())
    k_line = stoch_rsi.rolling(window=k_smooth).mean() * 100
    d_line = k_line.rolling(window=d_smooth).mean()
    return k_line, d_line


def adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average Directional Index matching TradingView's default.

    Measures trend strength regardless of direction.
    """
    high = df["high"]
    low = df["low"]
    close = df["close"]

    # True Range
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    # Directional Movement
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low

    plus_dm = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0), index=df.index)
    minus_dm = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0), index=df.index)

    # Wilder's smoothing
    atr_val = tr.ewm(alpha=1/period, adjust=False).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, adjust=False).mean() / atr_val)
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, adjust=False).mean() / atr_val)

    # ADX
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di))
    adx_val = dx.ewm(alpha=1/period, adjust=False).mean()

    return adx_val


def obv(close: pd.Series, volume: pd.Series) -> pd.Series:
    """On-Balance Volume indicator.

    Volume adds on up days, subtracts on down days.
    """
    direction = np.sign(close.diff())
    direction.iloc[0] = 0
    obv_val = (volume * direction).cumsum()
    return obv_val


def bollinger_bands(series: pd.Series, period: int = 20, std_dev: float = 2.0) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Bollinger Bands matching TradingView's default.

    Returns:
        Tuple of (upper_band, middle_band, lower_band)
    """
    middle = sma(series, period)
    std = series.rolling(window=period).std()
    upper = middle + (std * std_dev)
    lower = middle - (std * std_dev)
    return upper, middle, lower


def bollinger_bandwidth(series: pd.Series, period: int = 20, std_dev: float = 2.0) -> pd.Series:
    """Bollinger Bandwidth - measures volatility contraction/expansion."""
    upper, middle, lower = bollinger_bands(series, period, std_dev)
    bandwidth = ((upper - lower) / middle) * 100
    return bandwidth


def bollinger_percent(series: pd.Series, period: int = 20, std_dev: float = 2.0) -> pd.Series:
    """Bollinger %B - position within the bands (0 = lower, 1 = upper)."""
    upper, middle, lower = bollinger_bands(series, period, std_dev)
    percent_b = (series - lower) / (upper - lower)
    return percent_b


def historical_volatility(close: pd.Series, period: int = 20) -> pd.Series:
    """Historical volatility as annualized standard deviation of returns."""
    returns = close.pct_change()
    hv = returns.rolling(window=period).std() * np.sqrt(252) * 100
    return hv


def keltner_channel(df: pd.DataFrame, ema_period: int = 20, atr_period: int = 10, multiplier: float = 1.5) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Keltner Channel indicator.

    Returns:
        Tuple of (upper_band, middle_line, lower_band)
    """
    middle = ema(df["close"], ema_period)
    atr_val = atr(df, atr_period)
    upper = middle + (multiplier * atr_val)
    lower = middle - (multiplier * atr_val)
    return upper, middle, lower


def squeeze_detector(close: pd.Series, high: pd.Series, low: pd.Series) -> Tuple[pd.Series, pd.Series]:
    """Squeeze detection using Bollinger Bands inside Keltner Channels.

    Returns:
        Tuple of (squeeze_on, momentum)
    """
    # Bollinger Bands
    bb_upper, bb_middle, bb_lower = bollinger_bands(close, 20, 2.0)

    # Keltner Channels (simplified)
    kc_middle = ema(close, 20)
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    kc_atr = tr.ewm(alpha=1/10, adjust=False).mean()
    kc_upper = kc_middle + (1.5 * kc_atr)
    kc_lower = kc_middle - (1.5 * kc_atr)

    # Squeeze: BB inside KC
    squeeze_on = (bb_lower > kc_lower) & (bb_upper < kc_upper)

    # Momentum (close - midline of BB)
    momentum = close - bb_middle

    return squeeze_on, momentum


def relative_strength(stock_returns: pd.Series, index_returns: pd.Series, period: int = 63) -> float:
    """Calculate relative strength vs index over a period.

    Args:
        stock_returns: Daily returns of the stock
        index_returns: Daily returns of the index (NIFTY)
        period: Number of trading days (default 63 = ~3 months)

    Returns:
        RS ratio (>1 means outperforming)
    """
    if len(stock_returns) < period or len(index_returns) < period:
        return 1.0

    stock_cum = (1 + stock_returns.tail(period)).cumprod().iloc[-1]
    index_cum = (1 + index_returns.tail(period)).cumprod().iloc[-1]

    return stock_cum / index_cum if index_cum != 0 else 1.0


def relative_strength_rank(stock_returns: pd.Series, index_returns: pd.Series, period: int = 63) -> float:
    """Calculate RS rank (0-100) based on performance over period.

    Higher = stronger relative performance.
    """
    if len(stock_returns) < period or len(index_returns) < period:
        return 50.0

    stock_total = (1 + stock_returns.tail(period)).cumprod().iloc[-1] - 1
    index_total = (1 + index_returns.tail(period)).cumprod().iloc[-1] - 1

    # Simple ranking: positive outperformance = high rank
    diff = stock_total - index_total
    # Map to 0-100 scale (roughly)
    rank = 50 + (diff * 500)  # +/-10% diff maps to +/-50 rank points
    return max(0, min(100, rank))


def volume_price_trend(close: pd.Series, volume: pd.Series) -> pd.Series:
    """Volume Price Trend (VPT) indicator.

    Cumulative volume weighted by price change.
    """
    pct_change = close.pct_change()
    vpt = (volume * pct_change).cumsum()
    return vpt


def accumulation_distribution(df: pd.DataFrame) -> pd.Series:
    """Accumulation/Distribution Line.

    Measures money flow based on price position within range.
    """
    high = df["high"]
    low = df["low"]
    close = df["close"]
    volume = df["volume"]

    # Money Flow Multiplier
    mfm = ((close - low) - (high - close)) / (high - low)
    mfm = mfm.fillna(0)

    # Money Flow Volume
    mfv = mfm * volume

    # Cumulative sum
    ad = mfv.cumsum()
    return ad


def williams_r(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Williams %R indicator.

    Overbought: > -20, Oversold: < -80
    """
    high = df["high"]
    low = df["low"]
    close = df["close"]

    highest_high = high.rolling(window=period).max()
    lowest_low = low.rolling(window=period).min()

    wr = -100 * ((highest_high - close) / (highest_high - lowest_low))
    return wr


def cci(df: pd.DataFrame, period: int = 20) -> pd.Series:
    """Commodity Channel Index.

    > 100 = overbought, < -100 = oversold
    """
    high = df["high"]
    low = df["low"]
    close = df["close"]

    tp = (high + low + close) / 3
    tp_sma = tp.rolling(window=period).mean()
    mean_deviation = tp.rolling(window=period).apply(lambda x: np.abs(x - x.mean()).mean())
    cci_val = (tp - tp_sma) / (0.015 * mean_deviation)
    return cci_val


def volume_ratio(volume: pd.Series, period: int = 20) -> pd.Series:
    """Volume Ratio - today's volume vs average.

    > 1.5 = high volume, < 0.5 = low volume
    """
    avg_vol = volume.rolling(window=period).mean()
    return volume / avg_vol


def price_structure(high: pd.Series, low: pd.Series, lookback: int = 20) -> Dict[str, bool]:
    """Analyze price structure for higher highs / higher lows.

    Returns:
        Dict with:
        - higher_highs: bool (uptrend structure)
        - higher_lows: bool (uptrend structure)
        - lower_highs: bool (downtrend structure)
        - lower_lows: bool (downtrend structure)
    """
    if len(high) < lookback * 2:
        return {
            "higher_highs": False,
            "higher_lows": False,
            "lower_highs": False,
            "lower_lows": False,
        }

    recent_high = high.tail(lookback).max()
    prev_high = high.iloc[-lookback*2:-lookback].max()

    recent_low = low.tail(lookback).min()
    prev_low = low.iloc[-lookback*2:-lookback].min()

    return {
        "higher_highs": recent_high > prev_high,
        "higher_lows": recent_low > prev_low,
        "lower_highs": recent_high < prev_high,
        "lower_lows": recent_low < prev_low,
    }


def support_resistance_strength(df: pd.DataFrame, level: float, lookback: int = 50) -> float:
    """Calculate strength of a support/resistance level based on touch count.

    Returns a score 0-1 where higher = stronger level.
    """
    high = df["high"].tail(lookback)
    low = df["low"].tail(lookback)
    close = df["close"].tail(lookback)

    tolerance = level * 0.01  # 1% tolerance

    # Count touches (price came within tolerance of level)
    touches = 0
    for i in range(len(df)):
        if abs(high.iloc[i] - level) <= tolerance or abs(low.iloc[i] - level) <= tolerance:
            touches += 1

    # Normalize to 0-1 (5+ touches = max strength)
    return min(1.0, touches / 5)


def compute_indicators(df: pd.DataFrame, nifty_df: pd.DataFrame = None) -> pd.DataFrame:
    """Compute all required indicators for a stock.

    Args:
        df: DataFrame with columns: date, open, high, low, close, volume
        nifty_df: NIFTY 50 DataFrame for relative strength calculation

    Returns:
        DataFrame with added indicator columns
    """
    result = df.copy()

    # EMA indicators
    result["ema20"] = ema(result["close"], 20)
    result["ema50"] = ema(result["close"], 50)
    result["ema200"] = ema(result["close"], 200)

    # RSI
    result["rsi14"] = rsi(result["close"], 14)

    # ATR
    result["atr14"] = atr(result, 14)

    # Volume indicators
    result["vol20avg"] = result["volume"].rolling(window=20).mean()
    result["vol_today"] = result["volume"]

    # Swing highs and lows (10-day lookback)
    swing_highs, swing_lows = swing_high_low(result["high"], result["low"], lookback=10)
    result["swing_low_10d"] = swing_lows
    result["swing_high_10d"] = swing_highs

    # 20-day high
    result["high_20d"] = result["high"].rolling(window=20).max()

    # Turnover (price * volume)
    result["turnover"] = result["close"] * result["volume"]
    result["turnover_20d_avg"] = result["turnover"].rolling(window=20).mean()

    # Relative strength vs NIFTY
    if nifty_df is not None and len(nifty_df) > 0:
        stock_returns = result["close"].pct_change()
        index_returns = nifty_df["close"].pct_change()
        result["rs_3m_vs_nifty"] = stock_returns.rolling(window=63).apply(
            lambda x: relative_strength(
                x.reset_index(drop=True),
                index_returns.tail(63).reset_index(drop=True)
            ),
            raw=False
        )
        result["rs_rank"] = stock_returns.rolling(window=63).apply(
            lambda x: relative_strength_rank(
                x.reset_index(drop=True),
                index_returns.tail(63).reset_index(drop=True)
            ),
            raw=False
        )
    else:
        result["rs_3m_vs_nifty"] = 1.0
        result["rs_rank"] = 50.0

    # MACD
    result["macd_line"], result["macd_signal"], result["macd_histogram"] = macd(result["close"])

    # Stochastic RSI
    result["stoch_k"], result["stoch_d"] = stochastic_rsi(result["close"])

    # ADX
    result["adx"] = adx(result)

    # OBV
    result["obv"] = obv(result["close"], result["volume"])

    # Bollinger Bands
    result["bb_upper"], result["bb_middle"], result["bb_lower"] = bollinger_bands(result["close"])
    result["bb_bandwidth"] = bollinger_bandwidth(result["close"])
    result["bb_percent"] = bollinger_percent(result["close"])

    # Historical Volatility
    result["hv_20"] = historical_volatility(result["close"], 20)

    # Squeeze Detection
    result["squeeze_on"], result["squeeze_momentum"] = squeeze_detector(
        result["close"], result["high"], result["low"]
    )

    # Volume indicators
    result["vol_ratio"] = volume_ratio(result["volume"])

    # Accumulation/Distribution
    result["ad_line"] = accumulation_distribution(result)

    # Williams %R
    result["williams_r"] = williams_r(result)

    # CCI
    result["cci"] = cci(result)

    # Price structure
    structure = price_structure(result["high"], result["low"])
    result["higher_highs"] = structure["higher_highs"]
    result["higher_lows"] = structure["higher_lows"]

    # Support levels
    support_levels = find_support_levels(result["low"], result["close"], lookback=20)
    result["nearest_support"] = find_nearest_support(result["close"].iloc[-1], support_levels)

    return result


def find_nearest_resistance(current_price: float, resistance_levels: List[float]) -> float:
    """Find the nearest resistance level above the current price.

    Args:
        current_price: Current stock price
        resistance_levels: List of resistance levels (descending)

    Returns:
        Nearest resistance above current price, or None if none found
    """
    for level in resistance_levels:
        if level > current_price:
            return level
    return None


def find_support_levels(low: pd.Series, close: pd.Series, lookback: int = 20) -> List[float]:
    """Find support levels using recent swing lows.

    Returns a sorted list of support levels (ascending).
    """
    _, swing_lows = swing_high_low(close, low, lookback=5)

    recent_lows = swing_lows.dropna().tail(lookback)
    if recent_lows.empty:
        return []

    levels = recent_lows.values.tolist()

    # Cluster nearby levels (within 1% of each other)
    clustered = []
    for level in sorted(levels):
        if not clustered or abs(level - clustered[-1]) / clustered[-1] > 0.01:
            clustered.append(level)

    return clustered


def find_nearest_support(current_price: float, support_levels: List[float]) -> float:
    """Find the nearest support level below the current price.

    Args:
        current_price: Current stock price
        support_levels: List of support levels (ascending)

    Returns:
        Nearest support below current price, or None if none found
    """
    for level in reversed(support_levels):
        if level < current_price:
            return level
    return None


def detect_candlestick_patterns(df: pd.DataFrame) -> Dict[str, bool]:
    """Detect common candlestick patterns.

    Returns:
        Dict with pattern names as keys and True/False as values
    """
    if len(df) < 3:
        return {}

    open_price = df["open"].iloc[-1]
    high = df["high"].iloc[-1]
    low = df["low"].iloc[-1]
    close = df["close"].iloc[-1]

    prev_open = df["open"].iloc[-2]
    prev_high = df["high"].iloc[-2]
    prev_low = df["low"].iloc[-2]
    prev_close = df["close"].iloc[-2]

    body = close - open_price
    prev_body = prev_close - prev_open
    abs_body = abs(body)
    abs_prev_body = abs(prev_body)

    # Hammer (bullish reversal)
    lower_shadow = min(open_price, close) - low
    upper_shadow = high - max(open_price, close)
    is_hammer = lower_shadow > 2 * abs_body and upper_shadow < abs_body * 0.5

    # Engulfing
    is_bullish_engulfing = (prev_body < 0 and body > 0 and
                           open_price <= prev_close and close >= prev_open)
    is_bearish_engulfing = (prev_body > 0 and body < 0 and
                           open_price >= prev_close and close <= prev_open)

    # Doji (indecision)
    is_doji = abs_body < (high - low) * 0.1

    # Morning/Evening Star (3-candle patterns)
    is_morning_star = False
    is_evening_star = False
    if len(df) >= 3:
        prev2_body = df["close"].iloc[-3] - df["open"].iloc[-3]
        is_morning_star = (prev2_body < 0 and abs_prev_body < abs(abs(prev2_body)) * 0.3 and
                          body > 0 and close > (prev_open + prev2_body) / 2)
        is_evening_star = (prev2_body > 0 and abs_prev_body < abs(prev2_body) * 0.3 and
                          body < 0 and close < (prev_open + prev2_body) / 2)

    return {
        "hammer": is_hammer,
        "bullish_engulfing": is_bullish_engulfing,
        "bearish_engulfing": is_bearish_engulfing,
        "doji": is_doji,
        "morning_star": is_morning_star,
        "evening_star": is_evening_star,
    }
