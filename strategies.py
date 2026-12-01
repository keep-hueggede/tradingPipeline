import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Dict
from signals import SignalGenerator
from config import config


# Kleines Epsilon, um Divisionen durch 0 zuverlässig zu vermeiden
_EPS = 1e-9


@dataclass
class InvestmentStrategy:
    """Repräsentiert eine Investmentstrategie"""
    name: str
    risk_level: str
    description: str
    allocations: Dict[str, float]
    expected_volatility: float
    potential_return: str


class StrategyEngine:
    """Berechnet Investmentstrategien basierend auf Marktdaten"""
    
    def __init__(self, processed_data: Dict[str, pd.DataFrame]):
        self.data = processed_data
        self.signals = self._collect_signals()
    
    def _collect_signals(self) -> pd.DataFrame:
        """Sammelt aktuelle Signale aller Ticker"""
        signal_list = []
        for ticker, df in self.data.items():
            signal_gen = SignalGenerator(df)
            latest = signal_gen.get_latest_signal()
            signal_list.append(latest)
        return pd.DataFrame(signal_list)
    
    def _df_as_of(self, ticker: str, as_of) -> pd.DataFrame:
        """Liefert die Daten eines Tickers bis zum Stichtag (kein Zukunfts-Wissen)."""
        df = self.data[ticker]
        if as_of is not None:
            df = df.loc[df.index <= as_of]
        return df

    def calculate_volatility(self, ticker: str, as_of=None) -> float:
        """Berechnet die Volatilität eines Tickers (annualisiert, sqrt(252)).
        Nutzt standardmäßig die robuste Parkinson-Schätzung (High/Low-Spanne) statt
        Close-to-Close, sofern der Ticker High/Low-Daten enthält und die Option aktiv ist.
        """
        df = self._df_as_of(ticker, as_of)
        
        use_parkinson = (config.use_parkinson_volatility
                         and "High" in df.columns and "Low" in df.columns)
        if use_parkinson and len(df) >= 2:
            log_range = (np.log(df["High"]) - np.log(df["Low"])).dropna()
            n = len(log_range)
            if n >= 2:
                # Parkinson-Varianz: sigma^2 = (1/(4*ln2*n)) * Sum ln(H/L)^2
                variance = (log_range ** 2).sum() / (4 * np.log(2) * n)
                volatility = np.sqrt(variance) * np.sqrt(252)
                if np.isfinite(volatility) and 0 <= volatility < 10:
                    return float(volatility)
            # Fallback bei unzureichenden High/Low-Daten: Close-to-Close
            use_parkinson = False
        
        returns = df["Close"].pct_change().dropna()
        if len(returns) < 2:
            return 0.0
        volatility = returns.std() * np.sqrt(252)
        # Ungültige Werte (NaN, inf) als fehlende Daten behandeln
        if not np.isfinite(volatility) or volatility < 0:
            return 0.0
        return volatility
    
    def calculate_sharpe_ratio(self, ticker: str, risk_free_rate: float = 0.04, as_of=None) -> float:
        """Berechnet das Sharpe-Ratio eines Tickers."""
        df = self._df_as_of(ticker, as_of)
        returns = df["Close"].pct_change().dropna()
        if len(returns) < 2:
            return 0.0
        excess_returns = returns.mean() * 252 - risk_free_rate
        volatility = returns.std() * np.sqrt(252)
        # Ungültige Werte bzw. fehlende Volatilität -> Sharpe 0 (kein Fehler/kein Gewicht)
        if not np.isfinite(excess_returns) or not np.isfinite(volatility) or volatility <= _EPS:
            return 0.0
        return excess_returns / volatility
    
    def calculate_sortino_ratio(self, ticker: str, risk_free_rate: float = 0.04, as_of=None) -> float:
        """Berechnet das Sortino-Ratio: bestraft nur Abwärtsvolatilität (Downside-Deviation),
        nicht die Upside-Schwankung. Für langfristige Anleger aussagekräftiger als Sharpe.
        """
        df = self._df_as_of(ticker, as_of)
        returns = df["Close"].pct_change().dropna()
        if len(returns) < 2:
            return 0.0
        rf_daily = risk_free_rate / 252
        excess_daily = returns - rf_daily
        downside = np.minimum(excess_daily, 0.0)
        downside_dev = np.sqrt((downside ** 2).mean()) * np.sqrt(252)
        mean_excess_ann = returns.mean() * 252 - risk_free_rate
        if (not np.isfinite(downside_dev) or downside_dev <= _EPS
                or not np.isfinite(mean_excess_ann)):
            return 0.0
        return mean_excess_ann / downside_dev
    
    def calculate_signal_strength(self, ticker: str, as_of=None) -> float:
        """Berechnet die Signalstärke eines Tickers (0-1) aus 4 gleich gewichteten Indikatoren:
        1) Preis > SMA 200 (übergeordneter Aufwärtstrend)
        2) SMA Short > SMA Long (kurzfristiges Momentum)
        3) RSI(14) zwischen 40 und 65 (gesundes Momentum ohne Überkaufung)
        4) MACD > MACD-Signal (bullishes Crossover)
        Fehlende/ungültige Werte (NaN, Datenlücken) zählen nicht zu den Punkten.
        """
        df = self._df_as_of(ticker, as_of)
        if len(df) == 0:
            return 0.0
        latest = df.iloc[-1]
        
        close = latest.get("Close")
        sma_short = latest.get("SMA_Short")
        sma_long = latest.get("SMA_Long")
        sma_200 = latest.get("SMA_200")
        rsi = latest.get("RSI")
        macd = latest.get("MACD")
        macd_signal = latest.get("MACD_Signal")
        
        score = 0
        
        # 1) Preis über SMA 200
        if (pd.notna(close) and pd.notna(sma_200) and sma_200 > 0
                and close > sma_200):
            score += 1
        
        # 2) Kurzfristiges Momentum (SMA Short > SMA Long)
        if pd.notna(sma_short) and pd.notna(sma_long) and sma_short > sma_long:
            score += 1
        
        # 3) RSI im gesunden Bereich 40-65 (ohne Überkaufung/Überverkaufung)
        if pd.notna(rsi) and 40 <= rsi <= 65:
            score += 1
        
        # 4) Bullishes MACD-Crossover
        if pd.notna(macd) and pd.notna(macd_signal) and macd > macd_signal:
            score += 1
        
        return score / 4.0
    
    def _valid_volatility(self, ticker: str, as_of=None) -> float:
        """Gibt die Volatilität zurück oder 0.0 bei fehlenden/ungültigen Daten."""
        vol = self.calculate_volatility(ticker, as_of)
        return vol if np.isfinite(vol) and vol > 0 else 0.0
    
    def _weighted_volatility(self, allocations: Dict[str, float], amount: float,
                             as_of=None) -> float:
        """Erwartete Portfolio-Volatilität als gewichteter Mittelwert der Allokationen."""
        if amount <= 0:
            return 0.0
        weighted = 0.0
        for ticker, alloc in allocations.items():
            weight = alloc / amount
            weighted += weight * self.calculate_volatility(ticker, as_of)
        return weighted
    
    def get_allocation_conservative(self, amount: float, as_of=None) -> Dict[str, float]:
        """Inverse-Volatilitäts-Gewichtung (Konservativ):
        Gewicht_i = (1 / Vola_i) / Summe(1 / Vola). Weniger volatile Titel erhalten
        automatisch mehr Kapital. Ticker ohne gültige Volatilität erhalten 0 €.
        Sind alle Daten ungültig, wird gleichverteilt, damit nichts abstürzt.
        """
        allocations = {t: 0.0 for t in self.data}
        inv_vols = {}
        for ticker in self.data:
            vol = self._valid_volatility(ticker, as_of)
            if vol > _EPS:
                inv_vols[ticker] = 1.0 / vol
        
        if inv_vols:
            total = sum(inv_vols.values())
            if total > _EPS:
                for ticker, inv in inv_vols.items():
                    allocations[ticker] = (inv / total) * amount
                return allocations
        
        # Fallback bei Datenlücken: gleichmäßige Verteilung
        n = len(self.data)
        if n == 0:
            return allocations
        return {t: amount / n for t in self.data}
    
    def get_allocation_balanced(self, amount: float, as_of=None) -> Dict[str, float]:
        """Ausgewogen - strikte Trennung von Filter und Gewichtung:
        Schritt 1 (Filter): Nur Ticker mit Signalstärke >= 0.5 UND Sortino-Ratio > 0.
        Schritt 2 (Gewichtung): Kapital proportional zum Sortino-Ratio der Qualifizierten.
        Abgelehnte Ticker erhalten 0 €. Erfüllt kein Ticker die Kriterien,
        bleibt das gesamte Kapital in Cash (0 €).
        """
        qualified = {}
        for ticker in self.data:
            signal_strength = self.calculate_signal_strength(ticker, as_of)
            sortino = self.calculate_sortino_ratio(ticker, as_of=as_of)
            if signal_strength >= 0.5 and sortino > 0:
                qualified[ticker] = sortino
        
        allocations = {t: 0.0 for t in self.data}
        total_sortino = sum(qualified.values())
        if not qualified or total_sortino <= _EPS:
            return allocations
        
        for ticker, sortino in qualified.items():
            allocations[ticker] = (sortino / total_sortino) * amount
        return allocations
    
    def get_allocation_aggressive(self, amount: float, as_of=None) -> Dict[str, float]:
        """Aggressiv - trendgekoppelte Volatilität:
        Score_i = Volatilität_i x Signalstärke_i. Die Top-3-Ticker mit dem höchsten Score
        erhalten Kapital proportional zu ihrem Score, alle übrigen 0 €. Einzelpositionen
        werden auf config.max_weight_aggressive (Standard 40 %) begrenzt; der Überschuss
        wird proportional auf die übrigen Top-3-Ticker verteilt (Klumpenrisiko-Schutz).
        """
        scores = {}
        for ticker in self.data:
            vol = self._valid_volatility(ticker, as_of)
            signal = self.calculate_signal_strength(ticker, as_of)
            scores[ticker] = vol * signal
        
        allocations = {t: 0.0 for t in self.data}
        valid = {t: s for t, s in scores.items() if np.isfinite(s) and s > _EPS}
        if not valid:
            return allocations
        
        top_tickers = sorted(valid.items(), key=lambda x: x[1], reverse=True)[:3]
        top_total = sum(s for _, s in top_tickers)
        if top_total <= _EPS:
            return allocations
        
        weights = self._capped_weights(
            {t: s for t, s in top_tickers},
            cap=config.max_weight_aggressive
        )
        for ticker, weight in weights.items():
            allocations[ticker] = weight * amount
        return allocations
    
    def _capped_weights(self, raw_weights: Dict[str, float], cap: float) -> Dict[str, float]:
        """Begrenzt Einzelgewichte auf `cap` und verteilt den Überschuss proportional
        auf die nicht betroffenen Positionen. Die Summe bleibt 1.0."""
        total = sum(raw_weights.values())
        if total <= _EPS:
            return {t: 0.0 for t in raw_weights}
        weights = {t: w / total for t, w in raw_weights.items()}
        if cap >= 1.0:
            return weights
        
        for _ in range(50):
            over = {t: w for t, w in weights.items() if w > cap + 1e-9}
            if not over:
                break
            excess = sum(w - cap for w in over.values())
            under = {t: w for t, w in weights.items()
                     if t not in over and w > 1e-12}
            under_total = sum(under.values())
            if under_total <= _EPS:
                for t in over:
                    weights[t] = cap
                break
            for t in over:
                weights[t] = cap
            for t in under:
                weights[t] += (under[t] / under_total) * excess
        
        return weights
    
    def get_low_risk_strategy(self, amount: float, as_of=None) -> InvestmentStrategy:
        """Konservativ: Inverse-Volatilitäts-Gewichtung"""
        allocations = self.get_allocation_conservative(amount, as_of)
        expected_volatility = self._weighted_volatility(allocations, amount, as_of)
        
        return InvestmentStrategy(
            name="Konservativ",
            risk_level="LOW",
            description=(
                "Inverse-Volatilitäts-Gewichtung: Titel mit geringerer Schwankung "
                "erhalten automatisch mehr Kapital, womit das Portfoliorisiko sinkt. "
                "Geeignet für risikoscheue Anleger mit langfristigem Horizont."
            ),
            allocations=allocations,
            expected_volatility=expected_volatility,
            potential_return="4-8% p.a."
        )
    
    def get_medium_risk_strategy(self, amount: float, as_of=None) -> InvestmentStrategy:
        """Ausgewogen: Filter (Signalstärke & Sharpe), dann Gewichtung nach Sharpe"""
        allocations = self.get_allocation_balanced(amount, as_of)
        expected_volatility = self._weighted_volatility(allocations, amount, as_of)
        
        return InvestmentStrategy(
            name="Ausgewogen",
            risk_level="MEDIUM",
            description=(
                "Zwei-Stufen-Verfahren: Erst werden Ticker mit Signalstärke >= 0.5 und "
                "positivem Sortino-Ratio ausgewählt, danach wird proportional zum "
                "Sortino-Ratio gewichtet (nur Abwärtsrisiko zählt). Ohne qualifizierte "
                "Ticker bleibt das Kapital in Cash (verzinst). "
                "Geeignet für Anleger mit moderater Risikobereitschaft."
            ),
            allocations=allocations,
            expected_volatility=expected_volatility,
            potential_return="8-15% p.a."
        )
    
    def get_high_risk_strategy(self, amount: float, as_of=None) -> InvestmentStrategy:
        """Aggressiv: Trendgekoppelte Volatilität, Top-3-Konzentration"""
        allocations = self.get_allocation_aggressive(amount, as_of)
        expected_volatility = self._weighted_volatility(allocations, amount, as_of)
        
        return InvestmentStrategy(
            name="Aggressiv",
            risk_level="HIGH",
            description=(
                "Score = Volatilität x Signalstärke. Die Top-3-Ticker mit dem höchsten "
                "Score erhalten proportional zum Score Kapital, alle übrigen 0 €. "
                "Maximiert Renditechancen bei erhöhtem Risiko."
            ),
            allocations=allocations,
            expected_volatility=expected_volatility,
            potential_return="15-25% p.a. (oder Verlust)"
        )
    
    def get_all_strategies(self, amount: float, as_of=None) -> List[InvestmentStrategy]:
        """Gibt alle drei Strategien zurück"""
        return [
            self.get_low_risk_strategy(amount, as_of),
            self.get_medium_risk_strategy(amount, as_of),
            self.get_high_risk_strategy(amount, as_of)
        ]


def recommend_split_glidepath(years_to_goal: float) -> Dict[str, float]:
    """Empfohlener langfristiger Split über die drei Strategien (Glidepath).
    Mit wachsendem Horizont steigt der aggressive Anteil vom Sockel bis zur
    Obergrenze; Ausgewogen dient als konstanter Stabilisator.
    """
    years_to_goal = max(0.0, float(years_to_goal))
    aggressive = (config.split_aggressive_min
                  + config.split_aggressive_decay * years_to_goal)
    aggressive = min(max(aggressive, config.split_aggressive_min),
                     config.split_aggressive_max)
    balanced = config.split_balanced
    conservative = 1.0 - balanced - aggressive
    return {
        "Konservativ": round(conservative, 4),
        "Ausgewogen": round(balanced, 4),
        "Aggressiv": round(aggressive, 4),
    }


if __name__ == "__main__":
    for h in (0, 5, 10, 15, 20, 30, 40):
        print(h, "Jahre ->", recommend_split_glidepath(h))