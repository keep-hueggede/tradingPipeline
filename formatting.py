"""Formatierungs- und Anzeigehelfer für das Webinterface (ohne Abhängigkeiten)."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Optional

# Börsenplätze mit Euro-Notierung (Yahoo-Finance-Suffixe)
EURO_SUFFIXES = (".DE", ".F", ".MU", ".SG", ".BE", ".DU", ".HM", ".HA")


def format_number(value, decimals: int = 2, signed: bool = False) -> str:
    """Formatiert eine Zahl deutsch: Tausenderpunkt, Dezimalkomma."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "–"
    if not math.isfinite(number):
        return "–"
    text = f"{number:+,.{decimals}f}" if signed else f"{number:,.{decimals}f}"
    return text.replace(",", "\u00a0").replace(".", ",").replace("\u00a0", ".")


def format_currency(value, symbol: str = "€", decimals: int = 2,
                    signed: bool = False) -> str:
    """Formatiert einen Betrag als '1.234,56 €'."""
    return f"{format_number(value, decimals, signed)} {symbol}"


def format_percent(value, decimals: int = 1, signed: bool = False) -> str:
    """Formatiert einen Prozentwert als '12,3 %'."""
    return f"{format_number(value, decimals, signed)} %"


def price_symbol(ticker: str) -> str:
    """Liefert das Währungssymbol der Kursquelle (Euro bei EU-Börsenplätzen)."""
    return "€" if str(ticker).upper().endswith(EURO_SUFFIXES) else "$"


def relative_time(value: Optional[datetime], now: Optional[datetime] = None) -> str:
    """Liefert eine relative Zeitangabe wie 'vor 5 Min.'."""
    if not value:
        return "–"
    now = now or datetime.now()
    seconds = max(0, int((now - value).total_seconds()))
    if seconds < 60:
        return "gerade eben"
    if seconds < 3600:
        return f"vor {seconds // 60} Min."
    if seconds < 86400:
        return f"vor {seconds // 3600} Std."
    return f"vor {seconds // 86400} Tg."


def interval_label(seconds: int) -> str:
    """Formatiert das Refresh-Intervall ('alle 5 Min.')."""
    seconds = int(seconds or 0)
    if seconds >= 60 and seconds % 60 == 0:
        return f"alle {seconds // 60} Min."
    return f"alle {seconds} s"


def status_view(status: dict, now: Optional[datetime] = None) -> dict:
    """Übersetzt den DataManager-Status in Text und Zustand für die Status-Pill."""
    if status.get("last_error"):
        return {
            "text": f"Aktualisierung fehlgeschlagen: {status['last_error']}",
            "kind": "error",
        }
    last_update = status.get("last_update_at")
    if not last_update:
        kind = "loading" if status.get("is_loading") else "error"
        text = "Lade Marktdaten …" if status.get("is_loading") else "Noch keine Daten"
        return {"text": text, "kind": kind}
    if status.get("is_loading"):
        return {"text": "Aktualisiere …", "kind": "loading"}
    return {
        "text": f"Aktualisiert {relative_time(last_update, now)} · "
                f"{interval_label(status.get('refresh_interval', 0))}",
        "kind": "ok",
    }
