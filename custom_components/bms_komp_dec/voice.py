"""Pytania głosowe przez Assist po polsku: stan baterii, „czy mogę włączyć pralkę?”, produkcja, cena prądu, wyłączenia.

Tylko odpowiedzi — nic tu niczym nie steruje. Home Assistant czyta zdania dla własnych intencji wyłącznie z folderu
config/custom_sentences/<język>/, dlatego po włączeniu w panelu integracja tworzy tam jeden plik (i usuwa go po wyłączeniu).
Pliku, którego sama nie utworzyła, nie nadpisuje ani nie kasuje."""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH

MARKER = "# bms_komp_dec: plik utworzony przez integrację EMS (pytania głosowe)"
FILE = ("custom_sentences", "pl", "bms_komp_dec.yaml")
STALE_S = 600

SENTENCES = MARKER + """
# Zmiany w tym pliku zostaną nadpisane. Aby go usunąć, wyłącz „Pytania głosowe” w panelu.
language: "pl"
intents:
  BmsBateria:
    data:
      - sentences:
          - "ile [teraz] (mam|mamy|jest) [prądu|energii] w (baterii|akumulatorze|magazynie)"
          - "(jaki jest|podaj) (stan|poziom) (baterii|akumulatora|magazynu) [domowej|energii]"
          - "[jak] [bardzo] [jest] naładowana [jest] bateria [domowa]"
  BmsCzyMoge:
    data:
      - sentences:
          - "czy [teraz] (mogę|możemy|można|warto|opłaca się) [teraz] (włączyć|puścić|nastawić|uruchomić|zrobić) {bms_urzadzenie}"
          - "czy [to] [jest] [teraz] dobry (moment|czas) na {bms_urzadzenie}"
          - "kiedy [najlepiej] (włączyć|puścić|nastawić|uruchomić|zrobić) {bms_urzadzenie}"
  BmsProdukcja:
    data:
      - sentences:
          - "ile [dzisiaj|dziś] (wyprodukowaliśmy|wyprodukowałem|wyprodukowałam|wyprodukowały panele|dały panele) [dzisiaj|dziś] [prądu|energii]"
          - "jaka [jest] [dzisiaj|dziś] produkcja [z] (paneli|fotowoltaiki|słońca) [dzisiaj|dziś]"
  BmsCena:
    data:
      - sentences:
          - "ile [teraz] kosztuje [teraz] prąd"
          - "jaka [jest] [teraz] cena prądu"
          - "czy [teraz] prąd jest [teraz] tani"
  BmsWylaczenie:
    data:
      - sentences:
          - "czy (będzie|będą|planują|są) [jakieś] (wyłączenie|wyłączenia) prądu"
          - "kiedy (wyłączą|wyłączają) prąd"
          - "czy wyłączą [nam] prąd"
lists:
  bms_urzadzenie:
    values:
      - in: "(pralkę|pralka|pranie)"
        out: "washer"
      - in: "(zmywarkę|zmywarka|zmywanie)"
        out: "dishwasher"
      - in: "(suszarkę|suszarka|suszenie)"
        out: "dryer"
"""


def _fmt(v: float, digits: int = 1) -> str:
    return f"{v:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",") if digits else f"{v:.0f}"


def _unit(v: float, one: str, few: str, many: str, digits: int = 1) -> str:
    """„13,4 kilowatogodziny”, „12 kilowatogodzin”, „2 kilowatogodziny” — tak, żeby czytnik mowy brzmiał po polsku."""
    text = _fmt(v, digits)
    if "," in text:
        return f"{text} {few}"
    n = int(text)
    if n == 1:
        return f"{text} {one}"
    return f"{text} {few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many}"


def _kwh(v: float) -> str:
    return _unit(v, "kilowatogodzina", "kilowatogodziny", "kilowatogodzin")


def _advice(rt, now: datetime) -> dict[str, Any] | None:
    adv = rt.home_advice()
    try:
        fresh = adv is not None and abs((now - datetime.fromisoformat(adv["updated"])).total_seconds()) <= STALE_S
    except (KeyError, TypeError, ValueError):
        fresh = False
    return adv if fresh else None


