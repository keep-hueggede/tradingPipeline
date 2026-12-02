# -*- coding: utf-8 -*-
"""Fundamentalkennzahlen – rein über die kostenlose yfinance .info-Schnittstelle.

Keine API-Keys, keine zusätzlichen Abhängigkeiten. Die Abfragen werden mit
TTL gecacht, damit das 5-Minuten-Refresh von Yahoo nicht überlastet wird.
Fehlende/fehlerhafte Werte (z. B. bei ETFs ohne KGV/Marktkapitalisierung)
werden als None behandelt und im UI als „–“ angezeigt.
"""

from __future__ import annotations

import threading
import time
from typing import Dict, List, Optional

import yfinance as yf

# TTL: Fundamentaldaten ändern sich langsam, 30 Minuten sind ausreichend.
CACHE_TTL_SECONDS: float = 30 * 60

# Felder, die wir aus yfinance .info ziehen, mit Anzeige-Label und Formatierung.
# fmt: off
FIELDS: List[Dict[str, object]] = [
    {"key": "longName",          "label": "Unternehmen",   "kind": "text",     "group": "profil"},
    {"key": "sector",            "label": "Branche",       "kind": "text",     "group": "profil"},
    {"key": "industry",          "label": "Industrie",     "kind": "text",     "group": "profil"},
    {"key": "marketCap",         "label": "Marktkap.",     "kind": "currency", "group": "bewertung"},
    {"key": "trailingPE",        "label": "KGV (ttm)",     "kind": "float1",   "group": "bewertung"},
    {"key": "forwardPE",         "label": "KGV (Forward)", "kind": "float1",   "group": "bewertung"},
    {"key": "priceToBook",       "label": "Kurs/Buchwert", "kind": "float2",   "group": "bewertung"},
    {"key": "priceToSalesTrailing12Months", "label": "Kurs/Umsatz", "kind": "float2", "group": "bewertung"},
    {"key": "dividendYield",     "label": "Div.-Rendite",  "kind": "pctpoints", "group": "bewertung"},
    {"key": "payoutRatio",       "label": "Ausschüttung",  "kind": "percent",  "group": "bewertung"},
    {"key": "trailingEps",       "label": "EPS (ttm)",     "kind": "float2",   "group": "bewertung"},
    {"key": "profitMargins",     "label": "Gewinnmarge",   "kind": "percent",  "group": "profit"},
    {"key": "returnOnEquity",    "label": "ROE",           "kind": "percent",  "group": "profit"},
    {"key": "beta",              "label": "Beta (5J)",     "kind": "float2",   "group": "risiko"},
    {"key": "debtToEquity",      "label": "Schulden/EK",   "kind": "float2",   "group": "risiko"},
    {"key": "currentRatio",      "label": "Liquidität",    "kind": "float2",   "group": "risiko"},
    {"key": "fiftyTwoWeekHigh",  "label": "52W-Hoch",      "kind": "currency", "group": "risiko"},
    {"key": "fiftyTwoWeekLow",   "label": "52W-Tief",      "kind": "currency", "group": "risiko"},
]
# fmt: on


class _Cache:
    """Threadsicherer TTL-Cache für yfinance .info-Ergebnisse."""

    def __init__(self, ttl: float):
        self.ttl = ttl
        self._data: Dict[str, tuple] = {}
        self._lock = threading.Lock()

    def get(self, key: str):
        """Liefert (data, age) oder None wenn nicht (mehr) gültig."""
        with self._lock:
            hit = self._data.get(key)
        if hit is None:
            return None
            # (unerreichbar, da oben get-check)
        cached_at, value = hit
        if time.monotonic() - cached_at > self.ttl:
            return None
        return value

    def set(self, key: str, value: dict) -> None:
        with self._lock:
            self._data[key] = (time.monotonic(), value)


_cache = _Cache(CACHE_TTL_SECONDS)


def _num(value: float, decimals: int = 2) -> str:
    """Zahl mit deutschem Tausenderpunkt und Dezimalkomma."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "\u00a0").replace(".", ",").replace("\u00a0", ".")


def _fmt(value: Optional[float], kind: str, symbol: str = "€") -> str:
    """Formatiert einen Wert entsprechend seiner Art; None -> '–'."""
    if value is None:
        return "–"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if kind == "currency":
        if abs(v) >= 1e12:
            return f"{_num(v / 1e12)} Bio. {symbol}"
        if abs(v) >= 1e9:
            return f"{_num(v / 1e9)} Mrd. {symbol}"
        if abs(v) >= 1e6:
            return f"{_num(v / 1e6)} Mio. {symbol}"
        return f"{_num(v)} {symbol}"
    if kind == "percent":
        return f"{_num(v * 100)} %"
    if kind == "pctpoints":
        # yfinance liefert dividendYield bereits in Prozentpunkten (z. B. 0.34 = 0.34 %)
        return f"{_num(v)} %"
    if kind == "float1":
        return _num(v, 1)
    if kind == "float2":
        return _num(v, 2)
    return str(value)


def _fetch_info(ticker: str) -> dict:
    """Holt die .info-Kennzahlen eines Tickers, nie werfend."""
    try:
        return yf.Ticker(ticker).info
    except Exception:
        return {}


def get_fundamentals(ticker: str, name_fallback: Optional[str] = None,
                     symbol: str = "€") -> List[dict]:
    """Liefert die Fundamentalkennzahlen für einen Ticker als Liste von {label, value}.

    Ergebnisse werden gecacht. Bei Fehlern wird eine Liste mit dem Default
    („–“-Werten) zurückgegeben, damit das Dashboard nie abbricht.
    """
    cached = _cache.get(ticker)
    if cached is not None:
        info = cached
    else:
        info = _fetch_info(ticker)
        _cache.set(ticker, info)

    rows: List[dict] = []
    for f in FIELDS:
        label = f["label"]
        raw = info.get(f["key"]) if isinstance(info, dict) else None
        rows.append({
            "label": label,
            "value": _fmt(raw, f["kind"], symbol),
            "group": f["group"],
        })
    return rows


def get_overview_metrics(ticker: str) -> dict:
    """Kompakte Kennzahlen für die Marktübersicht (div.-Rendite, KGV, Beta)."""
    cached = _cache.get(ticker)
    if cached is None:
        cached = _fetch_info(ticker)
        _cache.set(ticker, cached)
    info = cached if isinstance(cached, dict) else {}
    return {
        "dividendYield": info.get("dividendYield"),
        "trailingPE": info.get("trailingPE"),
        "beta": info.get("beta"),
        "shortName": info.get("shortName"),
    }


def warm_cache(tickers: List[str]) -> None:
    """Lädt vorab die Kennzahlen (z. B. parallel zum Daten-Refresh)."""
    for t in tickers:
        get_fundamentals(t)
