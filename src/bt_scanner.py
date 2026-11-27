"""Scan / connexion BLE (bleak) et ports série Bluetooth (pyserial)."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

log = logging.getLogger("btm.scan")


class BluetoothError(Exception):
    """Erreur Bluetooth avec message lisible par l'utilisateur."""


@dataclass
class BleDevice:
    address: str
    name: str
    rssi: int | None
    uuids: list = field(default_factory=list)


def friendly_error(exc: Exception) -> str:
    """Traduit les erreurs techniques fréquentes en message clair."""
    msg = str(exc)
    low = msg.lower()
    if "turned off" in low or "radio" in low and "off" in low:
        return "Le Bluetooth est désactivé : activez-le dans Paramètres Windows > Bluetooth."
    if "not available" in low or "no bluetooth adapter" in low or "adapter" in low and "not" in low:
        return "Aucun adaptateur Bluetooth LE utilisable (absent, désactivé, pilote ou matériel sans BLE)."
    if "access is denied" in low or "access denied" in low or "permission" in low:
        return "Accès refusé par Windows (confidentialité > Bluetooth, ou droits insuffisants)."
    if isinstance(exc, asyncio.TimeoutError) or "timeout" in low or "timed out" in low:
        return "Délai dépassé : appareil hors de portée, éteint ou déjà connecté à un autre hôte."
    if "0x80070490" in low or "element not found" in low:
        return "Appareil introuvable : relancez un scan avant de vous connecter."
    return msg or exc.__class__.__name__


def _bleak():
    try:
        import bleak  # noqa: F401
        return bleak
    except ImportError as e:
        raise BluetoothError("Module « bleak » absent (pip install -r requirements.txt).") from e


def scan_ble(timeout: float = 8.0) -> list[BleDevice]:
    bleak = _bleak()

    async def _run():
        found = await bleak.BleakScanner.discover(timeout=timeout, return_adv=True)
        devices = []
        for address, (dev, adv) in found.items():
            devices.append(BleDevice(address, adv.local_name or dev.name or "(sans nom)",
                                     adv.rssi, list(adv.service_uuids or [])))
        devices.sort(key=lambda d: d.rssi if d.rssi is not None else -999, reverse=True)
        return devices

    try:
        res = asyncio.run(_run())
        log.info("Scan BLE terminé : %d appareil(s)", len(res))
        return res
    except Exception as e:
        log.exception("Échec du scan BLE")
        raise BluetoothError(friendly_error(e)) from e


def read_gatt(address: str, timeout: float = 15.0) -> list[str]:
    """Se connecte et liste services / caractéristiques GATT."""
    bleak = _bleak()

    async def _run():
        lines = []
        async with bleak.BleakClient(address, timeout=timeout) as client:
            for svc in client.services:
                lines.append(f"Service {svc.uuid}  ({svc.description})")
                for ch in svc.characteristics:
                    lines.append(f"   └ {ch.uuid}  [{', '.join(ch.properties)}]")
        return lines

    try:
        return asyncio.run(_run())
    except Exception as e:
        log.exception("Connexion GATT échouée (%s)", address)
        raise BluetoothError(friendly_error(e)) from e


def pair_ble(address: str, timeout: float = 30.0) -> str:
    bleak = _bleak()

    async def _run():
        async with bleak.BleakClient(address, timeout=timeout) as client:
            ok = await client.pair()
            return "Appairage réussi." if ok is not False else "Appairage refusé."

    try:
        return asyncio.run(_run())
    except Exception as e:
        log.exception("Appairage échoué (%s)", address)
        raise BluetoothError(friendly_error(e)) from e


def unpair_ble(address: str, timeout: float = 15.0) -> str:
    bleak = _bleak()

    async def _run():
        client = bleak.BleakClient(address, timeout=timeout)
        await client.unpair()
        return "Appairage supprimé."

    try:
        return asyncio.run(_run())
    except Exception as e:
        log.exception("Suppression d'appairage échouée (%s)", address)
        raise BluetoothError(friendly_error(e)) from e


# ---------------------------------------------------------------- ports série
@dataclass
class SerialPortInfo:
    device: str
    description: str
    hwid: str
    bluetooth: bool


def is_bluetooth_hwid(hwid: str) -> bool:
    return "BTHENUM" in (hwid or "").upper()


def list_serial_ports() -> list[SerialPortInfo]:
    try:
        from serial.tools import list_ports
    except ImportError as e:
        raise BluetoothError("Module « pyserial » absent (pip install -r requirements.txt).") from e
    ports = [SerialPortInfo(p.device, p.description or "", p.hwid or "", is_bluetooth_hwid(p.hwid))
             for p in list_ports.comports()]
    ports.sort(key=lambda p: (not p.bluetooth, p.device))
    return ports


def test_serial_open(device: str, baudrate: int = 9600, timeout: float = 3.0) -> str:
    try:
        import serial
    except ImportError as e:
        raise BluetoothError("Module « pyserial » absent.") from e
    try:
        with serial.Serial(device, baudrate=baudrate, timeout=timeout):
            return f"{device} ouvert à {baudrate} bauds, puis refermé sans erreur."
    except Exception as e:
        log.exception("Ouverture série échouée (%s)", device)
        msg = str(e)
        if "PermissionError" in msg or "Access is denied" in msg or "(13," in msg:
            msg = "port occupé par une autre application ou accès refusé"
        elif "FileNotFoundError" in msg or "(2," in msg:
            msg = "port introuvable (appareil déconnecté ?)"
        raise BluetoothError(f"Impossible d'ouvrir {device} : {msg}") from e
