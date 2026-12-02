import unittest
import os
import sys
import time

# Standard Pfad hinzufügen
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from data_manager import DataManager
import app as app_module
from app import (
    run_dashboard_backtest,
    update_split,
    update_strategies,
    update_charts,
    select_ticker_from_overview,
    build_fundamentals,
)


def wait_for_app_data(timeout=120):
    """Wartet auf den asynchronen Datenload der App."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if app_module.data_manager.get_data():
            return
        time.sleep(0.5)
    raise RuntimeError("Marktdaten wurden nicht rechtzeitig geladen")


class TestUIPersistence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data_manager = DataManager()
        cls.data_manager.load_initial()
        wait_for_app_data()

    def test_data_manager_persistence(self):
        """Prüft, ob der DataManager Daten dauerhaft vorhält und bereitstellt."""
        data = self.data_manager.get_data()
        self.assertIsNotNone(data)
        self.assertIn("SPY", data)
        self.assertIn("AAPL", data)
        self.assertFalse(data["SPY"].empty)

        status = self.data_manager.get_status()
        self.assertIn("last_update", status)
        self.assertEqual(status["refresh_interval"], 300)
        self.assertIn("last_error", status)
        self.assertIsNone(status["last_error"])
        self.assertIsNotNone(status["last_update_at"])

    def test_backtest_callback_persistence(self):
        """Prüft, ob der Backtest-Callback bei Benutzereingabe Ergebnisse korrekt berechnet."""
        output, payload = run_dashboard_backtest(n_clicks=1, amount=250, years=3)
        self.assertIsNotNone(output)
        # Überprüfe Struktur des Rückgabe-Layouts
        self.assertEqual(len(output.children), 4)
        self.assertEqual(payload["amount"], 250)
        self.assertGreater(len(payload["rows"]), 0)

    def test_strategy_and_signals_callback(self):
        """Prüft, ob Strategieallokationen und Signaltabelle konsistent erzeugt werden."""
        strats, sigs = update_strategies(n_clicks=1, n_intervals=0, amount=15000)
        self.assertIsNotNone(strats)
        self.assertIsNotNone(sigs)
        self.assertEqual(len(strats), 1)

    def test_strategies_refresh_on_interval_without_button(self):
        """Auto-Refresh aktualisiert Strategien und Signale auch ohne Klick."""
        strats, sigs = update_strategies(n_clicks=0, n_intervals=3, amount=5000)
        self.assertIsNotNone(strats)
        self.assertIsNotNone(sigs)

    def test_split_callback(self):
        """Prüft, ob der Glidepath-Split für verschiedene Jahre berechnet wird."""
        bars_20 = update_split(20)
        self.assertEqual(len(bars_20), 3)

        bars_5 = update_split(5)
        self.assertEqual(len(bars_5), 3)

    def test_charts_high_contrast_theme(self):
        """Prüft, ob Plotly Charts mit dem neuen High-Contrast Thema erzeugt werden."""
        fig_price, fig_rsi, fig_macd = update_charts("AAPL", n_intervals=0)
        self.assertIsNotNone(fig_price)
        self.assertIsNotNone(fig_rsi)
        self.assertIsNotNone(fig_macd)

        # Prüfe Farbschema
        self.assertEqual(fig_price.layout.paper_bgcolor, "#111827")
        self.assertEqual(fig_price.layout.plot_bgcolor, "#0d1526")
        self.assertEqual(fig_rsi.layout.paper_bgcolor, "#111827")

    def test_chart_overlays_can_be_hidden(self):
        """Die Overlay-Schalter entfernen SMAs, Bollinger und Signale."""
        fig_plain, _, _ = update_charts("AAPL", n_intervals=0, overlays=[])
        fig_full, _, _ = update_charts("AAPL", n_intervals=0,
                                       overlays=["sma", "bb", "signals"])
        self.assertEqual(len(fig_plain.data), 1)
        self.assertGreater(len(fig_full.data), len(fig_plain.data))

    def test_fundamentals_rendering(self):
        """Prüft das Rendering der Fundamentaldaten."""
        fund_div = build_fundamentals("MSFT")
        self.assertIsNotNone(fund_div)
        self.assertGreater(len(fund_div.children), 0)

    def test_fundamentals_are_grouped(self):
        """Kennzahlen erscheinen in vier thematischen Gruppen statt einer Liste."""
        fund_div = build_fundamentals("MSFT")
        titles = [group.children[0].children for group in fund_div.children]
        self.assertEqual(titles, ["Profil", "Bewertung", "Profitabilität",
                                  "Risiko & Liquidität"])
        total_rows = sum(len(group.children) - 1 for group in fund_div.children)
        self.assertEqual(total_rows, 18)

    def test_robots_txt_disallows_crawlers(self):
        """Die private App liefert eine gültige robots.txt aus."""
        client = app_module.app.server.test_client()
        response = client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Disallow: /", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
