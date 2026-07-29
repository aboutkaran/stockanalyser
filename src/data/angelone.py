import os
import time
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd
import pyotp
from SmartApi import SmartConnect

from src.data.datasource import DataSource, DataSourceError


class AngelOneDataSource(DataSource):
    """Angel One SmartAPI implementation of the DataSource interface."""

    def __init__(
        self,
        api_key: str,
        client_code: str,
        mpin: str,
        totp_secret: str,
    ):
        self.api_key = api_key
        self.client_code = client_code
        self.mpin = mpin
        self.totp_secret = totp_secret
        self.smart_api = SmartConnect(api_key)
        self._authenticated = False

    def authenticate(self, max_retries: int = 3) -> None:
        """Authenticate with Angel One, retrying on TOTP boundary issues."""
        for attempt in range(max_retries):
            try:
                totp = pyotp.TOTP(self.totp_secret).now()
                data = self.smart_api.generateSession(self.client_code, self.mpin, totp)

                if data.get("status") == False:
                    raise DataSourceError(f"Authentication failed: {data}")

                self._authenticated = True
                return
            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(2)
                    continue
                raise DataSourceError(f"Authentication failed after {max_retries} retries: {e}")

    def _ensure_authenticated(self) -> None:
        """Ensure we have a valid session."""
        if not self._authenticated:
            self.authenticate()

    def get_daily_bars(self, symbol: str, start: date, end: date, symbol_token: str = None) -> pd.DataFrame:
        """Fetch daily bars for a symbol from Angel One.

        Args:
            symbol: Trading symbol (e.g., 'TATAMOTORS')
            start: Start date
            end: End date
            symbol_token: Angel One symbol token (optional, will be looked up if not provided)

        Returns:
            DataFrame with columns: date, open, high, low, close, volume
        """
        self._ensure_authenticated()

        try:
            fromdate = start.strftime("%Y-%m-%d 09:15")
            todate = end.strftime("%Y-%m-%d 15:30")

            params = {
                "exchange": "NSE",
                "symboltoken": str(symbol_token) if symbol_token else "",
                "interval": "ONE_DAY",
                "fromdate": fromdate,
                "todate": todate,
            }

            response = self.smart_api.getCandleData(params)

            if not response or not response.get("status"):
                raise DataSourceError(f"Failed to fetch data for {symbol}: {response}")

            data = response.get("data", [])
            if not data:
                return pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume"])

            df = pd.DataFrame(data, columns=["date", "open", "high", "low", "close", "volume"])
            df["date"] = pd.to_datetime(df["date"]).dt.date
            df = df.sort_values("date").reset_index(drop=True)

            return df

        except Exception as e:
            if isinstance(e, DataSourceError):
                raise
            raise DataSourceError(f"Error fetching data for {symbol}: {e}")

    def get_earnings_date(self, symbol: str) -> Optional[date]:
        """Get next earnings date for a symbol.

        Note: This is a placeholder implementation. In production, you would
        integrate with an earnings calendar API or scrape from NSE.
        """
        # TODO: Implement earnings date lookup
        # This could use:
        # 1. NSE corporate announcements API
        # 2. Third-party earnings calendar
        # 3. Manual CSV of upcoming earnings
        return None
