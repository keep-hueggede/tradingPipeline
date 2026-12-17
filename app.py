import csv
import io
import json
import os
import sys

import dash
from dash import dcc, html, dash_table, callback_context, no_update
from dash.dependencies import Input, Output, State, ALL
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd

from config import config, get_ticker_label, get_company_name
from fundamentals import get_fundamentals
from data_loader import DataLoader
from indicators import TechnicalIndicators
from signals import SignalGenerator
from strategies import StrategyEngine
from data_manager import DataManager
from fx import trading_currency
from backtest import run_backtest_analysis, RISK_ORDER, RISK_NAMES, RISK_COLORS
from formatting import (format_currency, format_number, format_percent,
                        price_symbol, status_view)


# Assets auch im gebündelten PyInstaller-Build auffindbar machen
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")

app = dash.Dash(
    __name__,
    title="Thaddäus Trader",
    assets_folder=ASSETS_DIR,
    suppress_callback_exceptions=True,
)

# Logo & Favicons liegen in assets/ (siehe assets/logo.svg als Quelle).
# Bewusst ohne {%favicon%}: Dash liefert dort immer sein eigenes Standard-Icon
# aus und würde das App-Logo im Browser-Tab überschreiben.
app.index_string = """<!DOCTYPE html>
<html lang="de">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="description" content="Thaddäus Trader – Marktanalyse, Investmentstrategien und Backtest-Simulation">
    <meta name="color-scheme" content="dark">
    <meta name="theme-color" content="#060a12">
    {%metas%}
    <title>Thaddäus Trader</title>
    <link rel="icon" href="__FAVICON_ICO__">
    <link rel="icon" type="image/svg+xml" href="__FAVICON_SVG__" sizes="any">
    <link rel="apple-touch-icon" href="__APPLE_TOUCH_ICON__">
    {%css%}
</head>
<body>
    {%app_entry%}
    {%config%}
    {%scripts%}
    {%renderer%}
</body>
</html>"""
app.index_string = (
    app.index_string
    .replace("__FAVICON_ICO__", app.get_asset_url("favicon.ico"))
    .replace("__FAVICON_SVG__", app.get_asset_url("logo.svg"))
    .replace("__APPLE_TOUCH_ICON__", app.get_asset_url("apple-touch-icon.png"))
)


# Shared legal pages for all rwx-dev.de sites
LEGAL_URL = "https://me.rwx-dev.de/"

# Rubriken-Farben (semantisch, deckungsgleich mit Style-Tokens v3)
COLOR_LOW = "#10b981"      # konservativ / kaufen
COLOR_MEDIUM = "#f59e0b"   # ausgewogen / halten
COLOR_HIGH = "#ef4444"     # aggressiv / verkaufen (Linien, Punkte)
COLOR_HIGH_TEXT = "#f87171"  # Rot für Text (besserer Kontrast auf dunklem Grund)
RISK_COLORS_LOCAL = {"LOW": COLOR_LOW, "MEDIUM": COLOR_MEDIUM, "HIGH": COLOR_HIGH}
SIGNAL_MAP = {1: ("buy", "KAUFEN"), (-1): ("sell", "VERKAUFEN"), 0: ("hold", "HALTEN")}
SIGNAL_DETAILS = (
    ("SMA_Cross", "SMA-Cross"),
    ("RSI", "RSI"),
    ("MACD", "MACD"),
    ("Bollinger", "Bollinger"),
)


# Globale Daten laden (asynchron, damit die Seite sofort ausgeliefert wird)
data_manager = DataManager()
data_manager.start_background_refresh()
PROCESSED_DATA = data_manager.get_data()
STRATEGY_ENGINE = data_manager.get_strategy_engine()


# ---------------------------------------------------------------------------
# Helfer
# ---------------------------------------------------------------------------
def build_market_chips():
    """Markt-Übersicht: Klickbare Ticker-Kacheln mit Kurs, Tagesänderung und Signal."""
    chips = []
    for ticker, df in PROCESSED_DATA.items():
        close = df["Close"].iloc[-1]
        change = 0.0
        if len(df["Close"]) > 1:
            prev = df["Close"].iloc[-2]
            change = (close / prev - 1) * 100 if prev else 0.0
        sig_val = SignalGenerator(df).get_latest_signal().get("Combined", 0)
        dot_cls, label = SIGNAL_MAP.get(sig_val, ("hold", "HALTEN"))
        chips.append(html.Button(
            id={"type": "overview-chip", "index": ticker},
            n_clicks=0,
            className="ticker-chip",
            children=[
                html.Div(style={"display": "flex", "alignItems": "center",
                                "gap": "6px", "justifyContent": "space-between"}, children=[
                    html.Span(ticker, className="cc-ticker"),
                    html.Span("", className="sig-dot " + dot_cls + " cc-signal", title=label),
                ]),
                html.Div(get_company_name(ticker), className="cc-name"),
                html.Div(className="cc-price-line", children=[
                    html.Span(className="cc-price",
                              children=format_currency(close, price_symbol(ticker))),
                    html.Span(
                        format_percent(change, 2, signed=True),
                        className="cc-change " + ("up" if change > 0 else ("down" if change < 0 else "flat")),
                    ),
                ]),
                html.Div(label, className="cc-signal-label",
                         style={"color": {"buy": COLOR_LOW, "sell": COLOR_HIGH, "hold": COLOR_MEDIUM}[dot_cls]}),
                # Für Screenreader: sichtbarer Text bleibt der Name, die Aktion wird ergänzt.
                html.Span(" auswählen", className="visually-hidden"),
            ],
        ))
    return chips


def _signal_cell(value, with_label=True):
    """Rendert ein Signal als farbigen Punkt (optional mit Text)."""
    dot_cls, label = SIGNAL_MAP.get(value, ("hold", "HALTEN"))
    color = {"buy": COLOR_LOW, "sell": COLOR_HIGH, "hold": COLOR_MEDIUM}[dot_cls]
    children = [html.Span(className="sig-dot " + dot_cls)]
    if with_label:
        children.append(html.Span(label, style={"fontWeight": "600", "color": color}))
    return html.Span(className="sig-cell", children=children)


