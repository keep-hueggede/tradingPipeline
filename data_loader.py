import yfinance as yf
import pandas as pd
from typing import Dict, Optional
from config import config


class DataLoader:
    """Lädt Marktdaten von Yahoo Finance"""
    
    def __init__(self, tickers: Optional[list] = None, period: str = None, interval: str = None):
        self.tickers = tickers or config.tickers
        self.period = period or config.period
        self.interval = interval or config.interval
    
    def load_single(self, ticker: str) -> pd.DataFrame:
        """Lädt Daten für ein einzelnes Ticker"""
        print(f"Lade Daten für {ticker}...")
        stock = yf.Ticker(ticker)
        df = stock.history(period=self.period, interval=self.interval)
        df["Ticker"] = ticker
        return df
    
    def load_all(self) -> Dict[str, pd.DataFrame]:
        """Lädt Daten für alle Ticker"""
        data = {}
        for ticker in self.tickers:
            try:
                data[ticker] = self.load_single(ticker)
            except Exception as e:
                print(f"Fehler beim Laden von {ticker}: {e}")
        return data
    
    def load_combined(self) -> pd.DataFrame:
        """Lädt und kombiniert Daten aller Ticker"""
        data = self.load_all()
        combined = pd.concat(data.values(), axis=0)
        return combined
    
    @staticmethod
    def save_to_csv(df: pd.DataFrame, filepath: str):
        """Speichert DataFrame als CSV"""
        df.to_csv(filepath)
        print(f"Daten gespeichert: {filepath}")