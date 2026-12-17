import os
import threading
from typing import Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import plotly.graph_objects as go
import yfinance as yf

from config import config
from data_loader import DataLoader
from indicators import TechnicalIndicators
from signals import SignalGenerator
from strategies import StrategyEngine
from fx import EurConverter, load_eurusd

RISK_NAMES = {"LOW": "Konservativ", "MEDIUM": "Ausgewogen", "HIGH": "Aggressiv"}
RISK_COLORS = {"LOW": "#10b981", "MEDIUM": "#f59e0b", "HIGH": "#ef4444"}
RISK_ORDER = ["LOW", "MEDIUM", "HIGH"]

# Cache für historische Daten (Key: Jahre) – vermeidet doppelte Downloads
_DATA_CACHE: Dict[int, Dict] = {}
_CACHE_LOCK = threading.Lock()


class BacktestSimulator:
    """Simuliert monatliche Einzahlungen mit den drei Investmentstrategien.

    Modellannahmen (in config.py justierbar):
    - Einzahlungen sind in EUR; Kurse und Dividenden in USD werden zum
      EUR/USD-Tageskurs umgerechnet (Wechselkursgewinne/-verluste inklusive).
    - Nicht investiertes Cash (z. B. „Ausgewogen" in der Cash-Phase) wird mit
      `cash_interest_rate` p.a. verzinst.
    - Jeder monatliche Kaufauftrag kostet eine Flat-Gebühr `order_fee`.
    - Käufe und Dividenden-Reinvests zahlen `spread_pct` Spread.
    - Dividenden werden brutto geliefert, nach `tax_rate` (Quellensteuer) reinvestiert.
    - Am Ende wird auf den Kapitalgewinn (Endwert - Einzahlungen - Netto-Dividenden)
      einmalig `tax_rate` erhoben (vereinfachtes Endbesteuerungsmodell).
    """

    def __init__(self, processed_data: Dict[str, pd.DataFrame],
                 dividends: Dict[str, pd.Series] = None,
                 amount_monthly: float = 200.0,
                 eurusd: Optional[pd.Series] = None):
        self.data = processed_data
        self.dividends = dividends or {}
        self.amount_monthly = amount_monthly
        all_dates = pd.DatetimeIndex(sorted(set().union(*(df.index for df in processed_data.values()))))
        # Prices are in the trading currency, amounts in EUR
        self.fx = EurConverter(eurusd, all_dates)
        self.engine = StrategyEngine(processed_data)
        self.rebalance_dates = self._build_rebalance_dates()

    def _build_rebalance_dates(self) -> pd.DatetimeIndex:
        """Handelstage am Monatsende als Einzahlungstermine."""
        first = self.data[next(iter(self.data))].index
        months = first.to_period("M").unique()
        dates = [first[first.to_period("M") == m][-1] for m in months]
        return pd.DatetimeIndex(dates)

    def _close_price(self, ticker: str, date: pd.Timestamp) -> float:
        """Letzter verfuegbarer Schlusskurs bis zum Stichtag, in EUR."""
        series = self.data[ticker]["Close"].loc[:date]
        if len(series) == 0:
            return 0.0
        return float(series.iloc[-1]) * self.fx.factor(ticker, date)

    def simulate(self) -> Dict[str, Dict]:
        """Fuehrt die Simulation aus und liefert Taegesswerte pro Strategie."""
        num_risks = RISK_ORDER

        # Positionen (Anteile), Cash, eingezahltes Kapital und Netto-Dividenden je Strategie
        shares = {risk: {t: 0.0 for t in self.data} for risk in num_risks}
        cash = {risk: 0.0 for risk in num_risks}
        invested = {risk: 0.0 for risk in num_risks}
        net_dividends = {risk: 0.0 for risk in num_risks}

        # Chronologische Taeges-Daten (tz-frei) ueber alle Ticker
        all_dates = set()
        for ticker in self.data:
            all_dates.update(self.data[ticker].index)
        full_index = pd.DatetimeIndex(sorted(all_dates))

        # Monatsende-Termine als Menge fuer schnellen Zugriff
        rebal_set = set(self.rebalance_dates)

        # Dividenden-Daten als Datumssets
        div_dates = {t: set(self.dividends[t].index) if t in self.dividends else set()
                     for t in self.data}

        daily_factor = (1 + config.cash_interest_rate) ** (1 / 252)

        contributions: List[float] = []
        monthly_values = {risk: {} for risk in num_risks}
        daily = {risk: [] for risk in num_risks}

        for date in full_index:
            # 1) Tageszinsen auf nicht investiertes Cash
            for risk in num_risks:
                if cash[risk] > 0:
                    cash[risk] *= daily_factor

            # 2) Dividenden empfangen und (netto nach Steuer) reinvestieren
            for ticker in self.data:
                if date in div_dates[ticker]:
                    div = float(self.dividends[ticker].loc[date]) * self.fx.factor(ticker, date)
                    if div > 0:
                        price = self._close_price(ticker, date)
                        for risk in num_risks:
                            pos = shares[risk][ticker]
                            if pos > 0 and price > 0:
                                net = pos * div * (1 - config.tax_rate)
                                shares[risk][ticker] += net * (1 - config.spread_pct) / price
                                net_dividends[risk] += net

            # 3) Monatliche Einzahlung: nur neues Geld investieren (Sparplan-Semantik)
            if date in rebal_set:
                contributions.append(self.amount_monthly)
                strategies = self.engine.get_all_strategies(self.amount_monthly, as_of=date)
                for st in strategies:
                    risk = st.risk_level
                    invested[risk] += self.amount_monthly
                    cash[risk] += self.amount_monthly
                    portion = {t: m for t, m in st.allocations.items() if m > 0}

                    # Sparplan-Flatgebühr einmal pro Strategie und Monat
                    if portion and cash[risk] > 0:
                        fee = min(config.order_fee, cash[risk])
                        cash[risk] -= fee

                    # Kaufaufträge gemäß Allokation (Spread abziehen, Cash nie negativ)
                    for ticker, money in portion.items():
                        price = self._close_price(ticker, date)
                        if price <= 0:
                            continue
                        budget = min(money * (1 - config.spread_pct), cash[risk])
                        if budget > 0:
                            shares[risk][ticker] += budget / price
                            cash[risk] -= budget

            # 4) Taegliche Bewertung (Aktien + verzinstes Cash)
            for risk in num_risks:
                value = sum(
                    shares[risk][t] * self._close_price(t, date)
                    for t in self.data
                ) + cash[risk]
                daily[risk].append(value)

                # Monatsendstand festhalten
                if date in rebal_set:
                    monthly_values[risk][date] = value

        series = {risk: pd.Series(daily[risk], index=full_index, name=risk) for risk in num_risks}
        monthly = {risk: pd.Series(monthly_values[risk]).sort_index() for risk in num_risks}

        return {
            "daily": series,
            "monthly": monthly,
            "total_contributed": float(np.sum(contributions)),
            "num_months": len(contributions),
            "invested": invested,
            "net_dividends": net_dividends,
        }