def _day_change(df):
    """Tagesänderung in Prozent (0.0 bei zu kurzer Historie)."""
    if len(df["Close"]) < 2:
        return 0.0
    previous = df["Close"].iloc[-2]
    return (df["Close"].iloc[-1] / previous - 1) * 100 if previous else 0.0


def _price_cell(ticker, price):
    """Kurs in Handelswährung, bei Fremdwährung mit Euro-Gegenwert darunter."""
    text = format_currency(price, price_symbol(ticker))
    fx = data_manager.get_fx()
    if trading_currency(ticker) == "EUR" or not fx.available:
        return text
    return [text, html.Div(f"≈ {format_currency(fx.to_eur(ticker, price))}", className="sub")]


def build_signals_table():
    """Aktuelle Signale aller Ticker inkl. Tagesänderung und Indikator-Details."""
    rows = []
    for ticker, df in PROCESSED_DATA.items():
        latest = SignalGenerator(df).get_latest_signal()
        change = _day_change(df)
        change_cls = "up" if change > 0 else ("down" if change < 0 else "flat")
        details = []
        for key, label in SIGNAL_DETAILS:
            details.append(html.Div(className="signal-detail", children=[
                html.Span(label, className="signal-detail-key"),
                _signal_cell(latest.get(key, 0)),
            ]))
        rows.append(html.Tr([
            html.Td([
                html.Span(ticker, style={"fontWeight": "600"}),
                html.Div(get_company_name(ticker), className="sub"),
            ]),
            html.Td(_price_cell(ticker, latest.get("Price", 0)), className="num"),
            html.Td(html.Span(format_percent(change, 2, signed=True),
                              className="cc-change " + change_cls),
                    className="num"),
            html.Td(_signal_cell(latest.get("Combined", 0)), className="num"),
        ]))
        rows.append(html.Tr(className="signal-detail-row", children=[
            html.Td(colSpan=4, children=[html.Details(children=[
                html.Summary("Indikatoren anzeigen"),
                html.Div(className="signal-details", children=details),
            ])]),
        ]))
    return html.Div(className="table-scroll", children=[html.Table(
        className="doc-table",
        children=[
            html.Thead(html.Tr([
                html.Th("Ticker", scope="col"), html.Th("Kurs", className="num", scope="col"),
                html.Th("Tag", className="num", scope="col"),
                html.Th("Signal", className="num", scope="col"),
            ])),
            html.Tbody(rows),
        ],
    )])


FUNDAMENTAL_GROUPS = (
    ("profil", "Profil"),
    ("bewertung", "Bewertung"),
    ("profit", "Profitabilität"),
    ("risiko", "Risiko & Liquidität"),
)


def build_fundamentals(ticker):
    """Kennzahlen-Karte für einen Ticker, gruppiert nach Themen."""
    if not ticker:
        ticker = list(PROCESSED_DATA.keys())[0] if PROCESSED_DATA else "SPY"
    rows = get_fundamentals(ticker, symbol=price_symbol(ticker))
    grouped = {key: [] for key, _ in FUNDAMENTAL_GROUPS}
    for row in rows:
        items = grouped.setdefault(row.get("group", "profil"), [])
        is_head = row["label"] in ("Unternehmen", "Branche", "Industrie")
        items.append(html.Div(className="fund-row", children=[
            html.Span(row["label"], className="fund-key"),
            html.Span(row["value"], className="fund-val" + (" fund-name" if is_head else "")),
        ]))

    columns = []
    for key, title in FUNDAMENTAL_GROUPS:
        if not grouped.get(key):
            continue
        columns.append(html.Div(className="fund-group", children=[
            html.H4(title, className="fund-group-title"),
            *grouped[key],
        ]))
    return html.Div(className="fundamentals", children=columns)


ALLOC_COLORS = ["#00d4ff", "#38bdf8", "#818cf8", "#c084fc", "#f59e0b",
                "#10b981", "#ef4444", "#94a3b8"]


def _allocation_children(strat, amount):
    """Allokationsbalken plus Investiert-/Cash-Zusammenfassung einer Strategie."""
    positions = sorted(((t, v) for t, v in strat.allocations.items() if v > 0),
                       key=lambda item: item[1], reverse=True)
    invested = sum(v for _, v in positions)
    cash = max(0.0, amount - invested)
    segments = []
    for index, (ticker, value) in enumerate(positions):
        pct = value / amount * 100 if amount else 0
        segments.append(html.Div(
            className="alloc-seg",
            title=f"{ticker}: {format_currency(value)} ({format_percent(pct)})",
            style={"width": f"{pct}%", "background": ALLOC_COLORS[index % len(ALLOC_COLORS)]},
        ))
    if cash > 0.005:
        segments.append(html.Div(
            className="alloc-seg alloc-cash",
            title=f"Cash: {format_currency(cash)}",
            style={"width": f"{cash / amount * 100 if amount else 0}%"},
        ))

    summary = html.Div(className="alloc-summary", children=[
        html.Span(children=[
            html.Span("Investiert: ", className="alloc-key"),
            html.Span(format_currency(invested), className="alloc-val"),
        ]),
        html.Span(children=[
            html.Span("Cash: ", className="alloc-key"),
            html.Span(f"{format_currency(cash)} ({format_percent(cash / amount * 100 if amount else 0, 0)})",
                      className="alloc-val"),
        ]),
    ])
    return summary, html.Div(className="alloc-bar", children=segments)


