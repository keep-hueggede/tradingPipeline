import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import os
from config import config, get_ticker_label


class Visualizer:
    """Visualisiert Marktdaten und Handelssignale"""
    
    def __init__(self, output_dir: str = None):
        self.output_dir = output_dir or config.output_dir
        os.makedirs(self.output_dir, exist_ok=True)
    
    def plot_price_with_indicators(self, df: pd.DataFrame, ticker: str):
        """Erstellt Preisdiagramm mit Indikatoren"""
        fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)
        
        # Preis und gleitende Durchschnitte
        axes[0].plot(df.index, df["Close"], label="Close", linewidth=1.5)
        axes[0].plot(df.index, df["SMA_Short"], label=f"SMA {config.sma_short}", alpha=0.7)
        axes[0].plot(df.index, df["SMA_Long"], label=f"SMA {config.sma_long}", alpha=0.7)
        axes[0].fill_between(df.index, df["BB_Upper"], df["BB_Lower"], alpha=0.2, label="Bollinger")
        axes[0].set_ylabel("Preis")
        axes[0].set_title(f"{get_ticker_label(ticker)} - Preisanalyse")
        axes[0].legend(loc="upper left")
        axes[0].grid(True, alpha=0.3)
        
        # RSI
        axes[1].plot(df.index, df["RSI"], label="RSI", color="purple")
        axes[1].axhline(y=30, color="g", linestyle="--", alpha=0.5, label="Überverkauft")
        axes[1].axhline(y=70, color="r", linestyle="--", alpha=0.5, label="Überkauft")
        axes[1].set_ylabel("RSI")
        axes[1].set_ylim(0, 100)
        axes[1].legend(loc="upper left")
        axes[1].grid(True, alpha=0.3)
        
        # MACD
        axes[2].plot(df.index, df["MACD"], label="MACD", color="blue")
        axes[2].plot(df.index, df["MACD_Signal"], label="Signal", color="red")
        axes[2].bar(df.index, df["MACD_Histogram"], label="Histogram", alpha=0.3)
        axes[2].set_ylabel("MACD")
        axes[2].set_xlabel("Datum")
        axes[2].legend(loc="upper left")
        axes[2].grid(True, alpha=0.3)
        
        axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
        plt.xticks(rotation=45)
        
        filepath = os.path.join(self.output_dir, f"{ticker}_analysis.png")
        plt.tight_layout()
        plt.savefig(filepath, dpi=150)
        plt.close()
        print(f"Diagramm gespeichert: {filepath}")
        return filepath
    
    def plot_signals(self, df: pd.DataFrame, ticker: str):
        """Erstellt Diagramm mit Handelssignalen"""
        fig, ax = plt.subplots(figsize=(14, 6))
        
        ax.plot(df.index, df["Close"], label="Close", linewidth=1.5)
        
        # Kaufsignale
        buy_signals = df[df["Signal_Combined"] == 1]
        ax.scatter(buy_signals.index, buy_signals["Close"], 
                   marker="^", color="g", s=100, label="Kaufen", zorder=5)
        
        # Verkaufssignale
        sell_signals = df[df["Signal_Combined"] == -1]
        ax.scatter(sell_signals.index, sell_signals["Close"], 
                   marker="v", color="r", s=100, label="Verkaufen", zorder=5)
        
        ax.set_title(f"{get_ticker_label(ticker)} - Handelssignale")
        ax.set_ylabel("Preis")
        ax.set_xlabel("Datum")
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
        plt.xticks(rotation=45)
        
        filepath = os.path.join(self.output_dir, f"{ticker}_signals.png")
        plt.tight_layout()
        plt.savefig(filepath, dpi=150)
        plt.close()
        print(f"Signal-Diagramm gespeichert: {filepath}")
        return filepath
    
    def plot_volume(self, df: pd.DataFrame, ticker: str):
        """Erstellt Volumen-Diagramm"""
        fig, ax = plt.subplots(figsize=(14, 4))
        
        colors = ["g" if df["Close"].iloc[i] >= df["Open"].iloc[i] else "r" 
                  for i in range(len(df))]
        ax.bar(df.index, df["Volume"], color=colors, alpha=0.6, label="Volumen")
        ax.plot(df.index, df["Volume_SMA"], label="Volume SMA 20", color="blue")
        
        ax.set_title(f"{get_ticker_label(ticker)} - Volumen")
        ax.set_ylabel("Volumen")
        ax.set_xlabel("Datum")
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
        plt.xticks(rotation=45)
        
        filepath = os.path.join(self.output_dir, f"{ticker}_volume.png")
        plt.tight_layout()
        plt.savefig(filepath, dpi=150)
        plt.close()
        print(f"Volumen-Diagramm gespeichert: {filepath}")
        return filepath
    
    def create_summary_dashboard(self, all_data: dict):
        """Erstellt ein Zusammenfassungs-Dashboard für alle Ticker"""
        n_tickers = len(all_data)
        fig, axes = plt.subplots(n_tickers, 1, figsize=(14, 4 * n_tickers))
        
        if n_tickers == 1:
            axes = [axes]
        
        for ax, (ticker, df) in zip(axes, all_data.items()):
            ax.plot(df.index, df["Close"], label="Close", linewidth=1.5)
            ax.plot(df.index, df["SMA_Short"], label="SMA Short", alpha=0.7)
            ax.plot(df.index, df["SMA_Long"], label="SMA Long", alpha=0.7)
            
            buy_signals = df[df["Signal_Combined"] == 1]
            sell_signals = df[df["Signal_Combined"] == -1]
            ax.scatter(buy_signals.index, buy_signals["Close"], 
                       marker="^", color="g", s=80, label="Kaufen", zorder=5)
            ax.scatter(sell_signals.index, sell_signals["Close"], 
                       marker="v", color="r", s=80, label="Verkaufen", zorder=5)
            
            ax.set_title(f"{get_ticker_label(ticker)}")
            ax.legend(loc="upper left")
            ax.grid(True, alpha=0.3)
        
        filepath = os.path.join(self.output_dir, "dashboard.png")
        plt.tight_layout()
        plt.savefig(filepath, dpi=150)
        plt.close()
        print(f"Dashboard gespeichert: {filepath}")
        return filepath