import dash
from dash import dcc, html, dash_table, callback_context
from dash.dependencies import Input, Output, State
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
import os
from config import config, get_ticker_label, get_company_name
from data_loader import DataLoader
from indicators import TechnicalIndicators
from signals import SignalGenerator
from strategies import StrategyEngine
from data_manager import DataManager
from backtest import run_backtest_analysis, RISK_ORDER, RISK_NAMES, RISK_COLORS


app = dash.Dash(__name__, title="Trading Pipeline - Marktanalyse")

# CSS Styling
STYLE_CARD = {
    "backgroundColor": "#1e1e1e",
    "borderRadius": "10px",
    "padding": "20px",
    "margin": "10px",
    "color": "#ffffff",
    "boxShadow": "0 4px 6px rgba(0, 0, 0, 0.3)"
}

STYLE_INPUT = {
    "backgroundColor": "#2d2d2d",
    "color": "#ffffff",
    "border": "1px solid #444",
    "borderRadius": "5px",
    "padding": "10px",
    "width": "100%"
}

STYLE_BUTTON = {
    "backgroundColor": "#0d6efd",
    "color": "#ffffff",
    "border": "none",
    "borderRadius": "5px",
    "padding": "12px 24px",
    "cursor": "pointer",
    "fontWeight": "bold",
    "width": "100%"
}


# Globale Daten laden
data_manager = DataManager()
data_manager.load_initial()
data_manager.start_background_refresh()
PROCESSED_DATA = data_manager.get_data()
STRATEGY_ENGINE = data_manager.get_strategy_engine()