def build_strategy_cards_and_signals(amount=10000):
    """Erzeugt die initialen Strategie-Karten und Signal-Tabelle für einen Betrag."""
    if not amount or amount < 100:
        amount = 10000

    if STRATEGY_ENGINE is None or not PROCESSED_DATA:
        return [html.Div(className="empty-state", children=[
            html.Div("Lade Marktdaten …", style={"fontWeight": "600"}),
            html.Div("Strategien erscheinen, sobald die Kurse geladen sind.",
                     className="hint"),
        ])], build_signals_table()

    strategies = STRATEGY_ENGINE.get_all_strategies(amount)
    fx = data_manager.get_fx()
    strategy_cards = []
    for strat in strategies:
        color = RISK_COLORS_LOCAL[strat.risk_level]
        alloc_rows = []
        for ticker, value in sorted(strat.allocations.items(), key=lambda x: x[1], reverse=True):
            if value > 0:
                price_eur = fx.to_eur(ticker, PROCESSED_DATA[ticker]["Close"].iloc[-1])
                shares = value / price_eur if price_eur else 0.0
                alloc_rows.append(html.Tr([
                    html.Td([
                        html.Span(ticker, style={"fontWeight": "700"}),
                        html.Div(get_company_name(ticker), className="sub"),
                    ]),
                    html.Td(format_currency(value), className="num"),
                    html.Td(format_percent(value / amount * 100), className="num"),
                    html.Td(f"{format_number(shares)} Stk.", className="num"),
                ]))
        summary, bar = _allocation_children(strat, amount)

        card = html.Div(className="strategy-card", style={"borderLeft": f"4px solid {color}"},
                        children=[
                            html.Div(className="strategy-card-head", children=[
                                html.H4(strat.name, style={"color": color}),
                                html.Span(strat.risk_level, className="risk-chip",
                                          style={"backgroundColor": color,
                                                 "color": "#030712"}),
                            ]),
                            html.P(strat.description, style={
                                "color": "#e2e8f0", "fontSize": "13px", "margin": "0 0 10px"}),
                            html.Div(style={
                                "display": "flex", "gap": "20px", "marginBottom": "8px",
                                "fontSize": "13px"}, children=[
                                html.Span(children=[
                                    html.Span("Volatilität: ", style={"color": "#94a3b8"}),
                                    html.Span(format_percent(strat.expected_volatility * 100),
                                              style={"color": "#f8fafc", "fontWeight": "700"}),
                                ]),
                                html.Span(children=[
                                    html.Span("Erwartete Rendite: ", style={"color": "#94a3b8"}),
                                    html.Span(strat.potential_return,
                                              style={"color": "#f8fafc", "fontWeight": "700"}),
                                ]),
                            ]),
                            summary,
                            bar,
                            html.Details(className="alloc-details", children=[
                                html.Summary("Positionen anzeigen"),
                                html.Div(className="table-scroll", children=[
                                    html.Table(className="doc-table", children=[
                                        html.Thead(html.Tr([
                                            html.Th("Ticker", scope="col"),
                                            html.Th("Betrag", className="num", scope="col"),
                                            html.Th("Anteil", className="num", scope="col"),
                                            html.Th("Stück", className="num", scope="col"),
                                        ])),
                                        html.Tbody(alloc_rows or [html.Tr(html.Td(
                                            "Keine Positionen – Kapital bleibt in Cash.",
                                            colSpan=4))]),
                                    ]),
                                ]),
                            ]),
                        ])
        strategy_cards.append(card)

    header = html.H3("Investmentstrategien", className="card-title",
                     style={"margin": "0 0 6px"})
    signals_table = build_signals_table()
    return [html.Div(style={"display": "flex", "flexDirection": "column"}, children=[header] + strategy_cards)], signals_table


def chart_font():
    return {"family": "Inter, system-ui, sans-serif", "color": "#f8fafc"}


def empty_figure(message="Lade Marktdaten …"):
    """Platzhalterdiagramm, solange noch keine Kurse geladen sind."""
    figure = go.Figure()
    figure.update_layout(
        template="plotly_dark",
        paper_bgcolor="#111827",
        plot_bgcolor="#0d1526",
        xaxis={"visible": False},
        yaxis={"visible": False},
        margin={"l": 20, "r": 20, "t": 20, "b": 20},
        annotations=[{"text": message, "showarrow": False,
                      "font": {"color": "#94a3b8", "size": 14}}],
    )
    return figure


