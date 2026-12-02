import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import app as app_module


class _SyntheticData(unittest.TestCase):
    """Ersetzt die Live-Daten durch einen deterministischen Datensatz."""

    def setUp(self):
        self._original = app_module.PROCESSED_DATA
        index = pd.date_range("2026-01-01", periods=5, freq="D")
        frame = pd.DataFrame(
            {
                "Close": [100.0, 101.0, 102.0, 103.0, 104.0],
                "Signal_SMA_Cross": [1, 1, 1, 1, 1],
                "Signal_RSI": [0, 0, 0, 0, 0],
                "Signal_MACD": [1, 1, 1, 1, 1],
                "Signal_Bollinger": [0, 0, 0, 0, 0],
                "Signal_Combined": [0, 0, 0, 0, 1],
            },
            index=index,
        )
        app_module.PROCESSED_DATA = {"TEST": frame}

    def tearDown(self):
        app_module.PROCESSED_DATA = self._original


class TestDayChange(_SyntheticData):
    def test_positive_change(self):
        change = app_module._day_change(app_module.PROCESSED_DATA["TEST"])
        self.assertAlmostEqual(change, 104 / 103 * 100 - 100, places=6)

    def test_short_history_is_flat(self):
        frame = pd.DataFrame({"Close": [100.0]})
        self.assertEqual(app_module._day_change(frame), 0.0)


class TestSignalsTable(_SyntheticData):
    def test_rows_include_day_change_and_details(self):
        table = app_module.build_signals_table()
        rows = table.children[0].children[1].children
        self.assertEqual(len(rows), 2)
        main_row, detail_row = rows
        texts = [cell.children for cell in main_row.children]
        self.assertIn("+0,97 %", str(texts[2]))
        self.assertIn("KAUFEN", str(texts[3]))
        self.assertIn("Indikatoren anzeigen", str(detail_row.children[0]))

    def test_signal_cell_marks_direction(self):
        buy = str(app_module._signal_cell(1))
        self.assertIn("sig-dot buy", buy)
        self.assertIn("KAUFEN", buy)
        sell = str(app_module._signal_cell(-1))
        self.assertIn("sig-dot sell", sell)


class TestMarketChips(_SyntheticData):
    def test_chip_price_uses_exchange_currency(self):
        chip = app_module.build_market_chips()[0]
        price = chip.children[2].children[0]
        self.assertTrue(price.children.endswith("$"), price.children)
        self.assertTrue(price.children.startswith("104,00"), price.children)

    def test_chip_accessible_name_matches_visible_text(self):
        """Kein aria-label: der sichtbare Text ist der Name, die Aktion ergänzt."""
        chip = app_module.build_market_chips()[0]
        self.assertNotIn("aria-label", chip.to_plotly_json()["props"])
        hidden = chip.children[-1]
        self.assertEqual(hidden.className, "visually-hidden")
        self.assertIn("auswählen", hidden.children)


from backtest import RISK_COLORS, build_plotly_backtest_figure
from strategies import StrategyEngine


class TestStrategyCards(_SyntheticData):
    def setUp(self):
        super().setUp()
        self._engine = app_module.STRATEGY_ENGINE
        app_module.STRATEGY_ENGINE = StrategyEngine(app_module.PROCESSED_DATA)

    def tearDown(self):
        app_module.STRATEGY_ENGINE = self._engine
        super().tearDown()

    def test_cards_show_allocation_bar_and_cash_share(self):
        container, signals = app_module.build_strategy_cards_and_signals(10000)
        cards = container[0].children[1:]
        self.assertEqual(len(cards), 3)
        for card in cards:
            classes = [child.className for child in card.children
                       if getattr(child, "className", None)]
            self.assertIn("alloc-bar", classes)
            self.assertIn("alloc-details", classes)
        balanced = str(cards[1])
        self.assertIn("Cash:", balanced)
        self.assertIn("100 %", balanced)


def _walk(component):
    yield component
    children = getattr(component, "children", None)
    if isinstance(children, (list, tuple)):
        for child in children:
            yield from _walk(child)
    elif children is not None:
        yield from _walk(children)


