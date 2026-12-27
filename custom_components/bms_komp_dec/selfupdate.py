"""Nowa wersja integracji z chmury, dla Home Assistanta.

Paczka musi mieć podpis Ed25519 kluczem zapamiętanym przy łączeniu z chmurą. Najpierw sprawdzamy ją i rozpakowujemy obok, a podmiana folderu
następuje dopiero przy zamykaniu Home Assistanta: do restartu działa spójna stara wersja, a po nim spójna nowa. Poprzednia zostaje w folderze
`bms_komp_dec_poprzednia` obok konfiguracji."""
from __future__ import annotations

import base64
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


def signed_part(manifest: dict[str, Any]) -> bytes:
    return json.dumps({k: v for k, v in manifest.items() if k != "sig"}, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def verify(manifest: dict[str, Any], blob: bytes, pem: str) -> None:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        key = serialization.load_pem_public_key(pem.encode())
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("zły rodzaj klucza")
        key.verify(base64.b64decode(str(manifest.get("sig") or "")), signed_part(manifest))
    except (InvalidSignature, ValueError) as err:
        raise ValueError("Zły podpis aktualizacji, nie instaluję") from err
    if manifest.get("kind") != "ha":
        raise ValueError("To nie jest paczka dla Home Assistanta")
    if hashlib.sha256(blob).hexdigest() != manifest.get("sha256"):
        raise ValueError("Pobrana paczka różni się od podpisanej")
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


async def stage(hass: HomeAssistant, manifest: dict[str, Any], blob: bytes, pem: str) -> None:
    base = Path(hass.config.path())
    new, old = base / "bms_komp_dec_nowa", base / "bms_komp_dec_poprzednia"

    def prepare() -> None:
        verify(manifest, blob, pem)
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