def triggered_id():
    """ID des auslösenden Components; außerhalb eines Callbacks None."""
    try:
        return callback_context.triggered_id
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
app.layout = html.Div(children=[

    html.A("Zum Inhalt springen", href="#main-content", className="skip-link"),

    dcc.Interval(
        id="auto-refresh-interval",
        interval=config.refresh_interval_seconds * 1000,
        n_intervals=0,
    ),
    dcc.Store(id="backtest-store"),
    dcc.Download(id="backtest-download"),

    # Header
    html.Header(className="app-header", children=[
        html.Div(className="brand", children=[
            html.Div(className="brand-mark", children="TT"),
            html.Div(className="brand-text", children=[
                html.H1("Thaddäus Trader"),
                html.P("Marktanalyse · Investmentstrategien · Backtest"),
            ]),
        ]),
        html.Div(className="header-actions", children=[
            html.Button("Aktualisieren", id="refresh-btn", n_clicks=0,
                        className="btn btn-ghost", title="Marktdaten jetzt neu laden"),
            html.Div(id="status-bar", className="status-pill", role="status",
                     **{"aria-live": "polite"}, children="Verbinde…"),
        ]),
    ]),

    html.Nav(className="subnav", **{"aria-label": "Bereiche"}, children=[
        html.Div(className="subnav-inner", children=[
            html.A("Übersicht", href="#uebersicht", className="subnav-link"),
            html.A("Investieren", href="#investieren", className="subnav-link"),
            html.A("Backtest", href="#backtest", className="subnav-link"),
            html.A("Charts", href="#charts", className="subnav-link"),
        ]),
    ]),

    html.Main(id="main-content", className="container", children=[
        # ---------------- Marktübersicht ----------------
        html.Section(id="uebersicht", className="anchor-section", children=[
            html.Div(className="section-head", children=[
                html.H2("Marktübersicht"),
                html.P("Klicke auf einen Titel, um dessen Charts zu laden."),
            ]),
            html.Div(id="market-overview", className="overview", children=build_market_chips()),
        ]),

        # ---------------- Investieren ----------------
        html.Section(id="investieren", className="anchor-section", children=[
            html.Div(className="section-head", children=[
                html.H2("Investieren"),
                html.P("Betrag festlegen, Strategie prüfen und Anlagehorizont einstellen."),
            ]),
            html.Div(className="main-grid", children=[
                html.Div(className="col", children=[
                    html.Section(className="card", children=[
                        html.H3("Investmentbetrag", className="card-title"),
                        html.P("Wähle, wie viel Kapital heute investiert werden soll.",
                               className="card-sub"),
                        html.Div(className="form-row", children=[
                            html.Div(className="grow", children=[
                                html.Div(className="field", children=[
                                    html.Label("Betrag (EUR)", htmlFor="investment-amount"),
                                    dcc.Input(
                                        id="investment-amount", type="number",
                                        value=10000, min=100, step=100,
                                        className="dash-input",
                                        inputMode="numeric",
                                        persistence=True, persistence_type="local",
                                    ),
                                ]),
                            ]),
                            html.Button("Berechnen", id="calculate-btn", n_clicks=0,
                                        className="btn",
                                        style={"width": "150px", "marginBottom": "12px"}),
                        ]),
                        html.P("Mindestbetrag 100 EUR · Stückzahlen zum aktuellen EUR/USD-Kurs",
                               className="hint"),
                    ]),

                    html.Section(className="card", children=[
                        html.H3("Glidepath-Split", className="card-title"),
                        html.P("Je weiter das Anlageziel entfernt ist, desto aggressiver wird "
                               "aufgeteilt.", className="card-sub"),
                        html.Div(className="field", children=[
                            html.Label("Jahre bis zum Ziel"),
                            html.Div(className="slider-wrap", children=[
                                dcc.Slider(
                                    id="split-years", min=0, max=40, step=1, value=20,
                                    marks={i: str(i) for i in range(0, 41, 5)},
                                    tooltip={"placement": "bottom", "always_visible": True},
                                    persistence=True, persistence_type="local",
                                ),
                            ]),
                        ]),
                        html.Div(id="split-output", className="split-bars"),
                    ]),
                ]),

                html.Div(className="col", children=[
                    html.Section(className="card", children=[
                        html.H3("Aktuelle Signale", className="card-title"),
                        html.P("Kombination aus SMA-Cross, RSI, MACD und Bollinger-Bändern. "
                               "Kurse in Handelswährung, bei US-Werten mit Euro-Gegenwert.",
                               className="card-sub"),
                        html.Div(id="signals-table", children=build_signals_table()),
                    ]),
                ]),
            ]),

            html.Section(id="strategies-output", className="col",
                         style={"gap": "12px", "marginTop": "24px"},
                         children=build_strategy_cards_and_signals(10000)[0]),
        ]),

        # ---------------- Backtest ----------------
        html.Section(id="backtest", className="anchor-section", children=[
            html.Section(className="card backtest-panel", children=[
                html.H3("Backtest", className="card-title"),
                html.P("Wie hätte sich dein Portfolio mit monatlichen Einzahlungen entwickelt? "
                       "(Modell: Cash-Zins, Flatgebühr, Spread, Dividenden, Steuer, Wechselkurs)",
                       className="card-sub"),
                html.Div(className="form-row", children=[
                    html.Div(className="grow", children=[
                        html.Div(className="field", children=[
                            html.Label("Monatlicher Betrag (EUR)", htmlFor="backtest-amount"),
                            dcc.Input(id="backtest-amount", type="number",
                                      value=200, min=10, step=10,
                                      className="dash-input", inputMode="numeric",
                                      persistence=True, persistence_type="local"),
                        ]),
                    ]),
                    html.Div(className="grow", children=[
                        html.Div(className="field", children=[
                            html.Label("Zeitraum", htmlFor="backtest-years"),
                            dcc.Dropdown(
                                id="backtest-years",
                                options=[
                                    {"label": "1 Jahr", "value": 1},
                                    {"label": "2 Jahre", "value": 2},
                                    {"label": "3 Jahre", "value": 3},
                                    {"label": "5 Jahre", "value": 5},
                                    {"label": "10 Jahre", "value": 10},
                                ],
                                value=5, clearable=False,
                                className="dash-dropdown",
                                persistence=True, persistence_type="local",
                            ),
                        ]),
                    ]),
                    dcc.Loading(
                        type="dot", color="#00d4ff", className="btn-loading",
                        children=[html.Button("Backtest starten", id="backtest-btn",
                                              n_clicks=0, className="btn",
                                              style={"width": "170px"})],
                    ),                ]),
                dcc.Loading(
                    id="loading-backtest", type="circle", color="#00d4ff",
                    delay_show=200,
                    children=[html.Div(id="backtest-output", className="empty-state compact",
                                       children=[
                                           html.Div("Noch kein Backtest ausgeführt.",
                                                    style={"fontWeight": "600"}),
                                           html.Div("Betrag und Zeitraum wählen, dann "
                                                    "„Backtest starten“.",
                                                    className="hint"),
                                       ])],
                ),
                html.Details(className="assumptions", children=[
                    html.Summary("Modellannahmen"),
                    html.Div(className="assumption-grid", children=[
                        html.Span([html.Span("Ordergebühr: ", className="assumption-key"),
                                   html.Span(f"{format_currency(config.order_fee)} pro Kauf")]),
                        html.Span([html.Span("Spread: ", className="assumption-key"),
                                   html.Span(format_percent(config.spread_pct * 100, 2))]),
                        html.Span([html.Span("Cash-Zins: ", className="assumption-key"),
                                   html.Span(f"{format_percent(config.cash_interest_rate * 100, 2)} p.a.")]),
                        html.Span([html.Span("Abgeltungssteuer: ", className="assumption-key"),
                                   html.Span(format_percent(config.tax_rate * 100, 3))]),
                        html.Span([html.Span("Einzahlung: ", className="assumption-key"),
                                   html.Span("monatlich, Dividenden werden reinvestiert")]),
                        html.Span([html.Span("Währung: ", className="assumption-key"),
                                   html.Span("US-Kurse zum EUR/USD-Tageskurs umgerechnet")]),
                    ]),
                ]),
            ]),
        ]),

        # ---------------- Charts ----------------
        html.Section(id="charts", className="anchor-section", children=[
            html.Div(className="section-head", children=[
                html.H2("Charts"),
                html.P("Technische Analyse des gewählten Titels."),
            ]),

            html.Section(className="card", children=[
                html.Div(className="chart-toolbar", children=[
                    html.Div(children=[
                        html.H3("Kursverlauf", className="card-title"),
                        html.P("Die Diagramme werden live aktualisiert.",
                               className="card-sub"),
                        dcc.Checklist(
                            id="price-overlays",
                            options=[
                                {"label": "SMA", "value": "sma"},
                                {"label": "Bollinger", "value": "bb"},
                                {"label": "Signale", "value": "signals"},
                            ],
                            value=["sma", "bb", "signals"],
                            className="overlay-toggles",
                            persistence=True, persistence_type="local",
                        ),
                    ]),
                    dcc.Dropdown(
                        id="ticker-dropdown",
                        options=[{"label": get_ticker_label(t), "value": t}
                                 for t in PROCESSED_DATA.keys()],
                        value=next(iter(PROCESSED_DATA), None),
                        clearable=False,
                        className="dash-dropdown",
                        persistence=True, persistence_type="local",
                    ),
                ]),
                dcc.Loading(
                    id="loading-price", type="circle", color="#00d4ff",
                    delay_show=250,
                    children=[dcc.Graph(id="price-chart", config={"scrollZoom": True})],
                ),
            ]),

            html.Div(className="main-grid chart-grid", style={"gridTemplateColumns":
                                                              "repeat(auto-fit, minmax(320px, 1fr))"},
                     children=[
                html.Div(className="card", children=[
                    dcc.Loading(id="loading-rsi", type="dot",
                                color="#00d4ff", delay_show=250,
                                children=[dcc.Graph(id="rsi-chart")]),
                ]),
                html.Div(className="card", children=[
                    dcc.Loading(id="loading-macd", type="dot",
                                color="#00d4ff", delay_show=250,
                                children=[dcc.Graph(id="macd-chart")]),
                ]),
            ]),

            html.Div(className="card", children=[
                html.H3("Kennzahlen", className="card-title"),
                html.P("Fundamentaldaten (kostenlose yfinance-Quelle, keine Keys).",
                       className="card-sub"),
                dcc.Loading(
                    id="loading-fundamentals", type="dot", color="#00d4ff",
                    delay_show=150,
                    children=[html.Div(
                        id="fundamentals-output",
                        className="fundamentals",
                        children=build_fundamentals(list(PROCESSED_DATA.keys())[0]
                                                    if PROCESSED_DATA else "SPY"),
                    )],
                ),
            ]),
        ]),
    ]),

    html.Footer(className="app-footer", children=[
        html.Span("© Thaddäus Trader – reine technische Analyse, keine Anlageberatung"),
        html.Span(f"Daten-Refresh alle {config.refresh_interval_seconds}s"),
        html.Span(className="footer-links", children=[
            html.A("Impressum", href=LEGAL_URL + "impressum.html"),
            " · ",
            html.A("Datenschutz", href=LEGAL_URL + "datenschutz.html"),
        ]),
    ]),
])


