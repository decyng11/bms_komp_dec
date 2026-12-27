"""Port szeregowy kabla USB (termios): nazwy, lista, otwarcie na wyłączność. Wspólny dla falownika po RS485 i baterii BMS."""
from __future__ import annotations

import errno
import os
import re
from typing import Any

BY_ID = "/dev/serial/by-id"
_PORT = re.compile(r"/dev/(?:[A-Za-z0-9_+:.,@=-]+/)*[A-Za-z0-9_+:.,@=-]+")
_TTY = re.compile(r"tty(?:USB|ACM)\d+")


class SerialPortError(ConnectionError):
    """Portu nie da się otworzyć; `reason`: missing / denied / busy / failed."""

    def __init__(self, reason: str, text: str):
        super().__init__(text)
        self.reason = reason


def valid_port(path: Any) -> bool:
    return isinstance(path, str) and bool(_PORT.fullmatch(path)) and ".." not in path.split("/")


def port_key(path: str) -> str:
    """Prawdziwe urządzenie pod nazwą z by-id: /dev/ttyUSB0 i jego odnośnik to ten sam kabel."""
    return os.path.realpath(path) if valid_port(path) else str(path)


def list_ports(dev: str = "/dev") -> list[dict[str, str]]:
    """Podłączone kable USB. Najpierw nazwy stałe (by-id: nie zmieniają się po restarcie), potem same ttyUSB/ttyACM."""
    out, seen = [], set()
    by_id = os.path.join(dev, "serial", "by-id")
    try:
        names = sorted(os.listdir(by_id))
    except OSError:
        names = []
    for n in names:
        path = os.path.join(by_id, n)
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        label = re.sub(r"[_\s]+", " ", re.sub(r"-if\d+(-port\d+)?$", "", re.sub(r"^usb-", "", n))).strip()
        out.append({"path": path, "label": f"{label} ({os.path.basename(real)})"})
    try:
        ttys = sorted(n for n in os.listdir(dev) if _TTY.fullmatch(n))
    except OSError:
        ttys = []
    for n in ttys:
        path = os.path.join(dev, n)
        if os.path.realpath(path) not in seen:
            out.append({"path": path, "label": n})
    return out


def _open(path: str, baud: int) -> int:
    import fcntl
    import termios

    if not valid_port(path):
        raise SerialPortError("missing", f"Nieprawidłowa nazwa portu: {path!r}")
    try:
        fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    except OSError as err:
        reason = {errno.ENOENT: "missing", errno.ENODEV: "missing", errno.ENXIO: "missing", errno.EACCES: "denied",
                  errno.EPERM: "denied", errno.EBUSY: "busy"}.get(err.errno, "failed")
        text = {"missing": f"Nie ma portu {path}. Sprawdź, czy kabel jest włożony.", "denied": f"Brak uprawnień do portu {path}."}
        raise SerialPortError(reason, text.get(reason, f"Nie można otworzyć portu {path}: {err.strerror}")) from err
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as err:
            raise SerialPortError("busy", f"Port {path} jest zajęty przez inny program") from err
        try:
            speed = getattr(termios, f"B{int(baud)}")
            attr = termios.tcgetattr(fd)
            attr[0] = attr[1] = attr[3] = 0                 # bez zamiany znaków, bez echa, bez sterowania przepływem
            attr[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
            attr[4] = attr[5] = speed
            attr[6][termios.VMIN] = 0
            attr[6][termios.VTIME] = 0
            termios.tcsetattr(fd, termios.TCSANOW, attr)
            termios.tcflush(fd, termios.TCIOFLUSH)
        except (termios.error, AttributeError) as err:
            raise SerialPortError("failed", f"{path} nie jest portem szeregowym: {err}") from err
    except BaseException:
        os.close(fd)
        raise
    return fd
