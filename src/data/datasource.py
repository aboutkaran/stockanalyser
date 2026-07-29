from abc import ABC, abstractmethod
from datetime import date
from typing import Optional
import pandas as pd


class DataSourceError(Exception):
    """Raised when a data source operation fails."""
    pass


class DataSource(ABC):
    """Abstract interface for market data providers."""

    @abstractmethod
    def get_daily_bars(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        """Returns columns: date, open, high, low, close, volume. Sorted ascending.
        Empty DataFrame if no data. Raises DataSourceError on transport failure."""
        pass

    @abstractmethod
    def get_earnings_date(self, symbol: str) -> Optional[date]:
        """Next scheduled results date, or None if unknown."""
        pass