def battery(rt, now: datetime) -> str:
    soc = rt.soc()
    if soc is None:
        return "Nie mam teraz odczytu baterii."
    cap = float(rt.optimizer.config.get(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH))
    out = f"Bateria ma {soc:.0f} procent, czyli około {_kwh(cap * soc / 100.0)}."
    adv = _advice(rt, now)
    if adv and adv.get("spare_kwh"):
        out += f" Na dodatkowe zużycie możesz wziąć około {_kwh(float(adv['spare_kwh']))}."
    return out


def can_run(rt, category: str, now: datetime) -> str:
    outage = rt.outage_watch.household_line(dt_util.as_local(now))
    if outage and outage.startswith("Trwa"):
        return outage
    adv = _advice(rt, now)
    if adv is None:
        return "Nie mam teraz świeżych danych. Zapytaj za chwilę."
    item = next((i for i in adv.get("items") or [] if i.get("category") == category), None)
    if item is None:
        return "Nie mam tego urządzenia na liście. Dodasz je w panelu EMS, w zakładce Urządzenia."
    name, reason = item.get("name") or "urządzenie", item.get("reason") or ""
    if item.get("state") == "running":
        out = f"{name} właśnie pracuje."
    elif item.get("state") == "now":
        out = f"Tak, {name}: teraz dobra pora. Powód: {reason}."
    elif item.get("from"):
        at = datetime.fromisoformat(item["from"])
        day = "jutro " if at.date() == (now + timedelta(days=1)).date() else ""
        out = f"Lepiej poczekaj. {name}: najlepiej {day}około {at:%H:%M}. Teraz {reason}."
    else:
        out = f"Lepiej poczekaj. {name}: {reason}."
    return f"{out} {outage}" if outage else out


def pv_today(rt) -> str:
    data = rt.coordinator.data or {}
    today = data.get("energy_pv_today")
    if not isinstance(today, (int, float)):
        return "Nie mam teraz odczytu licznika produkcji."
    out = f"Dziś panele wyprodukowały {_kwh(float(today))}."
    power = data.get("pv_power")
    if isinstance(power, (int, float)) and power >= 100 and "pv_power" not in (data.get("stale_sources") or ()):
        out += f" Teraz dają {_unit(power / 1000.0, 'kilowat', 'kilowata', 'kilowatów')}."
    return out


def price(rt, now: datetime) -> str:
    value = rt.buy_price()
    if value is None:
        value = rt.model_buy_price()
    if value is None:
        return "Nie mam teraz ceny prądu."
    out = f"Kilowatogodzina kosztuje teraz {f'{value:.2f}'.replace('.', ',')} złotego."
    adv = _advice(rt, now)
    if adv and adv.get("cheap_now"):
        out += " To tani prąd."
    return out


def outage(rt, now: datetime) -> str:
    view = rt.outage_watch.view(now)
    if not view.get("enabled"):
        return "Wykrywanie wyłączeń jest wyłączone. Włączysz je w panelu EMS, w Ustawieniach."
    items = view.get("items") or []
    if not items:
        return "Nie mam zapowiedzi wyłączeń prądu."
    parts = [f"{'być może ' if i.get('uncertain') else ''}{i.get('when')}" for i in items[:3]]
    return ("Operator zapowiedział wyłączenie prądu: " if not items[0].get("uncertain")
            else "Operator zapowiedział wyłączenie, które może dotyczyć Twojego adresu: ") + "; ".join(parts) + "."


# --------------------------------------------------------------------------- plik zdań
def sentences_path(hass) -> str:
    return hass.config.path(*FILE)


def _ours(path: str) -> bool:
    with open(path, encoding="utf-8") as fh:
        return MARKER in fh.read(500)


def write_sentences(path: str) -> None:
    """Tworzy albo odświeża nasz plik; FileExistsError, gdy pod tą nazwą leży cudzy."""
    if os.path.lexists(path) and (os.path.islink(path) or not _ours(path)):
        raise FileExistsError(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(SENTENCES)
    os.replace(tmp, path)


def remove_sentences(path: str) -> bool:
    """Usuwa tylko plik utworzony przez integrację."""
    if not os.path.isfile(path) or os.path.islink(path) or not _ours(path):
        return False
    os.remove(path)
    return True
