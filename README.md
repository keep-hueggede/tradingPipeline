# Trading Pipeline

Marktanalyse & Investmentstrategien für Tradingszwecke. Die Pipeline lädt Aktienkurse, berechnet technische Indikatoren und Handelssignale und stellt ein interaktives Webinterface mit Investmentstrategien bereit.

## Funktionen

- **Marktanalyse**: Laden von Aktienkursen (Yahoo Finance), Berechnung von SMA, EMA, RSI, MACD, Bollinger Bänder, ATR und Volumen-Indikatoren
- **Handelssignale**: Automatische Kauf-/Verkaufssignale basierend auf mehreren Indikatoren
- **Investmentstrategien**: Low/Medium/High Risk-Strategien für einen frei wählbaren Betrag
- **Backtest**: Historische Simulation monatlicher Einzahlungen über wählbaren Zeitraum (im Webinterface)
- **Webinterface**: Interaktive Charts und Strategie-Auswertung im Browser
- **Live-Aktualisierung**: Hintergrund-Update der Daten in konfigurierbarem Intervall
- **Ausführbar ohne Python**: Windows- und Linux-Binaries via PyInstaller

## Schnellstart (Lokale Entwicklung)

### 1. Abhängigkeiten installieren

```bash
pip install -r requirements.txt
```

### 2. Webserver starten

```bash
python run.py
```

Danach im Browser öffnen: **http://localhost:8050**

Für die reine Einmal-Analyse (ohne Webinterface):

```bash
python run.py --mode pipeline
```

### CLI-Optionen

```
--mode web|pipeline|backtest   Betriebsmodus (Standard: web)
--host <Adresse>               Bind-Adresse (Standard: 0.0.0.0)
--port <Port>                  Port (Standard: 8050)
--refresh <Sekunden>           Auto-Aktualisierungsintervall
--amount <EUR>                 Monatsbetrag für den Backtest (Standard: 200)
--years <Jahre>                Zeitraum für den Backtest (Standard: 5)
```

CLI-Backtest (Ergebnisse in `output/backtest_monthly.csv` und `output/backtest.png`):

```bash
python run.py --mode backtest --amount 200 --years 5
```

Beispiel mit 60-Sekunden-Update auf Port 9000:

```bash
python run.py --refresh 60 --port 9000
```

## Webinterface

- **Marktübersicht**: Klickbare Ticker-Kacheln (Kurs in Handelswährung, Tagesänderung, Signal) zum schnellen Chart-Wechsel
- **Investmentbetrag**: Betrag eingeben und "Berechnen" klicken → 3 Strategien (Konservativ/Ausgewogen/Agressiv) mit Allokation je Aktie inkl. Cash-Anteil
- **Backtest**: Monatsbetrag und Zeitraum wählen → Diagramm, Kennzahlen (Endstand inkl. nach Steuern, Gewinn, Gesamtrendite, p.a., Max. Drawdown, Sortino), Monatstabelle und CSV-Export
- **Glidepath**: Anlagehorizont (0–40 Jahre) wählen → dynamische Aufteilung zwischen konservativ/ausgewogen/aggressiv
- **Charts**: Ticker per Dropdown wählen → Preis-, RSI- und MACD-Diagramme; Overlays (SMA, Bollinger, Signale) einzeln zuschaltbar
- **Signale**: Live-Tabelle mit KAUFEN/VERKAUFEN/HALTEN für alle Ticker; Indikatoren pro Ticker aufklappbar
- **Navigation**: Sticky-Unternavigation springt zu Übersicht, Investieren, Backtest und Charts
- **Auto-Update**: Daten werden automatisch im Hintergrund aktualisiert; Status und manueller Refresh in der Kopfzeile

## Als Standalone-Binary ausführen (ohne Python)

### Windows

Im `dist`-Ordner liegt bereits `TradingPipeline.exe`. Start: Doppelklick oder

```bash
TradingPipeline.exe
```

### Linux

Binary aus `dist/TradingPipeline` starten:

```bash
./dist/TradingPipeline
```

## Build (eigene Binaries erzeugen)

Der Build erzeugt eine einzelne ausführbare Datei, die keine Python-Installation benötigt.

### Windows

```bash
build_windows.bat
```

Ergebnis: `dist/TradingPipeline.exe`

### Linux

```bash
chmod +x build_linux.sh
./build_linux.sh
```

Ergebnis: `dist/TradingPipeline`

> **Hinweis Linux**: Ein Executable ist nur auf der gleichen oder kompatiblen Linux-Distribution ausführbar. Für eine vollständig eigenständige Distribution kann das Binary direkt kopiert werden.

## Betrieb auf dem Server (dagobert.rwx-dev.de)

```
Browser --HTTPS--> Apache (Reverse-Proxy) --> thaddaeus (waitress, 127.0.0.1:8050)
```

Die App läuft als Systemdienst unter eigenem Nutzer und lauscht nur auf
`127.0.0.1`; nach außen spricht nur Apache mit HTTPS. Vorlagen liegen in `deploy/`.

### Releases

Ein Versions-Tag führt die Tests aus, baut das Linux-Binary (unter Debian 12,
läuft auf Servern mit glibc 2.36 oder neuer), prüft per `/api/health`, dass es startet,
und veröffentlicht ein GitHub-Release mit `thaddaeus` und `SHA256SUMS`
(`.github/workflows/release.yml`):

