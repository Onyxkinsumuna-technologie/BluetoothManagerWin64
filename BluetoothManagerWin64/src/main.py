"""Bluetooth Manager Win64 - interface graphique (tkinter, aucune dépendance externe)."""
from __future__ import annotations

import logging
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

import bt_scanner
import logger_setup
import sys_check

APP_TITLE = "Bluetooth Manager Win64"
VERSION = "1.0.0"
log = logging.getLogger("btm.ui")

LEVEL_COLORS = {sys_check.OK: "#1a7f37", sys_check.INFO: "#0969da",
                sys_check.WARN: "#b35900", sys_check.ERROR: "#cf222e"}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} {VERSION}")
        self.geometry("1000x660")
        self.minsize(880, 560)
        self._q: queue.Queue = queue.Queue()
        self._findings: list = []
        self.status = tk.StringVar(value="Prêt")
        self._build_ui()
        self._attach_log()
        self.after(100, self._poll)
        self.after(300, self._startup_check)

    # ------------------------------------------------------------ infrastructure
    def _poll(self):
        try:
            while True:
                fn, args = self._q.get_nowait()
                fn(*args)
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def run_bg(self, work, done=None, msg="Travail en cours…"):
        self.status.set(msg)

        def target():
            try:
                res, err = work(), None
            except Exception as e:  # noqa: BLE001
                log.exception("Tâche en échec")
                res, err = None, e
            self._q.put((self._finish, (done, res, err)))

        threading.Thread(target=target, daemon=True).start()

    def _finish(self, done, res, err):
        self.status.set("Prêt")
        if err is not None:
            messagebox.showerror(APP_TITLE, bt_scanner.friendly_error(err) if not isinstance(
                err, (bt_scanner.BluetoothError, RuntimeError)) else str(err))
        elif done:
            done(res)

    def _attach_log(self):
        h = logger_setup.CallbackHandler(lambda m, lv: self._q.put((self._append_log, (m, lv))))
        h.setFormatter(logger_setup.make_gui_formatter())
        logging.getLogger(logger_setup.LOGGER_NAME).addHandler(h)

    def _append_log(self, msg, level):
        tag = "err" if level >= logging.ERROR else "warn" if level >= logging.WARNING else "info"
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", msg + "\n", tag)
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _startup_check(self):
        env = sys_check.check_environment()
        log.info("Environnement : %s | 64 bits=%s | admin=%s", env.label, env.supported, env.admin)
        if not env.supported:
            messagebox.showerror(APP_TITLE, "Environnement non pris en charge :\n\n" + "\n".join(env.problems))
            if not env.is_windows:
                self.destroy()
                return
        self.refresh_services()
        self.run_diag()

    # ------------------------------------------------------------ UI
    def _build_ui(self):
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        self._tab_diag(nb)
        self._tab_services(nb)
        self._tab_ble(nb)
        self._tab_devices(nb)
        self._tab_serial(nb)
        self._tab_log(nb)
        ttk.Label(self, textvariable=self.status, anchor="w").pack(fill="x", padx=10, pady=4)

    @staticmethod
    def _tree(parent, cols, widths):
        frame = ttk.Frame(parent)
        tv = ttk.Treeview(frame, columns=cols, show="headings", selectmode="browse")
        for c, w in zip(cols, widths):
            tv.heading(c, text=c)
            tv.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        return frame, tv

    def _tab_diag(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Diagnostic")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text="Lancer le diagnostic", command=self.run_diag).pack(side="left")
        ttk.Button(bar, text="Relancer en administrateur", command=self.elevate).pack(side="left", padx=6)
        ttk.Button(bar, text="Paramètres Bluetooth", command=lambda: os.startfile("ms-settings:bluetooth")
                   if os.name == "nt" else None).pack(side="left")
        ttk.Button(bar, text="Exporter le rapport", command=self.export_report).pack(side="right")
        frame, self.tv_diag = self._tree(f, ("Niveau", "Contrôle", "Détail"), (80, 280, 560))
        frame.pack(fill="both", expand=True, pady=6)
        for lvl, col in LEVEL_COLORS.items():
            self.tv_diag.tag_configure(lvl, foreground=col)
        self.tv_diag.bind("<<TreeviewSelect>>", self._show_hint)
        self.lbl_hint = ttk.Label(f, text="", wraplength=900, justify="left")
        self.lbl_hint.pack(fill="x")

    def _tab_services(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Services")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        for text, cmd in (("Actualiser", self.refresh_services),
                          ("Démarrer", lambda: self.svc_action("start")),
                          ("Arrêter", lambda: self.svc_action("stop")),
                          ("Redémarrer", lambda: self.svc_action("restart")),
                          ("Mettre en Manuel", lambda: self.svc_action("manual"))):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 6))
        frame, self.tv_svc = self._tree(f, ("Nom", "Affichage", "État", "Démarrage"), (200, 360, 120, 120))
        frame.pack(fill="both", expand=True, pady=6)

    def _tab_ble(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Scan BLE")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Label(bar, text="Durée (s) :").pack(side="left")
        self.sp_dur = tk.Spinbox(bar, from_=3, to=30, width=4)
        self.sp_dur.delete(0, "end")
        self.sp_dur.insert(0, "8")
        self.sp_dur.pack(side="left", padx=6)
        for text, cmd in (("Scanner", self.ble_scan), ("Services GATT", self.ble_gatt),
                          ("Appairer", self.ble_pair), ("Supprimer l'appairage", self.ble_unpair)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 6))
        frame, self.tv_ble = self._tree(f, ("Adresse", "Nom", "RSSI", "UUID annoncés"), (160, 250, 60, 460))
        frame.pack(fill="both", expand=True, pady=6)
        self.txt_gatt = scrolledtext.ScrolledText(f, height=8, state="disabled", font=("Consolas", 9))
        self.txt_gatt.pack(fill="x")

    def _tab_devices(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Appareils Windows")
        ttk.Button(f, text="Actualiser", command=self.refresh_devices).pack(anchor="w")
        frame, self.tv_dev = self._tree(f, ("Type", "Nom", "État", "Code", "Identifiant"), (90, 300, 80, 60, 400))
        frame.pack(fill="both", expand=True, pady=6)
        ttk.Label(f, text="Appareils Bluetooth classiques appairés = entrées BTHENUM. "
                          "L'appairage classique se fait dans les Paramètres Windows.").pack(anchor="w")

    def _tab_serial(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Ports série")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text="Actualiser", command=self.refresh_serial).pack(side="left")
        ttk.Button(bar, text="Tester l'ouverture", command=self.serial_test).pack(side="left", padx=6)
        frame, self.tv_ser = self._tree(f, ("Port", "Description", "Bluetooth", "HWID"), (80, 330, 80, 420))
        frame.pack(fill="both", expand=True, pady=6)

    def _tab_log(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Journal")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text="Ouvrir le dossier des logs",
                   command=lambda: os.startfile(logger_setup.log_dir()) if os.name == "nt" else None).pack(side="left")
        self.txt_log = scrolledtext.ScrolledText(f, state="disabled", font=("Consolas", 9))
        self.txt_log.pack(fill="both", expand=True, pady=6)
        self.txt_log.tag_configure("err", foreground="#cf222e")
        self.txt_log.tag_configure("warn", foreground="#b35900")
        self.txt_log.tag_configure("info", foreground="#24292f")

    # ------------------------------------------------------------ actions : diagnostic
    def run_diag(self):
        self.run_bg(sys_check.run_diagnostic, self._show_diag, "Diagnostic en cours…")

    def _show_diag(self, findings):
        self._findings = findings
        self.tv_diag.delete(*self.tv_diag.get_children())
        for i, x in enumerate(findings):
            self.tv_diag.insert("", "end", iid=str(i), values=(x.level, x.title, x.detail), tags=(x.level,))
        errs = sum(x.level == sys_check.ERROR for x in findings)
        warns = sum(x.level == sys_check.WARN for x in findings)
        log.info("Diagnostic terminé : %d erreur(s), %d avertissement(s)", errs, warns)

    def _show_hint(self, _evt=None):
        sel = self.tv_diag.selection()
        if sel:
            x = self._findings[int(sel[0])]
            self.lbl_hint.config(text=("Piste : " + x.hint) if x.hint else "")

    def export_report(self):
        if not self._findings:
            messagebox.showinfo(APP_TITLE, "Lancez d'abord un diagnostic.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="rapport_bluetooth.txt",
                                            filetypes=[("Texte", "*.txt")])
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(sys_check.report_text(self._findings))
            log.info("Rapport exporté : %s", path)

    def elevate(self):
        if sys_check.is_admin():
            messagebox.showinfo(APP_TITLE, "L'application est déjà en administrateur.")
        elif sys_check.relaunch_as_admin():
            self.destroy()
        else:
            messagebox.showwarning(APP_TITLE, "Élévation annulée ou impossible.")

    # ------------------------------------------------------------ actions : services
    def refresh_services(self):
        self.run_bg(sys_check.list_bt_services, self._show_services, "Lecture des services…")

    def _show_services(self, services):
        self.tv_svc.delete(*self.tv_svc.get_children())
        for s in services:
            self.tv_svc.insert("", "end", iid=s.name, values=(s.name, s.display, s.status, s.start_type))

    def svc_action(self, action):
        sel = self.tv_svc.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, "Sélectionnez un service.")
            return
        name = sel[0]

        def work():
            if action == "start":
                return sys_check.start_service(name)
            if action == "stop":
                return sys_check.stop_service(name)
            if action == "manual":
                return sys_check.set_service_manual(name)
            sys_check.stop_service(name)
            return sys_check.start_service(name)

        def done(res):
            ok, msg = res
            (log.info if ok else log.error)("Service %s (%s) : %s", name, action, msg)
            if not ok:
                messagebox.showwarning(APP_TITLE, msg)
            self.refresh_services()

        self.run_bg(work, done, f"Service {name} : {action}…")

    # ------------------------------------------------------------ actions : BLE
    def _selected_ble(self):
        sel = self.tv_ble.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, "Sélectionnez un appareil dans la liste.")
            return None
        return sel[0]

    def ble_scan(self):
        try:
            dur = max(3.0, min(30.0, float(self.sp_dur.get())))
        except ValueError:
            dur = 8.0
        self.run_bg(lambda: bt_scanner.scan_ble(dur), self._show_ble, f"Scan BLE ({dur:.0f} s)…")

    def _show_ble(self, devices):
        self.tv_ble.delete(*self.tv_ble.get_children())
        for d in devices:
            self.tv_ble.insert("", "end", iid=d.address,
                               values=(d.address, d.name, d.rssi if d.rssi is not None else "", ", ".join(d.uuids)[:200]))
        if not devices:
            messagebox.showinfo(APP_TITLE, "Aucun appareil BLE détecté. Vérifiez que l'appareil annonce "
                                           "(mode appairage) et que le Bluetooth est activé.")

    def _set_gatt(self, text):
        self.txt_gatt.configure(state="normal")
        self.txt_gatt.delete("1.0", "end")
        self.txt_gatt.insert("end", text)
        self.txt_gatt.configure(state="disabled")

    def ble_gatt(self):
        addr = self._selected_ble()
        if addr:
            self.run_bg(lambda: bt_scanner.read_gatt(addr),
                        lambda lines: self._set_gatt("\n".join(lines) or "Aucun service."),
                        f"Connexion à {addr}…")

    def ble_pair(self):
        addr = self._selected_ble()
        if addr:
            self.run_bg(lambda: bt_scanner.pair_ble(addr),
                        lambda m: messagebox.showinfo(APP_TITLE, m), f"Appairage {addr}…")

    def ble_unpair(self):
        addr = self._selected_ble()
        if addr and messagebox.askyesno(APP_TITLE, f"Supprimer l'appairage de {addr} ?"):
            self.run_bg(lambda: bt_scanner.unpair_ble(addr),
                        lambda m: messagebox.showinfo(APP_TITLE, m), f"Suppression {addr}…")

    # ------------------------------------------------------------ actions : appareils / série
    def refresh_devices(self):
        self.run_bg(sys_check.list_pnp_bluetooth, self._show_devices, "Lecture des périphériques…")

    def _show_devices(self, ents):
        self.tv_dev.delete(*self.tv_dev.get_children())
        for i, e in enumerate(ents):
            pid = e.get("PNPDeviceID") or ""
            kind = "Adaptateur" if sys_check.is_adapter(e) else "Appairé/BLE"
            self.tv_dev.insert("", "end", iid=str(i), values=(kind, e.get("Name"), e.get("Status"),
                                                              e.get("ConfigManagerErrorCode") or 0, pid))

    def refresh_serial(self):
        self.run_bg(bt_scanner.list_serial_ports, self._show_serial, "Lecture des ports…")

    def _show_serial(self, ports):
        self.tv_ser.delete(*self.tv_ser.get_children())
        for p in ports:
            self.tv_ser.insert("", "end", iid=p.device,
                               values=(p.device, p.description, "oui" if p.bluetooth else "non", p.hwid))

    def serial_test(self):
        sel = self.tv_ser.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, "Sélectionnez un port.")
            return
        dev = sel[0]
        self.run_bg(lambda: bt_scanner.test_serial_open(dev),
                    lambda m: messagebox.showinfo(APP_TITLE, m), f"Test de {dev}…")


def main() -> int:
    logger_setup.setup_logging()
    log.info("Démarrage %s %s", APP_TITLE, VERSION)
    if os.name != "nt":
        print("Cette application ne fonctionne que sous Windows 10/11 64 bits.", file=sys.stderr)
        return 1
    try:
        App().mainloop()
    except Exception:
        log.exception("Erreur fatale")
        try:
            messagebox.showerror(APP_TITLE, f"Erreur fatale. Consultez les logs :\n{logger_setup.log_dir()}")
        except Exception:
            pass
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