def load_historical_data(years: int = 5) -> Dict[str, Dict]:
    """Laedt (und cached) historische Kurse bzw. Dividenden für einen Zeitraum.
    Liefert {"processed": {ticker: df}, "dividends": {ticker: pd.Series}, "eurusd": pd.Series}."""
    with _CACHE_LOCK:
        if years in _DATA_CACHE:
            return _DATA_CACHE[years]

    print(f"[Backtest] Lade {years} Jahre historische Marktdaten...")
    loader = DataLoader(period=f"{years}y", interval="1d")
    raw_data = loader.load_all()

    processed = {}
    for ticker, df in raw_data.items():
        # Zeitzonen-Information entfernen (konsistente Datumsvergleiche)
        if df.index.tz is not None:
            df.index = df.index.tz_localize(None)
        df = TechnicalIndicators(df).add_all()
        processed[ticker] = SignalGenerator(df).generate_all()

    # Dividenden: Ausschüttungen je Ticker innerhalb des Zeitraums
    dividends = {}
    for ticker in raw_data:
        try:
            divs = yf.Ticker(ticker).dividends
            if divs is None or len(divs) == 0:
                dividends[ticker] = pd.Series(dtype=float)
                continue
            if divs.index.tz is not None:
                divs.index = divs.index.tz_localize(None)
            start = raw_data[ticker].index.min()
            divs = divs[divs.index >= start]
            dividends[ticker] = divs.sort_index()
        except Exception:
            dividends[ticker] = pd.Series(dtype=float)

    eurusd = load_eurusd(start=min(df.index.min() for df in processed.values()).strftime("%Y-%m-%d"))

    with _CACHE_LOCK:
        _DATA_CACHE[years] = {"processed": processed, "dividends": dividends, "eurusd": eurusd}
    return _DATA_CACHE[years]