app.layout = html.Div(style={"backgroundColor": "#121212", "minHeight": "100vh", "fontFamily": "Arial"}, children=[
    
    # Header
    html.Div(style={"backgroundColor": "#1a1a2e", "padding": "20px 40px", "textAlign": "center"}, children=[
        html.H1("Trading Pipeline", style={"color": "#00d4ff", "margin": "0", "fontSize": "2.5em"}),
        html.P("Marktanalyse & Investmentstrategien", style={"color": "#888", "margin": "5px 0 0 0"}),
        html.Div(id="status-bar", style={"color": "#4caf50", "marginTop": "10px", "fontSize": "0.9em"})
    ]),

    # Auto-Update Intervall (Client-seitig, ruft Refresh-API auf)
    dcc.Interval(
        id="auto-refresh-interval",
        interval=config.refresh_interval_seconds * 1000,
        n_intervals=0
    ),
    
    # Hauptinhalt
    html.Div(style={"display": "flex", "flexWrap": "wrap", "padding": "20px"}, children=[
        
        # Linke Spalte - Input & Strategien
        html.Div(style={"flex": "1", "minWidth": "400px"}, children=[
            
            # Investment Input Card
            html.Div(style=STYLE_CARD, children=[
                html.H3("Investmentbetrag", style={"color": "#00d4ff", "marginTop": "0"}),
                html.Div(style={"display": "flex", "gap": "10px", "alignItems": "center"}, children=[
                    dcc.Input(
                        id="investment-amount",
                        type="number",
                        value=10000,
                        min=100,
                        step=100,
                        style=STYLE_INPUT
                    ),
                    html.Button(
                        "Berechnen",
                        id="calculate-btn",
                        n_clicks=0,
                        style=STYLE_BUTTON
                    )
                ]),
                html.P("Min. 100 EUR", style={"color": "#666", "fontSize": "0.85em", "marginTop": "10px"})
            ]),
            
            # Backtest Input Card
            html.Div(style=STYLE_CARD, children=[
                html.H3("Backtest (historische Simulation)", style={"color": "#00d4ff", "marginTop": "0"}),
                html.P("Wie hätte sich dein Portfolio mit monatlichen Einzahlungen entwickelt?",
                       style={"color": "#aaa", "fontSize": "0.9em", "margin": "0 0 15px 0"}),
                html.Div(style={"display": "flex", "gap": "10px", "alignItems": "flex-end"}, children=[
                    html.Div(style={"flex": "1"}, children=[
                        html.Label("Monatlicher Betrag (EUR)", style={"color": "#888", "fontSize": "0.85em"}),
                        dcc.Input(
                            id="backtest-amount",
                            type="number",
                            value=200,
                            min=10,
                            step=10,
                            style=STYLE_INPUT
                        )
                    ]),
                    html.Div(style={"flex": "1"}, children=[
                        html.Label("Zeitraum (Jahre)", style={"color": "#888", "fontSize": "0.85em"}),
                        dcc.Dropdown(
                            id="backtest-years",
                            options=[
                                {"label": "1 Jahr", "value": 1},
                                {"label": "2 Jahre", "value": 2},
                                {"label": "3 Jahre", "value": 3},
                                {"label": "5 Jahre", "value": 5},
                                {"label": "10 Jahre", "value": 10}
                            ],
                            value=5,
                            clearable=False,
                            style={"backgroundColor": "#2d2d2d", "color": "#000"}
                        )
                    ]),
                    html.Button(
                        "Backtest starten",
                        id="backtest-btn",
                        n_clicks=0,
                        style={**STYLE_BUTTON, "width": "160px", "minWidth": "130px"}
                    )
                ])
            ]),
            
            # Langfristiger Split (Glidepath)
            html.Div(style=STYLE_CARD, children=[
                html.H3("Langfristiger Split (Glidepath)", style={"color": "#00d4ff", "marginTop": "0"}),
                html.P("Wie verteile ich mein Kapital langfristig auf die drei Strategien? "
                       "Je weiter das Ziel entfernt ist, desto aggressiver.",
                       style={"color": "#aaa", "fontSize": "0.9em", "margin": "0 0 15px 0"}),
                html.Div(children=[
                    html.Label("Jahre bis zum Ziel", style={"color": "#888", "fontSize": "0.85em"}),
                    dcc.Slider(
                        id="split-years",
                        min=0,
                        max=40,
                        step=1,
                        value=20,
                        marks={i: str(i) for i in range(0, 41, 5)},
                        tooltip={"placement": "bottom", "always_visible": True}
                    )
                ]),
                html.Div(id="split-output", style={"marginTop": "15px"})
            ]),
            
            # Strategie-Ausgabe
            html.Div(id="strategies-output", style=STYLE_CARD),
            
            # Signal-Übersicht
            html.Div(style=STYLE_CARD, children=[
                html.H3("Aktuelle Signale", style={"color": "#00d4ff", "marginTop": "0"}),
                html.Div(id="signals-table")
            ])
        ]),
        
        # Rechte Spalte - Charts
        html.Div(style={"flex": "2", "minWidth": "600px"}, children=[
            
            # Ticker Auswahl
            html.Div(style=STYLE_CARD, children=[
                html.H3("Charts", style={"color": "#00d4ff", "marginTop": "0"}),
                dcc.Dropdown(
                    id="ticker-dropdown",
                    options=[{"label": get_ticker_label(t), "value": t} for t in PROCESSED_DATA.keys()],
                    value=list(PROCESSED_DATA.keys())[0],
                    style={"backgroundColor": "#2d2d2d", "color": "#000"}
                )
            ]),
            
            # Preisdiagramm
            html.Div(style=STYLE_CARD, children=[
                dcc.Graph(id="price-chart")
            ]),
            
            # Indikatoren
            html.Div(style={"display": "flex", "flexWrap": "wrap"}, children=[
                html.Div(style={**STYLE_CARD, "flex": "1", "minWidth": "300px"}, children=[
                    dcc.Graph(id="rsi-chart")
                ]),
                html.Div(style={**STYLE_CARD, "flex": "1", "minWidth": "300px"}, children=[
                    dcc.Graph(id="macd-chart")
                ])
            ])
        ])
    ]),
    
    # Backtest-Ergebnis (Vollbreite)
    html.Div(id="backtest-output", style={"padding": "0 30px 30px 30px"}, children=[
        html.Div(style=STYLE_CARD, children=[
            html.H3("Backtest-Ergebnis", style={"color": "#00d4ff", "marginTop": "0"}),
            html.P("Noch kein Backtest ausgeführt. Betrag und Zeitraum oben eingeben und auf "
                   "\"Backtest starten\" klicken. Die erste Berechnung lädt historische Daten "
                   "und kann einige Sekunden dauern.",
                   style={"color": "#888"})
        ])
    ])
])


