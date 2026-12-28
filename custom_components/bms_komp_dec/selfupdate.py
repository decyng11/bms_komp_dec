"""Nowa wersja integracji z chmury, dla Home Assistanta.

O tym, co jest wydaniem, decyduje chmura (administrator podaje hasło przy wgrywaniu). Tutaj sprawdzamy, czy paczka dotarła cała i jest nowszą
wersją tej integracji, i rozpakowujemy ją obok. Podmiana folderu następuje dopiero przy zamykaniu Home Assistanta: do restartu działa spójna
stara wersja, a po nim spójna nowa. Poprzednia zostaje w folderze
`bms_komp_dec_poprzednia` obok konfiguracji."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import DOMAIN, VERSION

_LOGGER = logging.getLogger(__name__)
MAX_ZIP = 40_000_000
HERE = Path(__file__).resolve().parent
WAITING = "bms_komp_dec_swap"


def ver(text: Any) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", str(text or "0"))[:5])


def verify(manifest: dict[str, Any], blob: bytes) -> None:
    if manifest.get("kind") != "ha":
        raise ValueError("To nie jest paczka dla Home Assistanta")
    if hashlib.sha256(blob).hexdigest() != manifest.get("sha256"):
        raise ValueError("Paczka pobrała się z błędem, spróbuj ponownie")
    if ver(manifest.get("version")) <= ver(VERSION):
        raise ValueError("Ta wersja nie jest nowsza")


def unpack(manifest: dict[str, Any], blob: bytes, target: Path) -> None:
    """Rozpakowuje do nowego folderu i sprawdza, że każdy plik Pythona się kompiluje. Obecnej wersji nie dotyka."""
    shutil.rmtree(target, ignore_errors=True)
    prefix = f"{DOMAIN}/"
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if sum(i.file_size for i in z.infolist()) > 4 * MAX_ZIP:
            raise ValueError("Paczka po rozpakowaniu jest za duża")
        if z.testzip():
            raise ValueError("Paczka jest uszkodzona")
        for name in z.namelist():
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            out = (target / name[len(prefix):]).resolve()
            if not out.is_relative_to(target.resolve()):
                raise ValueError("Niedozwolona ścieżka w paczce")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(z.read(name))
    try:
        man = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise ValueError("W paczce nie ma integracji EMS") from err
    if man.get("domain") != DOMAIN or man.get("version") != manifest.get("version"):
        raise ValueError("Paczka nie zgadza się z opisem")
    for f in target.rglob("*.py"):
        try:
            compile(f.read_bytes(), str(f), "exec")
        except (SyntaxError, ValueError) as err:
            raise ValueError(f"Uszkodzony plik w paczce: {f.name}") from err


def swap(new: Path, here: Path, old: Path) -> None:
    """Podmiana dwiema zmianami nazwy; gdy druga się nie uda, wraca poprzedni folder."""
    if not (new / "manifest.json").is_file():
        return
    shutil.rmtree(old, ignore_errors=True)
    os.rename(here, old)
    try:
        os.rename(new, here)
    except OSError:
        os.rename(old, here)
        raise


async def stage(hass: HomeAssistant, manifest: dict[str, Any], blob: bytes) -> None:
    base = Path(hass.config.path())
    new, old = base / "bms_komp_dec_nowa", base / "bms_komp_dec_poprzednia"

    def prepare() -> None:
        verify(manifest, blob)
        if HERE.is_symlink() or not os.access(HERE.parent, os.W_OK):
            raise ValueError("Nie mogę zapisać do folderu custom_components")
        unpack(manifest, blob, new)

    await hass.async_add_executor_job(prepare)
    if hass.data.get(WAITING):
        return
    hass.data[WAITING] = True

    async def _swap(_event) -> None:
        try:
            await hass.async_add_executor_job(swap, new, HERE, old)
            _LOGGER.warning("EMS: podmieniono integrację na wersję %s; poprzednia jest w %s", manifest.get("version"), old)
        except OSError as err:
            _LOGGER.error("EMS: podmiana wersji nieudana, zostaje obecna: %s", err)

    hass.bus.async_listen_once("homeassistant_final_write", _swap)