def run_backtest_analysis(amount_monthly: float = 200.0, years: int = 5) -> Dict:
    """Fuehrt den Backtest aus und liefert monatliche Daten, Kennzahlen und eine Plotly-Figur."""
    data = load_historical_data(years)
    processed = data["processed"]
    dividends = data["dividends"]
    sim = BacktestSimulator(processed, dividends=dividends, amount_monthly=amount_monthly,
                            eurusd=data.get("eurusd"))
    result = sim.simulate()

    monthly = result["monthly"]
    contributed = result["total_contributed"]
    years_actual = result["num_months"] / 12.0

    # Basislinie: reine Einzahlungen (ohne Rendite)
    baseline = pd.Series(np.arange(1, result["num_months"] + 1) * amount_monthly,
                         index=monthly["LOW"].index)

    # Kennzahlen je Strategie (inkl. Steuern, Max-Drawdown und Sortino)
    stats = {}
    for risk in RISK_ORDER:
        final_pre_tax = float(monthly[risk].iloc[-1])
        gain_pre_tax = final_pre_tax - result["invested"][risk] - result["net_dividends"][risk]
        tax = max(0.0, gain_pre_tax) * config.tax_rate if gain_pre_tax > 0 else 0.0
        final = final_pre_tax - tax

        growth = final - contributed
        total_return = growth / contributed * 100 if contributed else 0
        cagr = (final / contributed) ** (1 / years_actual) - 1 if final > 0 and years_actual > 0 else 0
        stats[risk] = {
            "name": RISK_NAMES[risk],
            "final": final,
            "final_pre_tax": final_pre_tax,
            "growth": growth,
            "total_return": total_return,
            "cagr": cagr * 100,
            "max_drawdown": _max_drawdown(monthly[risk]),
            "sortino": _monthly_sortino(monthly[risk]),
            "tax": tax,
        }

    # Monatstabelle
    df_report = pd.DataFrame({
        "Datum": [d.strftime("%Y-%m-%d") for d in monthly["LOW"].index],
        "Einzahlungen_kumuliert": baseline.round(2).values,
        "Konservativ": monthly["LOW"].round(2).values,
        "Ausgewogen": monthly["MEDIUM"].round(2).values,
        "Aggressiv": monthly["HIGH"].round(2).values,
    })

    fig = build_plotly_backtest_figure(monthly, baseline, contributed, years_actual, list(processed.keys()))

    return {
        "monthly_df": df_report,
        "stats": stats,
        "figure": fig,
        "total_contributed": contributed,
        "num_months": result["num_months"],
        "years": years_actual,
    }


def _max_drawdown(series: pd.Series) -> float:
    """Maximaler Drawdown (negativ) einer monatlichen Wertreihe."""
    if len(series) < 2:
        return 0.0
    peak = series.cummax()
    drawdown = (series - peak) / peak
    return float(drawdown.min())


def _monthly_sortino(series: pd.Series, risk_free_rate: float = 0.04) -> float:
    """Sortino-Ratio auf Basis der monatlichen Änderungen (Downside-Deviation)."""
    returns = series.pct_change().dropna()
    if len(returns) < 2:
        return 0.0
    rf_period = risk_free_rate / 12
    excess = returns - rf_period
    downside = np.minimum(excess, 0.0)
    downside_dev = np.sqrt((downside ** 2).mean())
    if downside_dev <= 1e-12:
        return 0.0
    return float(excess.mean() * 12 / downside_dev)


