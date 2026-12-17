import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fx import EurConverter, trading_currency
from backtest import BacktestSimulator


def _rates():
    # 1 EUR = 1.25 USD in January, 1.0 USD from February on
    idx = pd.to_datetime(["2024-01-02", "2024-01-31", "2024-02-01", "2024-02-29"])
    return pd.Series([1.25, 1.25, 1.0, 1.0], index=idx)


class TestTradingCurrency(unittest.TestCase):
    def test_us_and_eu_tickers(self):
        self.assertEqual(trading_currency("AAPL"), "USD")
        self.assertEqual(trading_currency("SAP.DE"), "EUR")


class TestEurConverter(unittest.TestCase):
    def test_usd_amount_is_divided_by_rate(self):
        fx = EurConverter(_rates())
        self.assertAlmostEqual(fx.to_eur("SPY", 125.0, "2024-01-15"), 100.0)
        self.assertAlmostEqual(fx.to_eur("SPY", 125.0, "2024-02-15"), 125.0)

    def test_latest_rate_without_date(self):
        self.assertAlmostEqual(EurConverter(_rates()).rate(), 1.0)

    def test_eur_ticker_is_unchanged(self):
        self.assertAlmostEqual(EurConverter(_rates()).to_eur("SAP.DE", 50.0, "2024-01-15"), 50.0)

    def test_date_before_first_rate_uses_first_rate(self):
        self.assertAlmostEqual(EurConverter(_rates()).rate("2023-12-01"), 1.25)

    def test_missing_rates_fall_back_to_no_conversion(self):
        fx = EurConverter(None)
        self.assertFalse(fx.available)
        self.assertAlmostEqual(fx.to_eur("SPY", 80.0), 80.0)


class TestBacktestConversion(unittest.TestCase):
    def test_value_follows_exchange_rate(self):
        # Flat USD price: the EUR value must rise when the dollar gets stronger
        idx = pd.bdate_range("2024-01-02", "2024-02-29")
        data = {"SPY": pd.DataFrame({"Close": 100.0, "High": 100.0, "Low": 100.0}, index=idx)}
        sim = BacktestSimulator(data, amount_monthly=100.0, eurusd=_rates())
        jan_end = pd.Timestamp("2024-01-31")
        self.assertAlmostEqual(sim._close_price("SPY", jan_end), 80.0)
        self.assertAlmostEqual(sim._close_price("SPY", idx[-1]), 100.0)


if __name__ == "__main__":
    unittest.main()