@app.callback(
    Output("status-bar", "children"),
    Input("auto-refresh-interval", "n_intervals")
)
def auto_refresh(n_intervals):
    """Aktualisiert die Daten im Hintergrund und zeigt den Status an"""
    global PROCESSED_DATA, STRATEGY_ENGINE
    
    # Wiederholte Aktualisierung im Intervall
    if n_intervals > 0:
        data_manager.refresh()
    
    # Aktuelle Daten abrufen
    PROCESSED_DATA = data_manager.get_data()
    STRATEGY_ENGINE = data_manager.get_strategy_engine()
    
    status = data_manager.get_status()
    icon = "🟢" if not status["is_loading"] else "🔄"
    return html.Span(
        f"{icon} Letzte Aktualisierung: {status['last_update']} "
        f"| Interval: {status['refresh_interval']}s",
        style={"fontSize": "0.9em"}
    )


@app.callback(
    Output("backtest-output", "children"),
    Input("backtest-btn", "n_clicks"),
    State("backtest-amount", "value"),
    State("backtest-years", "value")
)
def run_dashboard_backtest(n_clicks, amount, years):
    """Führt den Backtest über das Webinterface aus"""
    if n_clicks == 0:
        return html.Div(style=STYLE_CARD, children=[
            html.H3("Backtest-Ergebnis", style={"color": "#00d4ff", "marginTop": "0"}),
            html.P("Noch kein Backtest ausgeführt. Betrag und Zeitraum oben eingeben und auf "
                   "\"Backtest starten\" klicken. Die erste Berechnung lädt historische Daten "
                   "und kann einige Sekunden dauern.",
                   style={"color": "#888"})
        ])
    
    if not amount or amount < 10:
        amount = 200
    if not years:
        years = 5
    
    try:
        result = run_backtest_analysis(amount_monthly=amount, years=years)
    except Exception as e:
        return html.Div(style=STYLE_CARD, children=[
            html.H3("Backtest-Ergebnis", style={"color": "#dc3545", "marginTop": "0"}),
            html.P(f"Fehler beim Backtest: {e}", style={"color": "#ff6b6b"})
        ])
    
    stats = result["stats"]
    df_report = result["monthly_df"]
    
    # Statistik-Karten je Strategie
    stat_cards = []
    for risk in RISK_ORDER:
        s = stats[risk]
        stat_cards.append(html.Div(style={
            "flex": "1",
            "minWidth": "220px",
            "border": f"1px solid {RISK_COLORS[risk]}",
            "borderRadius": "8px",
            "padding": "12px",
            "backgroundColor": "#252525"
        }, children=[
            html.H4(s["name"], style={"color": RISK_COLORS[risk], "margin": "0 0 8px 0", "fontSize": "1em"}),
            html.Div([
                html.Span("Endstand: ", style={"color": "#888"}),
                html.Span(f"€{s['final']:,.2f}", style={"color": "#fff", "fontWeight": "bold"})
            ], style={"marginBottom": "4px"}),
            html.Div([
                html.Span("Gewinn: ", style={"color": "#888"}),
                html.Span(f"€{s['growth']:+,.2f}", style={"color": "#4caf50", "fontWeight": "bold"})
            ], style={"marginBottom": "4px"}),
            html.Div([
                html.Span("Gesamtrendite: ", style={"color": "#888"}),
                html.Span(f"{s['total_return']:+.1f}%", style={"color": "#fff", "fontWeight": "bold"})
            ], style={"marginBottom": "4px"}),
            html.Div([
                html.Span("p.a. (CAGR): ", style={"color": "#888"}),
                html.Span(f"{s['cagr']:+.2f}%", style={"color": "#fff", "fontWeight": "bold"})
            ], style={"marginBottom": "4px"}),
            html.Div([
                html.Span("Max. Drawdown: ", style={"color": "#888"}),
                html.Span(f"{s['max_drawdown'] * 100:.1f}%", style={"color": "#ff6b6b", "fontWeight": "bold"})
            ], style={"marginBottom": "4px"}),
            html.Div([
                html.Span("Sortino: ", style={"color": "#888"}),
                html.Span(f"{s['sortino']:.2f}", style={"color": "#fff", "fontWeight": "bold"})
            ], style={"marginBottom": "4px"}),
            html.Div([
                html.Span("nach Steuern", style={"color": "#666", "fontSize": "0.8em"})
            ])
        ]))
    
    # Monatstabelle
    table = dash_table.DataTable(
        data=df_report.to_dict("records"),
        columns=[
            {"name": "Datum", "id": "Datum"},
            {"name": "Einzahlungen", "id": "Einzahlungen_kumuliert"},
            {"name": "Konservativ", "id": "Konservativ"},
            {"name": "Ausgewogen", "id": "Ausgewogen"},
            {"name": "Aggressiv", "id": "Aggressiv"},
        ],
        style_header={
            "backgroundColor": "#2d2d2d",
            "color": "#00d4ff",
            "fontWeight": "bold",
            "border": "1px solid #444"
        },
        style_cell={
            "backgroundColor": "#1e1e1e",
            "color": "#fff",
            "border": "1px solid #333",
            "textAlign": "right"
        },
        style_cell_conditional=[{"if": {"column_id": "Datum"}, "textAlign": "left"}],
        page_size=12,
        style_table={"overflowX": "auto"}
    )
    
    return html.Div(children=[
        html.Div(style=STYLE_CARD, children=[
            html.H3("Backtest-Ergebnis", style={"color": "#00d4ff", "marginTop": "0"}),
            html.Div(style={"display": "flex", "gap": "12px", "marginBottom": "5px"}, children=[
                html.Span(f"Betrag: €{amount:,.2f} monatlich", style={"color": "#888"}),
                html.Span(f"Zeitraum: {result['years']:.1f} Jahre", style={"color": "#888"}),
                html.Span(f"Einzahlungen gesamt: €{result['total_contributed']:,.2f}",
                          style={"color": "#888"})
            ]),
            html.Div(style={"display": "flex", "flexWrap": "wrap", "gap": "12px", "marginTop": "10px"},
                     children=stat_cards)
        ]),
        html.Div(style=STYLE_CARD, children=[
            dcc.Graph(id="backtest-graph", figure=result["figure"])
        ]),
        html.Div(style=STYLE_CARD, children=[
            html.H4("Monatsweise Kontostände", style={"color": "#00d4ff", "marginTop": "0"}),
            table
        ])
    ])


