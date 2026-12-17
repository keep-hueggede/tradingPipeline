"""Währungsumrechnung in Euro (EUR/USD-Kurs von Yahoo Finance)."""

from __future__ import annotations

from typing import Dict, Optional

import pandas as pd

from formatting import EURO_SUFFIXES

# Yahoo symbol: price of 1 EUR in USD
EURUSD_SYMBOL = "EURUSD=X"


def trading_currency(ticker: str) -> str:
    """Handelswährung eines Tickers: EUR an EU-Börsenplätzen, sonst USD."""
    return "EUR" if str(ticker).upper().endswith(EURO_SUFFIXES) else "USD"


def load_eurusd(period: Optional[str] = None, start: Optional[str] = None) -> Optional[pd.Series]:
    """Tagesschlusskurse EUR/USD (USD je EUR), None bei Fehler."""
    try:
        import yfinance as yf
        hist = yf.Ticker(EURUSD_SYMBOL).history(period=period, start=start, interval="1d")
    except Exception as e:
        print(f"[FX] EUR/USD konnte nicht geladen werden: {e}")
        return None
    if hist is None or hist.empty or "Close" not in hist:
        print("[FX] EUR/USD: keine Daten erhalten")
        return None
    rates = hist["Close"].dropna()
    rates = rates[rates > 0]
    if rates.index.tz is not None:
        rates.index = rates.index.tz_localize(None)
    rates.index = rates.index.normalize()
    rates = rates[~rates.index.duplicated(keep="last")]
    return rates if len(rates) else None


class EurConverter:
    """Rechnet Beträge aus der Handelswährung eines Tickers in Euro um."""

    def __init__(self, eurusd: Optional[pd.Series], dates: Optional[pd.DatetimeIndex] = None):
        self.available = eurusd is not None and len(eurusd) > 0
        self._rates = None
        if self.available:
            rates = eurusd.sort_index()
            if dates is not None:
                # Align to trading days; gaps take the last known rate, leading days the first one
                index = rates.index.union(pd.DatetimeIndex(dates).normalize()).unique()
                rates = rates.reindex(index).ffill().bfill()
            self._rates = rates
            self._cache: Dict[pd.Timestamp, float] = {}

    def rate(self, date=None) -> float:
        """USD je EUR am Stichtag (letzter bekannter Kurs)."""
        if not self.available:
            return 1.0
        if date is None:
            return float(self._rates.iloc[-1])
        key = pd.Timestamp(date).normalize()
        value = self._cache.get(key)
        if value is None:
            value = self._rates.asof(key)
            if pd.isna(value):
                value = self._rates.iloc[0]
            value = float(value)
            self._cache[key] = value
        return value

    def factor(self, ticker: str, date=None) -> float:
        """Multiplikator Handelswährung -> EUR."""
        if trading_currency(ticker) == "EUR" or not self.available:
            return 1.0
        return 1.0 / self.rate(date)

    def to_eur(self, ticker: str, amount: float, date=None) -> float:
        return float(amount) * self.factor(ticker, date)