# ---------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------
@app.callback(
    Output("status-bar", "children"),
    Output("status-bar", "className"),
    Output("market-overview", "children"),
    Output("ticker-dropdown", "options"),
    Input("auto-refresh-interval", "n_intervals"),
    Input("refresh-btn", "n_clicks"),
)
def auto_refresh(n_intervals, refresh_clicks):
    """Aktualisiert Daten im Hintergrund, Status-Pill und Marktübersicht."""
    global PROCESSED_DATA, STRATEGY_ENGINE

    if triggered_id() == "refresh-btn" or n_intervals > 0:
        data_manager.refresh()

    PROCESSED_DATA = data_manager.get_data()
    STRATEGY_ENGINE = data_manager.get_strategy_engine()

    status = data_manager.get_status()
    view = status_view(status)
    pill = html.Span(children=[
        html.Span("", className="dot"),
        html.Span(view["text"]),
        html.Span(f" ({status['last_update']})", className="status-absolute"),
    ])
    options = [{"label": get_ticker_label(t), "value": t} for t in PROCESSED_DATA]
    return pill, "status-pill " + view["kind"], build_market_chips(), options


@app.callback(
    Output("ticker-dropdown", "value"),
    Input({"type": "overview-chip", "index": ALL}, "n_clicks"),
    Input("auto-refresh-interval", "n_intervals"),
)
def select_ticker_from_overview(n_clicks, n_intervals):
    """Ermöglicht den Wechsel des Tickers per Klick auf die Marktübersicht."""
    ctx = callback_context
    if not ctx.triggered:
        return no_update
    prop = ctx.triggered[0]["prop_id"]
    if "overview-chip" not in prop:
        return no_update
    try:
        payload = json.loads(prop.split(".n_clicks")[0])
        return payload.get("index")
    except (ValueError, AttributeError):
        return no_update


_BACKTEST_CACHE = {}
BACKTEST_CACHE_SIZE = 8


def cached_backtest(amount, years):
    """Backtest-Ergebnis je (Betrag, Zeitraum) wiederverwenden."""
    key = (round(float(amount), 2), int(years))
    if key not in _BACKTEST_CACHE:
        if len(_BACKTEST_CACHE) >= BACKTEST_CACHE_SIZE:
            _BACKTEST_CACHE.pop(next(iter(_BACKTEST_CACHE)))
        _BACKTEST_CACHE[key] = run_backtest_analysis(amount_monthly=amount, years=years)
    return _BACKTEST_CACHE[key]