@app.callback(
    Output("split-output", "children"),
    Input("split-years", "value")
)
def update_split(years_to_goal):
    """Berechnet den Glidepath-Split und zeigt die Verteilung an."""
    from strategies import recommend_split_glidepath
    split = recommend_split_glidepath(years_to_goal if years_to_goal is not None else 20)
    colors = {"Konservativ": "#28a745", "Ausgewogen": "#ffc107", "Aggressiv": "#dc3545"}
    bars = []
    for name in ("Konservativ", "Ausgewogen", "Aggressiv"):
        pct = split[name] * 100
        bars.append(html.Div(style={"marginBottom": "10px"}, children=[
            html.Div(style={"display": "flex", "justifyContent": "space-between"},
                     children=[html.Span(name, style={"color": "#aaa"}),
                               html.Span(f"{pct:.1f}%", style={"color": colors[name], "fontWeight": "bold"})]),
            html.Div(style={"height": "8px", "backgroundColor": "#2d2d2d", "borderRadius": "4px"},
                     children=[
                         html.Div(style={"height": "8px", "width": f"{pct}%",
                                         "backgroundColor": colors[name], "borderRadius": "4px"})
                     ])
        ]))
    return html.Div(bars)


@app.callback(
    Output("strategies-output", "children"),
    Output("signals-table", "children"),
    Input("calculate-btn", "n_clicks"),
    State("investment-amount", "value")
)
def update_strategies(n_clicks, amount):
    """Aktualisiert die Strategie-Anzeige"""
    global PROCESSED_DATA, STRATEGY_ENGINE
    
    if not amount or amount < 100:
        amount = 10000
    
    strategies = STRATEGY_ENGINE.get_all_strategies(amount)
    
    # Strategie-Karten erstellen
    risk_colors = {"LOW": "#28a745", "MEDIUM": "#ffc107", "HIGH": "#dc3545"}
    risk_icons = {"LOW": "🟢", "MEDIUM": "🟡", "HIGH": "🔴"}
    
    strategy_cards = []
    for strat in strategies:
        # Allocations-Tabelle
        alloc_rows = []
        for ticker, value in sorted(strat.allocations.items(), key=lambda x: x[1], reverse=True):
            if value > 0:
                shares = value / PROCESSED_DATA[ticker]["Close"].iloc[-1]
                alloc_rows.append(html.Tr([
                    html.Td(children=[
                        html.Div(ticker, style={"fontWeight": "bold"}),
                        html.Div(get_company_name(ticker), style={"color": "#888", "fontSize": "0.8em"})
                    ], style={"padding": "5px", "borderBottom": "1px solid #333"}),
                    html.Td(f"€{value:,.2f}", style={"padding": "5px", "borderBottom": "1px solid #333", "textAlign": "right"}),
                    html.Td(f"{shares:.2f} Stk.", style={"padding": "5px", "borderBottom": "1px solid #333", "textAlign": "right"})
                ]))
        
        card = html.Div(style={
            "border": f"2px solid {risk_colors[strat.risk_level]}",
            "borderRadius": "8px",
            "padding": "15px",
            "marginBottom": "15px",
            "backgroundColor": "#252525"
        }, children=[
            html.Div(style={"display": "flex", "justifyContent": "space-between", "alignItems": "center"}, children=[
                html.H4(f"{risk_icons[strat.risk_level]} {strat.name}", 
                       style={"color": risk_colors[strat.risk_level], "margin": "0"}),
                html.Span(strat.risk_level, style={
                    "backgroundColor": risk_colors[strat.risk_level],
                    "color": "#000" if strat.risk_level == "MEDIUM" else "#fff",
                    "padding": "3px 10px",
                    "borderRadius": "15px",
                    "fontSize": "0.8em",
                    "fontWeight": "bold"
                })
            ]),
            html.P(strat.description, style={"color": "#aaa", "fontSize": "0.9em", "margin": "10px 0"}),
            html.Div(style={"display": "flex", "gap": "20px", "marginBottom": "10px"}, children=[
                html.Div([
                    html.Span("Volatilität: ", style={"color": "#888"}),
                    html.Span(f"{strat.expected_volatility*100:.1f}%", style={"color": "#fff", "fontWeight": "bold"})
                ]),
                html.Div([
                    html.Span("Erwartete Rendite: ", style={"color": "#888"}),
                    html.Span(strat.potential_return, style={"color": "#fff", "fontWeight": "bold"})
                ])
            ]),
            html.Table(style={"width": "100%", "fontSize": "0.9em"}, children=[
                html.Thead(html.Tr([
                    html.Th("Ticker", style={"textAlign": "left", "padding": "5px", "borderBottom": "2px solid #444"}),
                    html.Th("Betrag", style={"textAlign": "right", "padding": "5px", "borderBottom": "2px solid #444"}),
                    html.Th("Anteil", style={"textAlign": "right", "padding": "5px", "borderBottom": "2px solid #444"})
                ])),
                html.Tbody(alloc_rows)
            ])
        ])
        strategy_cards.append(card)
    
    # Signal-Tabelle
    signal_data = []
    for ticker, df in PROCESSED_DATA.items():
        signal_gen = SignalGenerator(df)
        latest = signal_gen.get_latest_signal()
        signal_map = {1: "🟢 KAUFEN", (-1): "🔴 VERKAUFEN", 0: "⚪ HALTEN"}
        signal_data.append(html.Tr([
            html.Td(children=[
                html.Div(ticker, style={"fontWeight": "bold"}),
                html.Div(get_company_name(ticker), style={"color": "#888", "fontSize": "0.8em"})
            ], style={"padding": "8px", "borderBottom": "1px solid #333"}),
            html.Td(f"€{latest.get('Price', 0):.2f}", style={"padding": "8px", "borderBottom": "1px solid #333", "textAlign": "right"}),
            html.Td(signal_map.get(latest.get('Combined', 0), "⚪ HALTEN"), 
                   style={"padding": "8px", "borderBottom": "1px solid #333", "textAlign": "center"})
        ]))
    
    signals_table = html.Table(style={"width": "100%"}, children=[
        html.Thead(html.Tr([
            html.Th("Ticker", style={"textAlign": "left", "padding": "8px", "borderBottom": "2px solid #444"}),
            html.Th("Kurs", style={"textAlign": "right", "padding": "8px", "borderBottom": "2px solid #444"}),
            html.Th("Signal", style={"textAlign": "center", "padding": "8px", "borderBottom": "2px solid #444"})
        ])),
        html.Tbody(signal_data)
    ])
    
    return (
        [html.H3("Investmentstrategien", style={"color": "#00d4ff", "marginTop": "0"})] + strategy_cards,
        signals_table
    )


