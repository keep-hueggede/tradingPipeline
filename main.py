import os
import pandas as pd
from config import config, get_company_name
from data_loader import DataLoader
from indicators import TechnicalIndicators
from signals import SignalGenerator
from visualization import Visualizer


def run_pipeline():
    """Führt die gesamte Marktanalyse-Pipeline aus"""
    print("=" * 60)
    print("MARKTANALYSE-PIPELINE")
    print("=" * 60)
    
    # Output-Verzeichnis erstellen
    os.makedirs(config.output_dir, exist_ok=True)
    
    # 1. Daten laden
    print("\n[1/4] Lade Marktdaten...")
    loader = DataLoader()
    raw_data = loader.load_all()
    
    if not raw_data:
        print("Keine Daten geladen!")
        return
    
    # 2. Technische Indikatoren berechnen
    print("\n[2/4] Berechne technische Indikatoren...")
    processed_data = {}
    for ticker, df in raw_data.items():
        print(f"  Verarbeite {ticker}...")
        indicator = TechnicalIndicators(df)
        processed_data[ticker] = indicator.add_all()
    
    # 3. Signale generieren
    print("\n[3/4] Generiere Handelssignale...")
    for ticker, df in processed_data.items():
        signal_gen = SignalGenerator(df)
        processed_data[ticker] = signal_gen.generate_all()
    
    # 4. Visualisierung
    print("\n[4/4] Erstelle Visualisierungen...")
    viz = Visualizer()
    
    for ticker, df in processed_data.items():
        print(f"  Erstelle Diagramme für {ticker}...")
        viz.plot_price_with_indicators(df, ticker)
        viz.plot_signals(df, ticker)
        viz.plot_volume(df, ticker)
        
        # Daten speichern
        filepath = os.path.join(config.output_dir, f"{ticker}_data.csv")
        df.to_csv(filepath)
        print(f"  Daten gespeichert: {filepath}")
    
    # Dashboard erstellen
    viz.create_summary_dashboard(processed_data)
    
    # Zusammenfassung ausgeben
    print("\n" + "=" * 60)
    print("ZUSAMMENFASSUNG")
    print("=" * 60)
    
    for ticker, df in processed_data.items():
        signal_gen = SignalGenerator(df)
        latest = signal_gen.get_latest_signal()
        print(f"\n{ticker} ({get_company_name(ticker)}):")
        print(f"  Aktueller Preis: {latest.get('Price', 'N/A'):.2f}")
        print(f"  Signal (Kombiniert): {latest.get('Combined', 0)}")
        if latest.get('Combined', 0) == 1:
            print("  -> KAUFEN")
        elif latest.get('Combined', 0) == -1:
            print("  -> VERKAUFEN")
        else:
            print("  -> HALTEN")
    
    print("\n" + "=" * 60)
    print(f"Pipeline abgeschlossen! Daten im Verzeichnis: {config.output_dir}")
    print("=" * 60)


if __name__ == "__main__":
    run_pipeline()