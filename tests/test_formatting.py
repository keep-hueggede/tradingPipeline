import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from formatting import (
    format_currency,
    format_number,
    format_percent,
    interval_label,
    price_symbol,
    relative_time,
    status_view,
)


class TestFormatting(unittest.TestCase):
    def test_format_number_uses_german_separators(self):
        self.assertEqual(format_number(1234.5), "1.234,50")
        self.assertEqual(format_number(-1234.5), "-1.234,50")
        self.assertEqual(format_number(0, 0), "0")

    def test_format_number_signed(self):
        self.assertEqual(format_number(12.5, 1, signed=True), "+12,5")
        self.assertEqual(format_number(-12.5, 1, signed=True), "-12,5")

    def test_format_number_handles_missing_and_invalid_values(self):
        self.assertEqual(format_number(None), "–")
        self.assertEqual(format_number(float("nan")), "–")
        self.assertEqual(format_number("abc"), "–")

    def test_format_currency_appends_symbol(self):
        self.assertEqual(format_currency(1234.5, "$"), "1.234,50 $")
        self.assertEqual(format_currency(10, "€", 0), "10 €")
        self.assertEqual(format_currency(-5, "€", 2, signed=True), "-5,00 €")

    def test_format_percent(self):
        self.assertEqual(format_percent(12.34), "12,3 %")
        self.assertEqual(format_percent(0.5, 2, signed=True), "+0,50 %")

    def test_price_symbol_by_exchange(self):
        self.assertEqual(price_symbol("AAPL"), "$")
        self.assertEqual(price_symbol("SPY"), "$")
        self.assertEqual(price_symbol("SAP.DE"), "€")
        self.assertEqual(price_symbol("sap.de"), "€")

    def test_relative_time(self):
        now = datetime(2026, 12, 1, 12, 0, 0)
        self.assertEqual(relative_time(now - timedelta(seconds=20), now), "gerade eben")
        self.assertEqual(relative_time(now - timedelta(minutes=5), now), "vor 5 Min.")
        self.assertEqual(relative_time(now - timedelta(hours=3), now), "vor 3 Std.")
        self.assertEqual(relative_time(now - timedelta(days=2), now), "vor 2 Tg.")
        self.assertEqual(relative_time(None, now), "–")

    def test_interval_label(self):
        self.assertEqual(interval_label(300), "alle 5 Min.")
        self.assertEqual(interval_label(45), "alle 45 s")

    def test_status_view_ok_loading_and_error(self):
        now = datetime(2026, 12, 1, 12, 0, 0)
        ok = status_view(
            {"last_update_at": now - timedelta(minutes=2), "refresh_interval": 300},
            now=now,
        )
        self.assertEqual(ok["kind"], "ok")
        self.assertIn("vor 2 Min.", ok["text"])

        loading = status_view({"last_update_at": now, "is_loading": True}, now=now)
        self.assertEqual(loading, {"text": "Aktualisiere …", "kind": "loading"})

        error = status_view({"last_error": "keine Daten"}, now=now)
        self.assertEqual(error["kind"], "error")
        self.assertIn("keine Daten", error["text"])

        empty = status_view({}, now=now)
        self.assertEqual(empty["kind"], "error")


if __name__ == "__main__":
    unittest.main()
