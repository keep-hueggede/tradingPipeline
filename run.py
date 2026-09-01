import argparse
import sys
from config import config


def run_pipeline_once():
    """Führt die Marktanalyse einmalig aus (offline-Modus)"""
    from main import run_pipeline
    run_pipeline()


def run_backtest(amount=None, years=None):
    """Führt den Backtest mit monatlichen Einzahlungen aus"""
    from backtest import run_backtest as execute_backtest
    execute_backtest(amount_monthly=amount, years=years)


def main():
    parser = argparse.ArgumentParser(
        description="Trading Pipeline - Marktanalyse & Investmentstrategien"
    )
    parser.add_argument(
        "--mode",
        choices=["web", "pipeline", "backtest"],
        default="web",
        help="Betriebsmodus: 'web' startet den Webserver, 'pipeline' führt einmalige Analyse aus, "
             "'backtest' simuliert historische monatliche Einzahlungen"
    )
    parser.add_argument(
        "--host",
        default=None,
        help=f"Bind-Adresse des Webservers (Standard: {config.host})"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help=f"Port des Webservers (Standard: {config.port})"
    )
    parser.add_argument(
        "--refresh",
        type=int,
        default=None,
        help="Automatisches Aktualisierungsintervall in Sekunden"
    )
    parser.add_argument(
        "--amount",
        type=float,
        default=200.0,
        help="Monatlicher Sparbetrag für den Backtest in EUR (Standard: 200)"
    )
    parser.add_argument(
        "--years",
        type=int,
        default=5,
        help="Rückblick-Zeitraum für den Backtest in Jahren (Standard: 5)"
    )
    
    args = parser.parse_args()
    
    if args.refresh:
        config.refresh_interval_seconds = args.refresh
    
    if args.mode == "pipeline":
        run_pipeline_once()
    elif args.mode == "backtest":
        run_backtest(amount=args.amount, years=args.years)
    else:
        from app import run_server
        run_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()