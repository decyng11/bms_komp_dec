# Skąd pochodzą adresy rejestrów w plikach `ems_*.yaml`

Mapy napisano od nowa w formacie EMS. Adresy, typy i kolejność zapisów sprawdzono w poniższych projektach i dokumentach producentów. Każda mapa ma na końcu pole `sources`. Dla każdej sterowanej marki porównano co najmniej dwa niezależne źródła.

Na licencji MIT: evcc (Copyright (c) evcc.io, andig, naltatis, premultiply), foxess_modbus (Copyright (c) 2021 nathanmarlor), goodwe (Copyright (c) 2021 Marcel Blijleven), Sungrow-SHx-Inverter-Modbus-Home-Assistant (Copyright (c) 2025 Martin Kaiser), Sigenergy-Local-Modbus (Copyright (c) 2025 Andrei Ignat), solis_modbus (Copyright (c) 2023-2026 Shaun J.V. Nieuwenhuizen), ha-dessmonitor (Copyright (c) 2025 Andreas Christoph Glaser), lxp_modbus (Copyright (c) 2025 ant0nkr), Growatt_ModbusTCP (Copyright (c) 2025 0xAHA).

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions: The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

Na licencji Apache-2.0: homeassistant-solax-modbus (wills106), solaredge-modbus-multi (WillCodeForCats), fronius_modbus (callifo, redpomodoro).

Falowniki off-grid (`ems_offgrid_*.yaml`): SMG-II, Axpert (PI30, PI18) i SRNE mają po dwa źródła, a MUST, LuxPower i Growatt SPF po jednym opisie rejestrów producenta i jednym projekcie, który z niego korzysta. Żadnego nie sprawdzono na prawdziwym falowniku, tylko na symulatorach.

Tylko do sprawdzenia adresów, bez kopiowania kodu: ha-eybond-local (MPL-2.0), huawei-solar-lib, OpenEMS, home-assistant-saj-h2-modbus, Homey_SAJ_HS3, ha-alphaess-modbus, Predbat oraz dokumenty Sungrow, SolaX, Growatt VPP, Solinteg, AISWEI, AlphaESS, Victron, KOSTAL i SunSpec.
