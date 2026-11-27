"""Vérification de l'environnement Windows 10/11 x64, services et pilotes Bluetooth."""
from __future__ import annotations

import ctypes
import importlib.util
import json
import logging
import os
import platform
import struct
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

log = logging.getLogger("btm.sys")

CREATE_NO_WINDOW = 0x08000000
MIN_BUILD_BLE = 16299          # Windows 10 1709 : minimum pour bleak (WinRT)
OLD_DRIVER_YEARS = 5

OK, INFO, WARN, ERROR = "OK", "INFO", "WARN", "ERREUR"

# Services Windows liés au Bluetooth : nom -> (description, critique ?)
BT_SERVICES = {
    "bthserv": ("Service de prise en charge Bluetooth", True),
    "BthAvctpSvc": ("Service AVCTP (audio / télécommandes)", False),
    "DeviceAssociationService": ("Association de périphériques", False),
}

# Codes d'erreur du Gestionnaire de périphériques (ConfigManagerErrorCode)
PROBLEM_CODES = {
    1: "Périphérique mal configuré.",
    10: "Le périphérique ne peut pas démarrer (pilote défaillant ou incompatible).",
    14: "Redémarrage de l'ordinateur nécessaire.",
    18: "Réinstallez les pilotes du périphérique.",
    22: "Périphérique désactivé dans le Gestionnaire de périphériques.",
    28: "Aucun pilote installé pour ce périphérique.",
    31: "Windows ne parvient pas à charger le pilote.",
    37: "Windows ne peut pas initialiser le pilote.",
    39: "Pilote corrompu ou manquant.",
    43: "Le périphérique a signalé un problème (souvent matériel ou firmware).",
    45: "Périphérique actuellement non connecté.",
    52: "Signature numérique du pilote non vérifiable (pilote non signé, refusé en x64).",
}


@dataclass
class Finding:
    level: str
    title: str
    detail: str = ""
    hint: str = ""


@dataclass
class EnvInfo:
    is_windows: bool
    process_64bit: bool
    os_64bit: bool
    build: int
    label: str
    admin: bool
    problems: list = field(default_factory=list)

    @property
    def supported(self) -> bool:
        return self.is_windows and self.process_64bit and self.os_64bit and self.build >= MIN_BUILD_BLE


# ---------------------------------------------------------------- utilitaires
def run_powershell(script: str, timeout: int = 40) -> str:
    """Exécute un script PowerShell et renvoie stdout (UTF-8). Lève RuntimeError en cas d'échec."""
    if os.name != "nt":
        raise RuntimeError("PowerShell Windows indisponible sur ce système.")
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
           "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script]
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=timeout, creationflags=CREATE_NO_WINDOW)
    except FileNotFoundError as e:
        raise RuntimeError("powershell.exe introuvable.") from e
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"PowerShell a dépassé {timeout} s.") from e
    if cp.returncode != 0:
        raise RuntimeError((cp.stderr or cp.stdout or "erreur PowerShell").strip()[:500])
    return cp.stdout


def ps_json(script: str) -> list:
    out = run_powershell(script).strip()
    if not out:
        return []
    data = json.loads(out)
    return data if isinstance(data, list) else [data]


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> bool:
    """Relance l'application avec élévation UAC. Renvoie True si la demande est partie."""
    try:
        if getattr(sys, "frozen", False):
            exe, params = sys.executable, " ".join(f'"{a}"' for a in sys.argv[1:])
        else:
            exe = sys.executable
            params = " ".join(f'"{a}"' for a in sys.argv)
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
        return rc > 32
    except Exception:
        log.exception("Élévation impossible")
        return False


# ---------------------------------------------------------------- environnement
def os_is_64bit() -> bool:
    arch = (os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ.get("PROCESSOR_ARCHITECTURE") or
            platform.machine()).upper()
    return arch in ("AMD64", "X86_64", "ARM64")