def backtest_store_payload(amount, result):
    """Serialisierbare Monatsdaten für den CSV-Export."""
    rows = []
    report = result["monthly_df"]
    for _, row in report.iterrows():
        datum = row["Datum"]
        rows.append({
            "Datum": datum.strftime("%Y-%m-%d") if hasattr(datum, "strftime") else str(datum),
            "Einzahlungen": float(row["Einzahlungen_kumuliert"]),
            "Konservativ": float(row["Konservativ"]),
            "Ausgewogen": float(row["Ausgewogen"]),
            "Aggressiv": float(row["Aggressiv"]),
        })
    return {"amount": float(amount), "years": float(result["years"]), "rows": rows}


@app.callback(
    Output("backtest-output", "children"),
    Output("backtest-store", "data"),
    Input("backtest-btn", "n_clicks"),
    State("backtest-amount", "value"),
    State("backtest-years", "value"),
)
def run_dashboard_backtest(n_clicks, amount, years):
    """Führt den Backtest über das Webinterface aus."""
    if n_clicks == 0:
        return html.Div(className="empty-state compact", children=[
            html.Div("Noch kein Backtest ausgeführt.", style={"fontWeight": "600"}),
            html.Div("Betrag und Zeitraum wählen, dann „Backtest starten“.",
                     className="hint"),
        ]), no_update

    if not amount or amount < 10:
        amount = 200
    if not years:
        years = 5

    try:
        result = cached_backtest(amount, years)
    except Exception as e:
        return html.Div(className="empty-state", style={"borderColor": COLOR_HIGH}, children=[
            html.Div("Backtest fehlgeschlagen", style={"fontWeight": "600", "color": COLOR_HIGH}),
            html.Div(str(e)),
        ]), no_update

    stats = result["stats"]
    df_report = result["monthly_df"]

    stat_cards = []
    for risk in RISK_ORDER:
        s = stats[risk]
        color = RISK_COLORS_LOCAL.get(risk, RISK_COLORS.get(risk, "#00d4ff"))
        rows = [
            ("Endstand", format_currency(s["final"]), "#f8fafc"),
            ("Gewinn", format_currency(s["growth"], signed=True), COLOR_LOW),
            ("Gesamtrendite", format_percent(s["total_return"], 1, signed=True), "#f8fafc"),
            ("p.a. (CAGR)", format_percent(s["cagr"], 2, signed=True), "#f8fafc"),
            ("Max. Drawdown", format_percent(s["max_drawdown"] * 100), COLOR_HIGH_TEXT),
            ("Sortino", format_number(s["sortino"]), "#f8fafc"),
            ("Steuern (26,4 %)", format_currency(s["tax"]), "#e2e8f0"),
        ]
        stat_cards.append(html.Div(className="stat-card",
                                   style={"borderLeft": f"4px solid {color}"}, children=[
            html.H4(s["name"], style={"color": color}),
            html.Div([html.Div([html.Span(k, className="key"),
                                html.Span(v, className="val", style={"color": c})],
                               className="stat-row")
                      for k, v, c in rows]),
        ]))

    table = dash_table.DataTable(
        data=df_report.to_dict("records"),
        columns=[
            {"name": "Datum", "id": "Datum"},
            {"name": "Einzahlungen", "id": "Einzahlungen_kumuliert",
             "type": "numeric", "format": {"specifier": ",.0f"}},
            {"name": "Konservativ", "id": "Konservativ",
             "type": "numeric", "format": {"specifier": ",.2f"}},
            {"name": "Ausgewogen", "id": "Ausgewogen",
             "type": "numeric", "format": {"specifier": ",.2f"}},
            {"name": "Aggressiv", "id": "Aggressiv",
             "type": "numeric", "format": {"specifier": ",.2f"}},
        ],
        page_size=12,
        style_table={"overflowX": "auto"},
        style_header={
            "backgroundColor": "#121d33", "color": "#f8fafc",
            "fontWeight": "700", "border": "1px solid #26354d",
        },
        style_cell={
            "backgroundColor": "#111827", "color": "#f8fafc",
            "border": "1px solid #1c2a42", "textAlign": "right",
            "fontFamily": "'SF Mono', Consolas, monospace", "fontSize": "13px",
        },
        style_cell_conditional=[{"if": {"column_id": "Datum"}, "textAlign": "left"}],
        style_data_conditional=[
            {"if": {"row_index": "odd"}, "backgroundColor": "#162032"},
            {"if": {"column_id": "Konservativ"}, "color": COLOR_LOW, "fontWeight": "700"},
            {"if": {"column_id": "Ausgewogen"}, "color": COLOR_MEDIUM, "fontWeight": "700"},
            {"if": {"column_id": "Aggressiv"}, "color": COLOR_HIGH_TEXT, "fontWeight": "700"},
        ],
    )

    return html.Div(style={"display": "flex", "flexDirection": "column", "gap": "20px"}, children=[
        html.Div(className="meta-row", children=[
            html.Span("Betrag: "),
            html.Span(f"{format_currency(amount)} monatlich", style={"color": "#f8fafc", "fontWeight": "700"}),
            html.Span("|", style={"opacity": "0.4"}),
            html.Span("Zeitraum: "),
            html.Span(f"{format_number(result['years'], 1)} Jahre", style={"color": "#f8fafc", "fontWeight": "700"}),
            html.Span("|", style={"opacity": "0.4"}),
            html.Span("Einzahlungen gesamt: "),
            html.Span(format_currency(result["total_contributed"]), style={"color": "#f8fafc", "fontWeight": "700"}),
            html.Button("CSV exportieren", id="backtest-download-btn", n_clicks=0,
                        className="btn btn-ghost", style={"marginLeft": "auto"}),
        ]),
        html.Div(className="stat-grid", children=stat_cards),
        dcc.Graph(id="backtest-graph", figure=result["figure"], config={"scrollZoom": False}),
        html.Div(children=[
            html.H4("Monatsweise Kontostände", className="card-title"),
            table,
        ]),
    ]), backtest_store_payload(amount, result)


