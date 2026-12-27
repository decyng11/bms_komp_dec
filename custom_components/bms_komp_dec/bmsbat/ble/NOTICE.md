# aiobmsble 1.0.0

Katalog zawiera zmienioną kopię biblioteki **aiobmsble** (autorzy: Patrick Loschmidt i współtwórcy,
https://github.com/patman15/aiobmsble), licencja **Apache-2.0** (pełna treść: `LICENSE`).

Zmiany względem oryginału:
- importy zamienione na względne, żeby biblioteka działała wewnątrz integracji,
- dodany plik `_compat.py`: zastępuje `crcmod-plus`, a gdy brak `bleak-retry-connector` — także jego używaną część,
- pominięte: `__main__.py` i `bms/dummy_bms.py`.
