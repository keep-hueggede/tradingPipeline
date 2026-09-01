import pandas as pd
import numpy as np
from config import config, get_company_name


class SignalGenerator:
    """Generiert Handelssignale basierend auf technischen Indikatoren"""
    
    def __init__(self, df: pd.DataFrame):
        self.df = df.copy()
    
    def generate_all(self) -> pd.DataFrame:
        """Generiert alle Signale"""
        self.df["Signal_SMA_Cross"] = self._sma_crossover_signal()
        self.df["Signal_RSI"] = self._rsi_signal()
        self.df["Signal_MACD"] = self._macd_signal()
        self.df["Signal_Bollinger"] = self._bollinger_signal()
        self.df["Signal_Combined"] = self._combined_signal()
        return self.df
    
    def _sma_crossover_signal(self) -> pd.Series:
        """Signal basierend auf SMA-Crossover"""
        signals = pd.Series(0, index=self.df.index)
        signals[self.df["SMA_Short"] > self.df["SMA_Long"]] = 1
        signals[self.df["SMA_Short"] < self.df["SMA_Long"]] = -1
        return signals
    
    def _rsi_signal(self) -> pd.Series:
        """Signal basierend auf RSI"""
        signals = pd.Series(0, index=self.df.index)
        signals[self.df["RSI"] < 30] = 1  # Überverkauft -> Kaufen
        signals[self.df["RSI"] > 70] = -1  # Überkauft -> Verkaufen
        return signals
    
    def _macd_signal(self) -> pd.Series:
        """Signal basierend auf MACD"""
        signals = pd.Series(0, index=self.df.index)
        signals[self.df["MACD"] > self.df["MACD_Signal"]] = 1
        signals[self.df["MACD"] < self.df["MACD_Signal"]] = -1
        return signals
    
    def _bollinger_signal(self) -> pd.Series:
        """Signal basierend auf Bollinger Bändern"""
        signals = pd.Series(0, index=self.df.index)
        signals[self.df["Close"] < self.df["BB_Lower"]] = 1  # Unter unterem Band -> Kaufen
        signals[self.df["Close"] > self.df["BB_Upper"]] = -1  # Über oberem Band -> Verkaufen
        return signals
    
    def _combined_signal(self) -> pd.Series:
        """Kombiniertes Signal aus allen Indikatoren"""
        signal_cols = ["Signal_SMA_Cross", "Signal_RSI", "Signal_MACD", "Signal_Bollinger"]
        weights = [0.3, 0.2, 0.3, 0.2]
        
        combined = pd.Series(0.0, index=self.df.index)
        for col, weight in zip(signal_cols, weights):
            combined += self.df[col] * weight
        
        # Signal-Thresholds
        result = pd.Series(0, index=self.df.index)
        result[combined > 0.3] = 1   # Starkes Kaufsignal
        result[combined < -0.3] = -1  # Starkes Verkaufssignal
        return result
    
    def get_latest_signal(self) -> dict:
        """Gibt das aktuellste Signal zurück"""
        if len(self.df) == 0:
            return {}
        
        latest = self.df.iloc[-1]
        ticker = latest.get("Ticker", "Unknown")
        return {
            "Ticker": ticker,
            "Company": get_company_name(ticker),
            "Price": latest["Close"],
            "SMA_Cross": latest.get("Signal_SMA_Cross", 0),
            "RSI": latest.get("Signal_RSI", 0),
            "MACD": latest.get("Signal_MACD", 0),
            "Bollinger": latest.get("Signal_Bollinger", 0),
            "Combined": latest.get("Signal_Combined", 0),
        }