def check_environment() -> EnvInfo:
    is_win = os.name == "nt"
    proc64 = struct.calcsize("P") * 8 == 64
    build, label = 0, platform.platform()
    if is_win:
        v = sys.getwindowsversion()
        build = v.build
        name = "Windows 11" if build >= 22000 else "Windows 10"
        label = f"{name} (build {build})"
    env = EnvInfo(is_win, proc64, os_is_64bit() if is_win else False, build, label,
                  is_admin() if is_win else False)
    if not is_win:
        env.problems.append("Cette application ne fonctionne que sous Windows.")
    if is_win and not proc64:
        env.problems.append("Python/exécutable 32 bits détecté : version 64 bits requise.")
    if is_win and not env.os_64bit:
        env.problems.append("Windows 32 bits détecté : Windows 64 bits requis.")
    if is_win and build < MIN_BUILD_BLE:
        env.problems.append(f"Build {build} trop ancien : Windows 10 1709 (build {MIN_BUILD_BLE}) minimum pour le BLE.")
    return env


# ---------------------------------------------------------------- services
@dataclass
class ServiceInfo:
    name: str
    display: str
    status: str
    start_type: str


def list_bt_services() -> list[ServiceInfo]:
    names = ",".join(f"'{n}'" for n in BT_SERVICES)
    script = (
        f"$n=@({names}); Get-Service | Where-Object {{ $n -contains $_.Name -or $_.Name -like 'BluetoothUserService*' }} | "
        "Select-Object Name,DisplayName,@{n='Status';e={$_.Status.ToString()}},"
        "@{n='StartType';e={$_.StartType.ToString()}} | ConvertTo-Json -Compress")
    return [ServiceInfo(d["Name"], d.get("DisplayName") or d["Name"], d["Status"], d["StartType"])
            for d in ps_json(script)]


_SC_ERRORS = {
    5: "Accès refusé : relancez l'application en administrateur.",
    1053: "Le service n'a pas répondu à temps.",
    1056: "Le service est déjà démarré.",
    1058: "Le service est désactivé : utilisez « Mettre en Manuel » puis démarrez-le.",
    1060: "Service inexistant sur ce système.",
    1062: "Le service n'est pas démarré.",
}


def _sc(*args: str) -> tuple[bool, str]:
    cp = subprocess.run(["sc.exe", *args], capture_output=True, text=True, errors="replace",
                        timeout=60, creationflags=CREATE_NO_WINDOW)
    if cp.returncode == 0:
        return True, "OK"
    msg = _SC_ERRORS.get(cp.returncode, f"sc.exe a renvoyé le code {cp.returncode}.")
    log.error("sc %s -> %s | %s", " ".join(args), cp.returncode, (cp.stdout or "").strip()[:200])
    return False, msg


def start_service(name: str) -> tuple[bool, str]:
    return _sc("start", name)


def stop_service(name: str) -> tuple[bool, str]:
    return _sc("stop", name)


def set_service_manual(name: str) -> tuple[bool, str]:
    return _sc("config", name, "start=", "demand")


# ---------------------------------------------------------------- périphériques et pilotes
def list_pnp_bluetooth() -> list[dict]:
    script = ("Get-CimInstance Win32_PnPEntity | Where-Object { $_.PNPClass -eq 'Bluetooth' } | "
              "Select-Object Name,Manufacturer,Status,ConfigManagerErrorCode,PNPDeviceID | ConvertTo-Json -Compress")
    return ps_json(script)


def list_bt_drivers() -> list[dict]:
    script = ("Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceClass -eq 'BLUETOOTH' } | "
              "Select-Object DeviceName,Manufacturer,DriverVersion,InfName,IsSigned,"
              "@{n='DriverDate';e={ if($_.DriverDate){ $_.DriverDate.ToString('yyyy-MM-dd') } }} "
              "| ConvertTo-Json -Compress")
    return ps_json(script)


def is_adapter(entity: dict) -> bool:
    """Adaptateur radio (USB/PCI/ACPI...) par opposition aux appareils appairés (BTHENUM/BTHLE)."""
    pid = (entity.get("PNPDeviceID") or "").upper()
    return bool(pid) and not pid.startswith("BTH") and "ENUMERATOR" not in (entity.get("Name") or "").upper()


