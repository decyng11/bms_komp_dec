# Skąd pochodzą rozkłady danych BMS

Sterowniki po kablu (`cable.py`) napisano od zera na podstawie opisów. Protokół trafił do EMS tylko wtedy, gdy zgadzał się w co najmniej dwóch niezależnych źródłach.

| Sterownik | Źródła |
|---|---|
| JK PB | „BMS RS485 Modbus V1.1” (JK), syssi/esphome-jk-bms (rejestry 0x1200, ramka JK02_32S), aiobmsble |
| JK UART | syssi/esphome-jk-bms, Louisvdw/dbus-serialbattery |
| JBD | syssi/esphome-jbd-bms, Louisvdw/dbus-serialbattery, aiobmsble |
| Daly UART | „Daly RS485+UART Protocol”, Louisvdw/dbus-serialbattery |
| Daly Modbus | aiobmsble, syssi/esphome-daly-bms |
| Pylontech | „PYLON low voltage Protocol RS485 V3.3”, „PYLON LFP RS232 V2.8” |
| Seplos V2 | „SEPLOS BMS Communication Protocol V2.0”, syssi/esphome-seplos-bms, Louisvdw/dbus-serialbattery |
| Seplos V3 | „XZH BMS Modbus-RTU Protocol V0.3”, syssi/esphome-seplos-bms, Louisvdw/dbus-serialbattery |
| Pace | „PACE BMS RS232 communication protocol” (2018), mr-manuel/venus-os_dbus-serialbattery (tylko fakty o protokole) |
| Pace Modbus | „PACE BMS Modbus Protocol for RS485 V1.3”, przykład rejestrów syssi/esphome-pace-bms |
| Renogy | aiobmsble, Louisvdw/dbus-serialbattery |
| ANT | aiobmsble (ant_leg), Louisvdw/dbus-serialbattery |

Bluetooth: biblioteka aiobmsble 1.0.0 (Apache-2.0), patrz `ble/NOTICE.md`.