def build_plotly_backtest_figure(monthly: Dict[str, pd.Series], baseline: pd.Series,
                                 contributed: float, years: float,
                                 tickers: List[str]) -> go.Figure:
    """Erstellt das interaktive Backtest-Diagramm (Plotly)."""
    fig = go.Figure()

    for risk in RISK_ORDER:
        s = monthly[risk]
        fig.add_trace(go.Scatter(
            x=s.index, y=s.values, mode="lines",
            name=f"{RISK_NAMES[risk]}",
            line={"color": RISK_COLORS[risk], "width": 2}
        ))

    fig.add_trace(go.Scatter(
        x=baseline.index, y=baseline.values, mode="lines",
        name="Nur Einzahlungen (Basis)",
        line={"color": "#94a3b8", "width": 1.5, "dash": "dash"}
    ))

    fig.update_layout(
        title=dict(
            text=f"Backtest: {contributed:.0f} EUR monatlich über {years:.1f} Jahre "
                 f"(Ticker: {', '.join(tickers)})",
            font=dict(family="Inter, system-ui, sans-serif", size=15, color="#f8fafc"),
            x=0.04, y=0.99, xanchor="left", yanchor="top",
        ),
        template="plotly_dark",
        paper_bgcolor="#111827",
        plot_bgcolor="#0d1526",
        height=460,
        margin={"l": 50, "r": 20, "t": 52, "b": 46},
        hovermode="x unified",
        hoverlabel={"bgcolor": "#182642", "bordercolor": "#384d70",
                    "font": {"family": "Inter, system-ui, sans-serif", "color": "#f8fafc"}},
        xaxis={"gridcolor": "#1e2d45", "title": dict(text="Datum", font=dict(color="#94a3b8"))},
        yaxis={"gridcolor": "#1e2d45",
               "title": dict(text="Kontostand (EUR)", font=dict(color="#94a3b8"))},
        legend={"orientation": "h", "x": 0, "y": 1.14, "xanchor": "left",
                "yanchor": "top", "bgcolor": "rgba(0,0,0,0)",
                "font": {"color": "#e2e8f0"}},
    )
    return fig