class TestLayout(unittest.TestCase):
    def test_subnav_anchors_have_targets(self):
        components = list(_walk(app_module.app.layout))
        ids = {c.id for c in components if isinstance(getattr(c, "id", None), str)}
        hrefs = [c.href for c in components
                 if getattr(c, "href", None) and "subnav-link" in (getattr(c, "className", None) or "")]
        self.assertEqual(len(hrefs), 4)
        for href in hrefs:
            self.assertTrue(href.startswith("#"))
            self.assertIn(href[1:], ids)

    def test_primary_flow_comes_before_backtest(self):
        components = list(_walk(app_module.app.layout))
        ids = [c.id for c in components if isinstance(getattr(c, "id", None), str)]
        self.assertLess(ids.index("investieren"), ids.index("backtest"))
        self.assertLess(ids.index("backtest"), ids.index("charts"))

    def test_inputs_are_persisted(self):
        components = {c.id: c for c in _walk(app_module.app.layout)
                      if isinstance(getattr(c, "id", None), str)}
        for input_id in ("investment-amount", "split-years", "backtest-amount",
                         "backtest-years", "ticker-dropdown"):
            self.assertTrue(components[input_id].persistence, input_id)


class TestBacktestFigure(unittest.TestCase):
    def test_figure_uses_design_tokens(self):
        index = pd.date_range("2026-01-31", periods=3, freq="ME")
        monthly = {risk: pd.Series([100.0, 110.0, 120.0], index=index)
                   for risk in RISK_COLORS}
        figure = build_plotly_backtest_figure(
            monthly, monthly["LOW"], contributed=100.0, years=1.0, tickers=["SPY"]
        )
        self.assertEqual(figure.layout.paper_bgcolor, "#111827")
        self.assertEqual(figure.layout.plot_bgcolor, "#0d1526")
        self.assertEqual(RISK_COLORS["LOW"], "#10b981")
        self.assertEqual(RISK_COLORS["HIGH"], "#ef4444")


class TestBacktestExport(unittest.TestCase):
    def test_csv_export_uses_semicolons_and_decimal_comma(self):
        payload = {
            "amount": 200,
            "years": 1,
            "rows": [{
                "Datum": "2026-01-01", "Einzahlungen": 200.0,
                "Konservativ": 201.5, "Ausgewogen": 200.0, "Aggressiv": 202.25,
            }],
        }
        export = app_module.download_backtest_csv(1, payload)
        self.assertIn("Datum;Einzahlungen;Konservativ", export["content"])
        self.assertIn("201,50", export["content"])
        self.assertTrue(export["filename"].endswith(".csv"))

    def test_backtest_results_are_cached(self):
        original = app_module.run_backtest_analysis
        calls = []

        def fake(amount_monthly, years):
            calls.append((amount_monthly, years))
            return {"years": years}

        app_module.run_backtest_analysis = fake
        app_module._BACKTEST_CACHE.clear()
        try:
            first = app_module.cached_backtest(100, 2)
            second = app_module.cached_backtest(100, 2)
        finally:
            app_module.run_backtest_analysis = original
            app_module._BACKTEST_CACHE.clear()
        self.assertIs(first, second)
        self.assertEqual(calls, [(100, 2)])


class TestStatusPill(unittest.TestCase):
    def test_auto_refresh_returns_pill_class_and_chips(self):
        pill, cls, chips, options = app_module.auto_refresh(0, 0)
        self.assertIn("status-pill", cls)
        self.assertIn(cls.split()[-1], ("ok", "loading", "error"))
        self.assertIsInstance(chips, list)
        self.assertIsInstance(options, list)
        self.assertIn("dot", str(pill))


class TestEmptyState(unittest.TestCase):
    def test_charts_show_placeholder_without_data(self):
        original_data = app_module.PROCESSED_DATA
        original_get = app_module.data_manager.get_data
        app_module.data_manager.get_data = lambda: {}
        try:
            figures = app_module.update_charts(None, 0, [])
        finally:
            app_module.data_manager.get_data = original_get
            app_module.PROCESSED_DATA = original_data
        self.assertEqual(len(figures), 3)
        self.assertIn("Lade Marktdaten", figures[0].layout.annotations[0].text)

    def test_strategy_cards_show_placeholder_without_data(self):
        original_data = app_module.PROCESSED_DATA
        original_engine = app_module.STRATEGY_ENGINE
        app_module.PROCESSED_DATA = {}
        app_module.STRATEGY_ENGINE = None
        try:
            cards, signals = app_module.build_strategy_cards_and_signals(10000)
        finally:
            app_module.PROCESSED_DATA = original_data
            app_module.STRATEGY_ENGINE = original_engine
        self.assertIn("Lade Marktdaten", str(cards[0]))


if __name__ == "__main__":
    unittest.main()