@app.callback(
    Output("price-chart", "figure"),
    Output("rsi-chart", "figure"),
    Output("macd-chart", "figure"),
    Input("ticker-dropdown", "value"),
    Input("auto-refresh-interval", "n_intervals")
)
def update_charts(ticker, n_intervals):
    """Aktualisiert die Charts für den ausgewählten Ticker"""
    global PROCESSED_DATA
    
    # Aktuelle Daten beim Intervall-Tick neu laden
    PROCESSED_DATA = data_manager.get_data()
    
    if not ticker or ticker not in PROCESSED_DATA:
        ticker = list(PROCESSED_DATA.keys())[0]
    
    df = PROCESSED_DATA[ticker]
    
    # Preisdiagramm mit Bollinger Bändern
    fig_price = make_subplots(specs=[[{"secondary_y": False}]])
    
    fig_price.add_trace(go.Scatter(
        x=df.index, y=df["Close"],
        name="Close", line={"color": "#00d4ff", "width": 2}
    ))
    fig_price.add_trace(go.Scatter(
        x=df.index, y=df["SMA_Short"],
        name=f"SMA {config.sma_short}", line={"color": "#ffd700", "width": 1, "dash": "dot"}
    ))
    fig_price.add_trace(go.Scatter(
        x=df.index, y=df["SMA_Long"],
        name=f"SMA {config.sma_long}", line={"color": "#ff6b6b", "width": 1, "dash": "dot"}
    ))
    fig_price.add_trace(go.Scatter(
        x=df.index, y=df["BB_Upper"],
        name="BB Upper", line={"color": "#666", "width": 1}, showlegend=False
    ))
    fig_price.add_trace(go.Scatter(
        x=df.index, y=df["BB_Lower"],
        name="BB Lower", line={"color": "#666", "width": 1},
        fill="tonexty", fillcolor="rgba(100,100,100,0.1)"
    ))
    
    # Kauf-/Verkaufssignale
    buy_signals = df[df["Signal_Combined"] == 1]
    sell_signals = df[df["Signal_Combined"] == -1]
    
    if not buy_signals.empty:
        fig_price.add_trace(go.Scatter(
            x=buy_signals.index, y=buy_signals["Close"],
            mode="markers", name="Kaufen",
            marker={"symbol": "triangle-up", "size": 12, "color": "#28a745"}
        ))
    if not sell_signals.empty:
        fig_price.add_trace(go.Scatter(
            x=sell_signals.index, y=sell_signals["Close"],
            mode="markers", name="Verkaufen",
            marker={"symbol": "triangle-down", "size": 12, "color": "#dc3545"}
        ))
    
    fig_price.update_layout(
        title=f"{get_ticker_label(ticker)} - Preisentwicklung",
        template="plotly_dark",
        paper_bgcolor="#1e1e1e",
        plot_bgcolor="#1e1e1e",
        height=400,
        margin={"l": 50, "r": 20, "t": 40, "b": 40},
        xaxis={"gridcolor": "#333"},
        yaxis={"gridcolor": "#333", "title": "Preis (EUR)"}
    )
    
    # RSI Chart
    fig_rsi = go.Figure()
    fig_rsi.add_trace(go.Scatter(
        x=df.index, y=df["RSI"],
        name="RSI", line={"color": "#9b59b6", "width": 2}
    ))
    fig_rsi.add_hline(y=30, line_dash="dash", line_color="#28a745", annotation_text="Überverkauft")
    fig_rsi.add_hline(y=70, line_dash="dash", line_color="#dc3545", annotation_text="Überkauft")
    fig_rsi.add_hrect(y0=30, y1=70, fillcolor="rgba(155, 89, 182, 0.1)", line_width=0)
    
    fig_rsi.update_layout(
        title="RSI (Relative Strength Index)",
        template="plotly_dark",
        paper_bgcolor="#1e1e1e",
        plot_bgcolor="#1e1e1e",
        height=300,
        margin={"l": 50, "r": 20, "t": 40, "b": 40},
        xaxis={"gridcolor": "#333"},
        yaxis={"gridcolor": "#333", "range": [0, 100]}
    )
    
    # MACD Chart
    fig_macd = go.Figure()
    fig_macd.add_trace(go.Scatter(
        x=df.index, y=df["MACD"],
        name="MACD", line={"color": "#00d4ff", "width": 2}
    ))
    fig_macd.add_trace(go.Scatter(
        x=df.index, y=df["MACD_Signal"],
        name="Signal", line={"color": "#ff6b6b", "width": 1.5}
    ))
    fig_macd.add_trace(go.Bar(
        x=df.index, y=df["MACD_Histogram"],
        name="Histogram", marker_color="rgba(0, 212, 255, 0.3)"
    ))
    fig_macd.add_hline(y=0, line_color="#666", line_dash="dot")
    
    fig_macd.update_layout(
        title="MACD",
        template="plotly_dark",
        paper_bgcolor="#1e1e1e",
        plot_bgcolor="#1e1e1e",
        height=300,
        margin={"l": 50, "r": 20, "t": 40, "b": 40},
        xaxis={"gridcolor": "#333"},
        yaxis={"gridcolor": "#333"}
    )
    
    return fig_price, fig_rsi, fig_macd


def create_app():
    """Erstellt und gibt die Dash-App zurück"""
    return app


def run_server(host: str = None, port: int = None):
    """Startet den Webserver mit Host/Port aus Konfiguration"""
    host = host or config.host
    port = port or config.port
    
    print("\n" + "=" * 60)
    print(f"Webserver startet auf http://{host}:{port}")
    print(f"Im lokalen Netzwerk erreichbar (z.B. http://<IP>:{port})")
    print(f"Auto-Update Intervall: {config.refresh_interval_seconds}s")
    print("=" * 60 + "\n")
    
    # Debug deaktivieren für Produktions-Build (wichtig für PyInstaller)
    app.run(debug=False, host=host, port=port)


if __name__ == "__main__":
    run_server()