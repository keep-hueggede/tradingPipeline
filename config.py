from dataclasses import dataclass
from typing import List, Dict

# Zuordnung von Börsen-Abkürzungen zu realen Firmennamen.
# Bei neuen Ticker-Symbolen bitte hier ergänzen.
COMPANY_NAMES: Dict[str, str] = {
    "AAPL": "Apple Inc.",
    "MSFT": "Microsoft Corporation",
    "GOOGL": "Alphabet Inc.",
    "AMZN": "Amazon.com Inc.",
    "TSLA": "Tesla Inc.",
    "NFLX": "Netflix Inc.",
    "META": "Meta Platforms Inc.",
    "NVDA": "NVIDIA Corporation",
    "AMD": "Advanced Micro Devices Inc.",
    "INTC": "Intel Corporation",
    "JPM": "JPMorgan Chase & Co.",
    "BAC": "Bank of America Corporation",
    "V": "Visa Inc.",
    "MA": "Mastercard Inc.",
    "DIS": "The Walt Disney Company",
    "KO": "The Coca-Cola Company",
    "PEP": "PepsiCo Inc.",
    "MCD": "McDonald's Corporation",
    "WMT": "Walmart Inc.",
    "PG": "Procter & Gamble Company",
    "GS": "Goldman Sachs Group Inc.",
    "XOM": "Exxon Mobil Corporation",
    "CVX": "Chevron Corporation",
    "JNJ": "Johnson & Johnson",
    "UNH": "UnitedHealth Group Inc.",
    "PFE": "Pfizer Inc.",
    "NKE": "Nike Inc.",
    "SBUX": "Starbucks Corporation",
    "BA": "The Boeing Company",
    "CRM": "Salesforce Inc.",
    "ORCL": "Oracle Corporation",
    "ADBE": "Adobe Inc.",
    "CSCO": "Cisco Systems Inc.",
    "QCOM": "Qualcomm Inc.",
    "T": "AT&T Inc.",
    "VZ": "Verizon Communications Inc.",
    "F": "Ford Motor Company",
    "GM": "General Motors Company",
    "GE": "GE Aerospace",
    "LIN": "Linde plc",
    "COST": "Costco Wholesale Corporation",
    "HD": "The Home Depot Inc.",
    "IBM": "International Business Machines Corporation",
    "LLY": "Eli Lilly and Company",
    "ABBV": "AbbVie Inc.",
    "MRK": "Merck & Co. Inc.",
    "NOW": "ServiceNow Inc.",
    "TSM": "Taiwan Semiconductor Manufacturing",
    "ASML": "ASML Holding N.V.",
    "SAP": "SAP SE",
    "SIE": "Siemens AG",
    "SAP.DE": "SAP SE (Frankfurt)",
    # ETFs & Anlageklassen für Diversifikation
    "SPY": "SPDR S&P 500 ETF Trust",
    "QQQ": "Invesco QQQ Trust",
    "EEM": "iShares MSCI Emerging Markets ETF",
    "VNQ": "Vanguard Real Estate ETF",
    "GLD": "SPDR Gold Shares",
    "BND": "Vanguard Total Bond Market ETF",
    "AGG": "iShares Core U.S. Aggregate Bond ETF",
}


def get_company_name(ticker: str) -> str:
    """Gibt den realen Firmennamen für ein Ticker-Symbol zurück (Fallback: Symbol)."""
    return COMPANY_NAMES.get(ticker, ticker)


def get_ticker_label(ticker: str) -> str:
    """Gibt einen Anzeigenamen in der Form 'Symbol - Firmenname' zurück."""
    name = get_company_name(ticker)
    if name == ticker:
        return ticker
    return f"{ticker} - {name}"


@dataclass
class TradingConfig:
    """Konfiguration für die Trading-Pipeline"""
    
    # Ticker-Symbole für die Analyse
    tickers: List[str] = None
    
    # Zeitraum für die Daten
    period: str = "1y"
    
    # Intervall für die Daten (1d, 1h, etc.)
    interval: str = "1d"
    
    # Technische Indikatoren
    sma_short: int = 20
    sma_long: int = 50
    ema_short: int = 12
    ema_long: int = 26
    rsi_period: int = 14
    bollinger_period: int = 20
    bollinger_std: int = 2
    sma_trend: int = 200
    
    # Strategie-Steuerung
    use_parkinson_volatility: bool = True   # Robuste Vola via High/Low statt Close-to-Close
    max_weight_aggressive: float = 0.40     # Max. Einzelposition im Aggressiv-Portfolio
    
    # Backtest-Realismus (Modellannahmen)
    cash_interest_rate: float = 0.025       # p.a. Zins auf nicht investiertes Cash
    order_fee: float = 1.50                 # EUR Flat-Gebühr pro Kaufauftrag (Sparplan)
    spread_pct: float = 0.001               # 0.1 % Spread auf Käufe/Dividenden-Reinvest
    tax_rate: float = 0.26375               # Abgeltungssteuer + Soli auf Gewinne/Dividenden
    
    # Longfrist-Split (Glidepath)
    split_balanced: float = 0.25            # Ausgewogen-Anteil (konstant)
    split_aggressive_max: float = 0.45      # Aggressiv-Anteil bei sehr langem Horizont
    split_aggressive_min: float = 0.05      # Aggressiv-Anteil bei kurzem Horizont
    split_aggressive_decay: float = 0.015   # Abbau pro Jahr Restlaufzeit
    
    # Ausgabe-Verzeichnis
    output_dir: str = "output"
    
    # Hintergrund-Aktualisierung
    refresh_interval_seconds: int = 300  # 5 Minuten
    data_history_period: str = "5m"      # Aktuellere Daten für Live-View
    
    # Webserver
    host: str = "0.0.0.0"
    port: int = 8050
    
    def __post_init__(self):
        if self.tickers is None:
            # Diversifizierte Anlageklassen: Aktien (US), Gold, Anleihen, EM
            self.tickers = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA",
                            "GLD", "BND", "EEM", "VNQ"]


config = TradingConfig()