import pandas as pd
import ta
from config import config


class TechnicalIndicators:
    """Berechnet technische Indikatoren für die Marktanalyse"""
    
    def __init__(self, df: pd.DataFrame):
        self.df = df.copy()
    
    def add_all(self) -> pd.DataFrame:
        """Fügt alle technischen Indikatoren hinzu"""
        self.add_moving_averages()
        self.add_rsi()
        self.add_macd()
        self.add_bollinger_bands()
        self.add_atr()
        self.add_volume_indicators()
        return self.df
    
    def add_moving_averages(self):
        """Berechnet gleitende Durchschnitte"""
        self.df["SMA_Short"] = ta.trend.sma_indicator(self.df["Close"], window=config.sma_short)
        self.df["SMA_Long"] = ta.trend.sma_indicator(self.df["Close"], window=config.sma_long)
        self.df["SMA_200"] = ta.trend.sma_indicator(self.df["Close"], window=config.sma_trend)
        self.df["EMA_Short"] = ta.trend.ema_indicator(self.df["Close"], window=config.ema_short)
        self.df["EMA_Long"] = ta.trend.ema_indicator(self.df["Close"], window=config.ema_long)
    
    def add_rsi(self):
        """Berechnet RSI (Relative Strength Index)"""
        self.df["RSI"] = ta.momentum.rsi(self.df["Close"], window=config.rsi_period)
    
    def add_macd(self):
        """Berechnet MACD"""
        macd = ta.trend.MACD(self.df["Close"])
        self.df["MACD"] = macd.macd()
        self.df["MACD_Signal"] = macd.macd_signal()
        self.df["MACD_Histogram"] = macd.macd_diff()
    
    def add_bollinger_bands(self):
        """Berechnet Bollinger Bänder"""
        bollinger = ta.volatility.BollingerBands(
            self.df["Close"], 
            window=config.bollinger_period, 
            window_dev=config.bollinger_std
        )
        self.df["BB_Upper"] = bollinger.bollinger_hband()
        self.df["BB_Lower"] = bollinger.bollinger_lband()
        self.df["BB_Middle"] = bollinger.bollinger_mavg()
        self.df["BB_Width"] = bollinger.bollinger_wband()
    
    def add_atr(self):
        """Berechnet ATR (Average True Range)"""
        self.df["ATR"] = ta.volatility.average_true_range(
            self.df["High"], self.df["Low"], self.df["Close"]
        )
    
    def add_volume_indicators(self):
        """Berechnet Volumen-Indikatoren"""
        self.df["OBV"] = ta.volume.on_balance_volume(self.df["Close"], self.df["Volume"])
        self.df["Volume_SMA"] = self.df["Volume"].rolling(window=20).mean()