@app.callback(
    Output("backtest-download", "data"),
    Input("backtest-download-btn", "n_clicks"),
    State("backtest-store", "data"),
    prevent_initial_call=True,
)
def download_backtest_csv(n_clicks, payload):
    """Exportiert die monatlichen Kontostände als CSV (Excel-freundlich)."""
    if not n_clicks or not payload:
        return no_update
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(["Datum", "Einzahlungen", "Konservativ", "Ausgewogen", "Aggressiv"])
    for row in payload.get("rows", []):
        writer.writerow([
            row["Datum"],
            f"{row['Einzahlungen']:.2f}".replace(".", ","),
            f"{row['Konservativ']:.2f}".replace(".", ","),
            f"{row['Ausgewogen']:.2f}".replace(".", ","),
            f"{row['Aggressiv']:.2f}".replace(".", ","),
        ])
    filename = (f"backtest_{int(payload.get('amount', 0))}eur_"
                f"{int(round(payload.get('years', 0)))}jahre.csv")
    return dict(content=buffer.getvalue(), filename=filename)


@app.callback(
    Output("split-output", "children"),
    Input("split-years", "value"),
)
def update_split(years_to_goal):
    """Berechnet den Glidepath-Split und zeigt die Verteilung an."""
    from strategies import recommend_split_glidepath
    split = recommend_split_glidepath(years_to_goal if years_to_goal is not None else 20)
    colors = {"Konservativ": COLOR_LOW, "Ausgewogen": COLOR_MEDIUM, "Aggressiv": COLOR_HIGH}
    bars = []
    for name in ("Konservativ", "Ausgewogen", "Aggressiv"):
        pct = split[name] * 100
        bars.append(html.Div(className="split-bar", children=[
            html.Div(className="rb-head", children=[
                html.Span(name),
                html.Span(format_percent(pct), style={"color": colors[name]}),
            ]),
            html.Div(className="rb-track", children=[
                html.Div(className="rb-fill", style={"width": f"{pct}%",
                                                     "backgroundColor": colors[name]}),
            ]),
        ]))
    return bars


@app.callback(
    Output("strategies-output", "children"),
    Output("signals-table", "children"),
    Input("calculate-btn", "n_clicks"),
    Input("auto-refresh-interval", "n_intervals"),
    State("investment-amount", "value"),
)
def update_strategies(n_clicks, n_intervals, amount):
    """Aktualisiert die Strategie- und Signal-Anzeige (Button und Auto-Refresh)."""
    global PROCESSED_DATA, STRATEGY_ENGINE

    PROCESSED_DATA = data_manager.get_data()
    STRATEGY_ENGINE = data_manager.get_strategy_engine()

    return build_strategy_cards_and_signals(amount)