```bash
git tag v1.0.0 && git push keep-huegge@github v1.0.0
```

### Einmalige Einrichtung (als root)

Voraussetzung: DNS-Eintrag für `dagobert.rwx-dev.de` zeigt auf den Server.

```bash
# Nutzer und Verzeichnis
useradd --system --home /var/www/dagobert.rwx-dev.de --shell /usr/sbin/nologin dagobert
mkdir -p /var/www/dagobert.rwx-dev.de && chown dagobert: /var/www/dagobert.rwx-dev.de

# Dienst und Update-Skript
cp deploy/dagobert.service /etc/systemd/system/ && systemctl daemon-reload
install -m 755 deploy/dagobert-update.sh /usr/local/bin/dagobert-update
dagobert-update                 # lädt das neueste Release und startet den Dienst
systemctl enable dagobert

# Apache mit HTTPS
a2enmod ssl headers proxy proxy_http deflate http2
certbot certonly --apache -d dagobert.rwx-dev.de
cp deploy/dagobert.rwx-dev.de.conf /etc/apache2/sites-available/
a2ensite dagobert.rwx-dev.de && apachectl configtest && systemctl reload apache2
```

### Updates

```bash
sudo dagobert-update --check   # installierte und neueste Version anzeigen
sudo dagobert-update           # neueste Version installieren
sudo dagobert-update v1.0.0    # bestimmte Version (auch zurück)
```

Das Skript lädt das Binary aus dem Release, prüft die SHA-256-Summe, behält das
alte Binary als `.bak`, startet den Dienst neu und wartet auf `/api/health`.
Kommt der Dienst nicht hoch, wird das alte Binary automatisch zurückgespielt.
Die installierte Version steht in `.release` im Anwendungsverzeichnis.
Anpassbar in `/etc/default/dagobert-update` (z.B. `APP_DIR`, `HEALTH_URL`).

Optional automatisch jede Nacht:

```bash
sudo cp deploy/dagobert-update.service deploy/dagobert-update.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now dagobert-update.timer
```

Logs: `journalctl -u dagobert -f`

## Konfiguration

Alle Parameter in `config.py`:

| Parameter | Standard | Beschreibung |
|-----------|----------|--------------|
| `tickers` | SPY, QQQ, AAPL, MSFT, NVDA, TSLA, GLD, BND, EEM, VNQ | Zu analysierende Symbole (aktien, ETFs, Gold, Anleihen) |
| `sma_long` | 50 | Gleitender Durchschnitt (lang) |
| `sma_trend` | 200 | SMA-200 (Übergeordneter Trend für die Signalstärke) |
| `use_parkinson_volatility` | True | Volatilität über Parkinson (High/Low) statt Close-to-Close |
| `max_weight_aggressive` | 0.40 | Obergrenze je Einzeltitel in der aggressiven Strategie |
| `cash_interest_rate` | 0.025 | Tageszins p.a. auf nicht investiertes Kapital im Backtest |
| `order_fee` | 1.50 | Sparplan-Flatgebühr (EUR) pro Strategie und Monat |
| `spread_pct` | 0.001 | Spread-Abschlag (0,1 %) auf Käufe/Dividenden-Reinvest |
| `tax_rate` | 0.26375 | Abgeltungsteuer (26,375 %) auf Gewinne im Endstand |
| `split_balanced` | 0.25 | Glidepath: konstant 25 % in die ausgewogene Strategie |
| `split_aggressive_max/_min` | 0.45 / 0.05 | Glidepath: aggressiver Anteil bei 0 bis 40 Jahren Horizont |
| `split_aggressive_decay` | 0.015 | Glidepath: Verfall pro Jahr bis zum Mindestanteil |
| `period` | 1y | Datenzeitraum |
| `interval` | 1d | Datenintervall |
| `refresh_interval_seconds` | 300 | Auto-Update-Intervall (5 Min.) |
| `host` | 0.0.0.0 | Bind-Adresse (0.0.0.0 = im Netz erreichbar) |
| `port` | 8050 | Webserver-Port |

## Projektstruktur

```
TradingPipeline/
├── config.py           # Konfiguration
├── data_loader.py      # Datenladen (Yahoo Finance)
├── indicators.py       # Technische Indikatoren
├── signals.py          # Handelssignale
├── strategies.py       # Investmentstrategien
├── data_manager.py     # Hintergrund-Datenverwaltung
├── backtest.py         # Historische Backtest-Simulation
├── visualization.py    # Matplotlib-Diagramme
├── app.py              # Dash-Webinterface
├── assets/             # Design-System (style.css), Logo und Favicons
├── main.py             # Einmal-Analyse
├── run.py              # CLI-Einstiegspunkt
├── build.spec          # PyInstaller-Build-Spezifikation
├── build_windows.bat   # Windows-Build-Skript
├── build_linux.sh      # Linux-Build-Skript
├── requirements.txt    # Python-Abhängigkeiten
├── deploy/             # systemd-Units, Update-Skript, Apache-vhost
├── .github/workflows/  # CI und Releases
└── dist/               # Erzeugte Binaries
```

## Hinweis

Diese Software dient der technischen Analyse und stellt keine Anlageberatung dar. Handel mit Wertpapieren birgt Verlustrisiken.
