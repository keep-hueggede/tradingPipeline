import threading
import time
from datetime import datetime
from typing import Dict, Optional

import pandas as pd

from config import config
from data_loader import DataLoader
from fx import EurConverter, load_eurusd
from indicators import TechnicalIndicators
from signals import SignalGenerator
from strategies import StrategyEngine


class DataManager:
    """Verwaltet die Marktdaten und aktualisiert sie im Hintergrund"""
    
    def __init__(self, refresh_interval: Optional[int] = None):
        self.refresh_interval = refresh_interval or config.refresh_interval_seconds
        
        # Thread-sichere Datenhaltung
        self._lock = threading.RLock()
        self._data: Dict[str, pd.DataFrame] = {}
        self._strategy_engine: Optional[StrategyEngine] = None
        self._fx = EurConverter(None)
        self._last_update: Optional[datetime] = None
        self._last_error: Optional[str] = None
        self._is_loading = False
        
        # Hintergrund-Thread
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
    
    def _process_data(self, raw_data: Dict[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
        """Führt Indikatoren- und Signal-Berechnung durch"""
        processed: Dict[str, pd.DataFrame] = {}
        for ticker, df in raw_data.items():
            indicator = TechnicalIndicators(df)
            df = indicator.add_all()
            signal_gen = SignalGenerator(df)
            processed[ticker] = signal_gen.generate_all()
        return processed
    
    def load_initial(self) -> None:
        """Lädt die Daten einmalig beim Start"""
        print("[DataManager] Lade initiale Marktdaten...")
        loader = DataLoader()
        raw_data = loader.load_all()
        
        if not raw_data:
            print("[DataManager] Warnung: Keine Daten geladen!")
            with self._lock:
                self._last_error = "Keine Daten von Yahoo Finance erhalten"
            return
        
        processed = self._process_data(raw_data)
        fx = EurConverter(load_eurusd(period="1mo"))
        
        with self._lock:
            self._data = processed
            self._strategy_engine = StrategyEngine(processed)
            if fx.available or not self._fx.available:
                self._fx = fx
            self._last_update = datetime.now()
            self._last_error = None
        
        print(f"[DataManager] Initiale Daten geladen ({len(processed)} Ticker)")
    
    def refresh(self) -> bool:
        """Aktualisiert die Marktdaten einmalig"""
        if self._is_loading:
            return False
        
        self._is_loading = True
        try:
            print(f"[DataManager] Aktualisiere Daten ({datetime.now().strftime('%H:%M:%S')})...")
            loader = DataLoader()
            raw_data = loader.load_all()
            
            if not raw_data:
                print("[DataManager] Aktualisierung fehlgeschlagen - keine Daten")
                with self._lock:
                    self._last_error = "Keine Daten von Yahoo Finance erhalten"
                return False
            
            processed = self._process_data(raw_data)
            fx = EurConverter(load_eurusd(period="1mo"))
            
            with self._lock:
                self._data = processed
                self._strategy_engine = StrategyEngine(processed)
                if fx.available or not self._fx.available:
                    self._fx = fx
                self._last_update = datetime.now()
                self._last_error = None
            
            print("[DataManager] Daten aktualisiert")
            return True
        except Exception as e:
            print(f"[DataManager] Fehler bei Aktualisierung: {e}")
            with self._lock:
                self._last_error = str(e)
            return False
        finally:
            self._is_loading = False
    
    def start_background_refresh(self) -> None:
        """Startet den Hintergrund-Thread für periodische Aktualisierung"""
        if self._thread and self._thread.is_alive():
            return
        
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._background_loop, daemon=True)
        self._thread.name = "data-refresh"
        self._thread.start()
        print(f"[DataManager] Hintergrund-Aktualisierung gestartet "
              f"(Intervall: {self.refresh_interval}s)")
    
    def stop_background_refresh(self) -> None:
        """Stoppt den Hintergrund-Thread"""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)
        print("[DataManager] Hintergrund-Aktualisierung gestoppt")
    
    def _background_loop(self) -> None:
        """Hintergrund-Schleife: lädt fehlende Daten sofort, danach periodisch."""
        if not self._stop_event.is_set():
            with self._lock:
                has_data = bool(self._data)
            if not has_data:
                self.refresh()

        while not self._stop_event.is_set():
            # Warten mit Intervall-Unterbrechung
            waited = 0
            while waited < self.refresh_interval and not self._stop_event.is_set():
                time.sleep(1)
                waited += 1
            
            if not self._stop_event.is_set():
                self.refresh()
    
    def get_data(self) -> Dict[str, pd.DataFrame]:
        """Gibt thread-sichere Kopie der Daten zurück"""
        with self._lock:
            return {ticker: df.copy() for ticker, df in self._data.items()}
    
    def get_strategy_engine(self) -> StrategyEngine:
        """Gibt den aktuellen Strategy-Engine zurück"""
        with self._lock:
            return self._strategy_engine
    
    def get_fx(self) -> EurConverter:
        """Umrechner in EUR mit dem zuletzt geladenen EUR/USD-Kurs"""
        with self._lock:
            return self._fx
    
    def get_last_update(self) -> Optional[datetime]:
        """Gibt den Zeitpunkt der letzten Aktualisierung zurück"""
        with self._lock:
            return self._last_update
    
    def get_status(self) -> dict:
        """Gibt den Status des DataManager zurück"""
        with self._lock:
            return {
                "last_update": self._last_update.strftime("%Y-%m-%d %H:%M:%S") if self._last_update else "Noch keine Daten",
                "last_update_at": self._last_update,
                "last_error": self._last_error,
                "num_tickers": len(self._data),
                "is_loading": self._is_loading,
                "refresh_interval": self.refresh_interval,
                "is_running": self._thread is not None and self._thread.is_alive()
            }