@app.callback(
    Output("price-chart", "figure"),
    Output("rsi-chart", "figure"),
    Output("macd-chart", "figure"),
    Input("ticker-dropdown", "value"),
    Input("auto-refresh-interval", "n_intervals"),
    Input("price-overlays", "value"),
)
def update_charts(ticker, n_intervals, overlays=None):
    """Aktualisiert die Charts für den ausgewählten Ticker."""
    global PROCESSED_DATA

    PROCESSED_DATA = data_manager.get_data()

    if not PROCESSED_DATA:
        return empty_figure(), empty_figure(), empty_figure()

    if not ticker or ticker not in PROCESSED_DATA:
        ticker = list(PROCESSED_DATA.keys())[0]

    if overlays is None:
        overlays = ["sma", "bb", "signals"]

    df = PROCESSED_DATA[ticker]
    symbol = price_symbol(ticker)
    font = chart_font()
    paper = "#111827"
    plot_bg = "#0d1526"
    grid_col = "#1e2d45"
    hover_bg = "#182642"
    hover_border = "#384d70"

    # ----- Preisdiagramm (Overlays zuschaltbar) -----
    fig_price = make_subplots(specs=[[{"secondary_y": False}]])
    fig_price.add_trace(go.Scatter(
        x=df.index, y=df["Close"], name="Close",
        line={"color": "#00d4ff", "width": 2.2},
        hovertemplate=f"%{{y:,.2f}} {symbol}<extra></extra>",
    ))
    if "sma" in overlays:
        fig_price.add_trace(go.Scatter(
            x=df.index, y=df["SMA_Short"], name=f"SMA {config.sma_short}",
            line={"color": COLOR_MEDIUM, "width": 1.5, "dash": "dot"},
            hovertemplate=f"%{{y:,.2f}} {symbol}<extra></extra>",
        ))
        fig_price.add_trace(go.Scatter(
            x=df.index, y=df["SMA_Long"], name=f"SMA {config.sma_long}",
            line={"color": COLOR_HIGH, "width": 1.5, "dash": "dot"},
            hovertemplate=f"%{{y:,.2f}} {symbol}<extra></extra>",
        ))
    if "bb" in overlays:
        fig_price.add_trace(go.Scatter(
            x=df.index, y=df["BB_Upper"], name="BB Upper",
            line={"color": "#384d70", "width": 1}, showlegend=False
        ))
        fig_price.add_trace(go.Scatter(
            x=df.index, y=df["BB_Lower"], name="BB Lower",
            line={"color": "#384d70", "width": 1}, showlegend=False,
            fill="tonexty", fillcolor="rgba(56, 77, 112, 0.2)",
        ))

    if "signals" in overlays:
        buy = df[df["Signal_Combined"] == 1]
        sell = df[df["Signal_Combined"] == -1]
        if not buy.empty:
            fig_price.add_trace(go.Scatter(
                x=buy.index, y=buy["Close"], mode="markers", name="Kaufen",
                marker={"symbol": "triangle-up", "size": 13, "color": COLOR_LOW},
                hovertemplate=f"%{{y:,.2f}} {symbol} · Signal Kaufen<extra></extra>",
            ))
        if not sell.empty:
            fig_price.add_trace(go.Scatter(
                x=sell.index, y=sell["Close"], mode="markers", name="Verkaufen",
                marker={"symbol": "triangle-down", "size": 13, "color": COLOR_HIGH},
                hovertemplate=f"%{{y:,.2f}} {symbol} · Signal Verkaufen<extra></extra>",
            ))

    fig_price.update_layout(
        title=dict(
            text=f"{get_ticker_label(ticker)} – Preisentwicklung",
            font=dict(family="Inter, system-ui, sans-serif", size=15, color="#f8fafc"),
            x=0.04, y=0.99, xanchor="left", yanchor="top",
        ),
        template="plotly_dark", font=font,
        paper_bgcolor=paper, plot_bgcolor=plot_bg,
        height=440, margin={"l": 48, "r": 16, "t": 74, "b": 40},
        hovermode="x unified",
        hoverlabel={"bgcolor": hover_bg, "bordercolor": hover_border,
                    "font": {"color": "#f8fafc"}},
        legend={"orientation": "h", "y": 1.0, "x": 0.04, "xanchor": "left",
                "yanchor": "bottom", "bgcolor": "rgba(0,0,0,0)",
                "font": {"color": "#e2e8f0"}},
        xaxis={"gridcolor": grid_col, "rangeslider": {"visible": True}},
        yaxis={"gridcolor": grid_col, "title": f"Preis ({symbol})"},
    )
    fig_price.update_xaxes(showspikes=True, spikecolor="#384d70", spikethickness=1)

    # ----- RSI -----
    fig_rsi = go.Figure()
    fig_rsi.add_trace(go.Scatter(
        x=df.index, y=df["RSI"], name="RSI", line={"color": "#a5b4fc", "width": 2},
        hovertemplate="RSI %{y:.1f}<extra></extra>",
    ))
    fig_rsi.add_hrect(y0=30, y1=70, fillcolor="rgba(165, 180, 252, 0.08)",
                      line_width=0)
    fig_rsi.add_hline(y=70, line_dash="dash", line_color=COLOR_HIGH,
                      annotation_text="Überkauft",
                      annotation_font_color=COLOR_HIGH)
    fig_rsi.add_hline(y=30, line_dash="dash", line_color=COLOR_LOW,
                      annotation_text="Überverkauft",
                      annotation_font_color=COLOR_LOW)
    fig_rsi.update_layout(
        title=dict(
            text="RSI (Relative Strength Index)",
            font=dict(family="Inter, system-ui, sans-serif", size=14, color="#f8fafc"),
            x=0.04, y=0.99, xanchor="left", yanchor="top",
        ),
        template="plotly_dark", font=font,
        paper_bgcolor=paper, plot_bgcolor=plot_bg,
        height=280, margin={"l": 48, "r": 16, "t": 38, "b": 30},
        hovermode="x unified",
        hoverlabel={"bgcolor": hover_bg, "bordercolor": hover_border,
                    "font": {"color": "#f8fafc"}},
        xaxis={"gridcolor": grid_col}, yaxis={"gridcolor": grid_col, "range": [0, 100]},
        showlegend=False,
    )

    # ----- MACD -----
    fig_macd = go.Figure()
    fig_macd.add_trace(go.Bar(
        x=df.index, y=df["MACD_Histogram"], name="Histogram",
        marker_color="rgba(0, 212, 255, 0.35)",
    ))
    fig_macd.add_trace(go.Scatter(
        x=df.index, y=df["MACD"], name="MACD", line={"color": "#00d4ff", "width": 1.8},
        hovertemplate="%{y:.3f}<extra></extra>",
    ))
    fig_macd.add_trace(go.Scatter(
        x=df.index, y=df["MACD_Signal"], name="Signal",
        line={"color": COLOR_MEDIUM, "width": 1.4},
    ))
    fig_macd.add_hline(y=0, line_color="#384d70", line_dash="dot")
    fig_macd.update_layout(
        title=dict(
            text="MACD",
            font=dict(family="Inter, system-ui, sans-serif", size=14, color="#f8fafc"),
            x=0.04, y=0.99, xanchor="left", yanchor="top",
        ),
        template="plotly_dark", font=font,
        paper_bgcolor=paper, plot_bgcolor=plot_bg,
        height=280, margin={"l": 48, "r": 16, "t": 68, "b": 30},
        hovermode="x unified",
        hoverlabel={"bgcolor": hover_bg, "bordercolor": hover_border,
                    "font": {"color": "#f8fafc"}},
        legend={"orientation": "h", "y": 1.0, "x": 0.04, "xanchor": "left",
                "yanchor": "bottom", "bgcolor": "rgba(0,0,0,0)",
                "font": {"color": "#e2e8f0"}},
        xaxis={"gridcolor": grid_col}, yaxis={"gridcolor": grid_col},
    )

    return fig_price, fig_rsi, fig_macd


@app.callback(
    Output("fundamentals-output", "children"),
    Input("ticker-dropdown", "value"),
)
def update_fundamentals(ticker):
    """Aktualisiert die Kennzahlen-Karte für den ausgewählten Ticker."""
    if not ticker:
        ticker = list(PROCESSED_DATA.keys())[0] if PROCESSED_DATA else "SPY"
    return build_fundamentals(ticker)


@app.server.route("/api/health")
def health():
    """Liveness check for the update script and monitoring."""
    status = data_manager.get_status()
    return {"status": "ok", "tickers": status["num_tickers"],
            "last_update": status["last_update"]}


@app.server.route("/robots.txt")
def robots():
    """Private Anwendung: Suchmaschinen sollen nichts indexieren."""
    return "User-agent: *\nDisallow: /\n", 200, {"Content-Type": "text/plain"}


def create_app():
    """Erstellt und gibt die Dash-App zurück."""
    return app


def run_server(host: str = None, port: int = None):
    """Startet den Webserver mit Host/Port aus Konfiguration."""
    host = host or config.host
    port = port or config.port

    print("\n" + "=" * 60)
    print(f"Webserver startet auf http://{host}:{port}")
    print(f"Im lokalen Netzwerk erreichbar (z.B. http://<IP>:{port})")
    print(f"Auto-Update Intervall: {config.refresh_interval_seconds}s")
    print("=" * 60 + "\n")

    # Production WSGI server; one process so the background refresh runs once
    from waitress import serve
    serve(app.server, host=host, port=port, threads=8, ident=None)


if __name__ == "__main__":
    run_server()