def run_backtest(amount_monthly: float = 200.0, years: int = 5) -> None:
    """Laedt den Zeitraum, simuliert die Strategien und gibt eine Analyse aus."""
    print("=" * 70)
    print(f"BACKTEST: {amount_monthly:.2f} EUR monatlich ueber {years} Jahre")
    print("=" * 70)

    # 1+2. Daten + Dividenden laden und verarbeiten (gecacht)
    data = load_historical_data(years)
    processed = data["processed"]
    dividends = data["dividends"]

    # 3. Simulation
    print(f"[3/3] Simuliere monatliche Einzahlungen ({amount_monthly:.0f} EUR)...")
    print(f"      (Modell: Cash-Zins {config.cash_interest_rate:.1%} p.a., "
          f"Flatgebühr {config.order_fee:.2f} EUR, Spread {config.spread_pct:.2%}, "
          f"Steuer {config.tax_rate:.2%})")
    sim = BacktestSimulator(processed, dividends=dividends, amount_monthly=amount_monthly,
                            eurusd=data.get("eurusd"))
    result = sim.simulate()

    monthly = result["monthly"]
    contributed = result["total_contributed"]
    years_actual = result["num_months"] / 12.0

    # Konsolen-Ausgabe: monatliche Tabelle
    print("\nMonatsweise Kontostände (vor Steuer):\n")
    header = f"{'Datum':<12}{'Konservativ':>14}{'Ausgewogen':>14}{'Aggressiv':>14}{'Einzahlung':>14}"
    print(header)
    print("-" * len(header))
    for date in monthly["LOW"].index:
        row = (f"{date.strftime('%Y-%m')}"
               + f"{monthly['LOW'].loc[date]:>14,.0f}"
               + f"{monthly['MEDIUM'].loc[date]:>14,.0f}"
               + f"{monthly['HIGH'].loc[date]:>14,.0f}"
               + f"{200:>14,.0f}")
        print(row)

    # Auswertung
    print("\n" + "=" * 70)
    print("GESAMTAUSWERTUNG (Endstände nach Steuern)")
    print("=" * 70)
    print(f"Einzahlungen gesamt:   {contributed:>12,.0f} EUR")
    print(f"Zeitraum:              {years_actual:.1f} Jahre")

    stats = {}
    for risk in RISK_ORDER:
        final_pre_tax = float(monthly[risk].iloc[-1])
        gain = final_pre_tax - result["invested"][risk] - result["net_dividends"][risk]
        tax = max(0.0, gain) * config.tax_rate if gain > 0 else 0.0
        final = final_pre_tax - tax
        growth = final - contributed
        total_return = growth / contributed * 100
        cagr = (final / contributed) ** (1 / years_actual) - 1 if final > 0 else 0
        mdd = _max_drawdown(monthly[risk])
        sortino = _monthly_sortino(monthly[risk])
        stats[risk] = {
            "final": final, "final_pre_tax": final_pre_tax, "growth": growth,
            "total_return": total_return, "cagr": cagr, "max_drawdown": mdd,
            "sortino": sortino, "tax": tax,
        }
        print(f"\n{RISK_NAMES[risk]} ({risk}):")
        print(f"  Endstand (nach Steuer): {final:>11,.0f} EUR")
        print(f"  Endstand (vor Steuer):  {final_pre_tax:>11,.0f} EUR")
        print(f"  Gewinn/Verlust:         {growth:>+11,.0f} EUR")
        print(f"  Gesamtrendite:          {total_return:>+10.1f} %")
        print(f"  Rendite p.a. (CAGR):    {cagr * 100:>+10.2f} %")
        print(f"  Max. Drawdown:          {mdd * 100:>+10.1f} %")
        print(f"  Sortino (monatlich):    {sortino:>10.2f}")

    # Peformance-Vergleichslinie: reine Einzahlungen (ohne Rendite)
    baseline = pd.Series(np.arange(1, result["num_months"] + 1) * amount_monthly,
                         index=result["monthly"]["LOW"].index)

    # Diagramm speichern
    _plot_backtest(result, baseline, processed)

    # CSV speichern (monatlich)
    csv_path = os.path.join(config.output_dir, "backtest_monthly.csv")
    os.makedirs(config.output_dir, exist_ok=True)
    df_report = pd.DataFrame({
        "Datum": [d.strftime("%Y-%m-%d") for d in monthly["LOW"].index],
        "Einzahlungen_kumuliert": baseline.round(2).values,
        "Konservativ": monthly["LOW"].round(2).values,
        "Ausgewogen": monthly["MEDIUM"].round(2).values,
        "Aggressiv": monthly["HIGH"].round(2).values,
    })
    df_report.to_csv(csv_path, index=False)
    print(f"\nDetails gespeichert: {csv_path}")
    print("=" * 70)

    return stats


def _plot_backtest(result: Dict[str, Dict], baseline: pd.Series, processed: Dict) -> None:
    """Erstellt das Backtest-Diagramm."""
    os.makedirs(config.output_dir, exist_ok=True)

    fig, ax = plt.subplots(figsize=(14, 7))

    for risk in RISK_ORDER:
        series = result["monthly"][risk]
        ax.plot(series.index, series.values, label=f"{RISK_NAMES[risk]} ({risk})",
                color=RISK_COLORS[risk], linewidth=2)

    ax.plot(baseline.index, baseline.values, label="Nur Einzahlungen (Basis)",
            color="#555", linewidth=1.5, linestyle="--")

    ax.set_title(f"Backtest: {result['total_contributed']:.0f} EUR monatlich ueber "
                 f"{result['num_months'] / 12:.1f} Jahre\n(Ticker: {', '.join(processed.keys())})",
                 fontsize=11)
    ax.set_ylabel("Kontostand (EUR)")
    ax.set_xlabel("Datum")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.autofmt_xdate()

    path = os.path.join(config.output_dir, "backtest.png")
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()
    print(f"Diagramm: {path}")


if __name__ == "__main__":
    run_backtest()