def driver_age_years(date_str: Optional[str], today: Optional[date] = None) -> Optional[float]:
    if not date_str:
        return None
    try:
        d = datetime.strptime(date_str[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return ((today or date.today()) - d).days / 365.25


# ---------------------------------------------------------------- diagnostic complet
def run_diagnostic() -> list[Finding]:
    f: list[Finding] = []
    env = check_environment()
    f.append(Finding(OK if env.supported else ERROR, "Environnement Windows 64 bits",
                     f"{env.label} · processus {'64' if env.process_64bit else '32'} bits · "
                     f"OS {'64' if env.os_64bit else '32'} bits",
                     " ".join(env.problems)))
    f.append(Finding(OK if env.admin else INFO, "Droits administrateur",
                     "Oui" if env.admin else "Non",
                     "" if env.admin else "Démarrer/arrêter un service exige l'élévation (bouton « Relancer en administrateur »)."))
    if not env.is_windows:
        return f

    for mod, label in (("bleak", "Module BLE (bleak)"), ("serial", "Module série (pyserial)")):
        ok = importlib.util.find_spec(mod) is not None
        f.append(Finding(OK if ok else ERROR, label, "présent" if ok else "absent",
                         "" if ok else "pip install -r requirements.txt"))

    try:
        services = {s.name: s for s in list_bt_services()}
        for name, (desc, critical) in BT_SERVICES.items():
            s = services.get(name)
            if s is None:
                f.append(Finding(ERROR if critical else WARN, f"Service {name}", "introuvable",
                                 "Composant Windows manquant ou édition de Windows modifiée."))
            elif s.status == "Running":
                f.append(Finding(OK, f"Service {name}", f"{desc} : en cours ({s.start_type})"))
            else:
                hint = ("Type Disabled : « Mettre en Manuel » puis « Démarrer »." if s.start_type == "Disabled"
                        else "Démarrez-le depuis l'onglet Services.")
                f.append(Finding(ERROR if critical else WARN, f"Service {name}",
                                 f"{desc} : {s.status} ({s.start_type})", hint))
    except Exception as e:
        log.exception("Lecture des services")
        f.append(Finding(ERROR, "Lecture des services", str(e), "Voir le journal."))

    try:
        entities = list_pnp_bluetooth()
        adapters = [e for e in entities if is_adapter(e)]
        if not adapters:
            f.append(Finding(ERROR, "Adaptateur Bluetooth", "Aucun adaptateur détecté",
                             "Vérifiez : Bluetooth activé dans le BIOS/UEFI, clé USB branchée, mode avion, "
                             "Gestionnaire de périphériques (« Périphériques inconnus »)."))
        for a in adapters:
            code = a.get("ConfigManagerErrorCode") or 0
            if code:
                f.append(Finding(ERROR, f"Adaptateur : {a.get('Name')}", f"Code {code}",
                                 PROBLEM_CODES.get(code, "Voir le Gestionnaire de périphériques.")))
            else:
                f.append(Finding(OK, f"Adaptateur : {a.get('Name')}", f"État {a.get('Status')}"))
        for e in entities:
            code = e.get("ConfigManagerErrorCode") or 0
            if code and not is_adapter(e) and code != 45:
                f.append(Finding(WARN, f"Appareil : {e.get('Name')}", f"Code {code}",
                                 PROBLEM_CODES.get(code, "")))
    except Exception as e:
        log.exception("Lecture des périphériques")
        f.append(Finding(ERROR, "Lecture des périphériques", str(e), "Voir le journal."))

    try:
        for d in list_bt_drivers():
            name = d.get("DeviceName") or "?"
            if "ENUMERATOR" in name.upper():
                continue
            age = driver_age_years(d.get("DriverDate"))
            detail = f"{d.get('Manufacturer')} · v{d.get('DriverVersion')} · {d.get('DriverDate')} · {d.get('InfName')}"
            if d.get("IsSigned") is False:
                f.append(Finding(ERROR, f"Pilote non signé : {name}", detail,
                                 "Windows 10 x64 exige des pilotes signés ; installez la version du fabricant."))
            elif age is not None and age >= OLD_DRIVER_YEARS:
                f.append(Finding(WARN, f"Pilote ancien : {name}", f"{detail} (~{age:.0f} ans)",
                                 "Installez le dernier pilote du fabricant du PC/de la puce (Intel, Realtek, MediaTek…)."))
            else:
                f.append(Finding(OK, f"Pilote : {name}", detail))
    except Exception as e:
        log.exception("Lecture des pilotes")
        f.append(Finding(WARN, "Lecture des pilotes", str(e)))
    return f


def report_text(findings: list[Finding]) -> str:
    lines = [f"Rapport Bluetooth - {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for x in findings:
        lines.append(f"[{x.level}] {x.title} - {x.detail}")
        if x.hint:
            lines.append(f"        -> {x.hint}")
    return "\n".join(lines)
