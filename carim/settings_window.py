"""Fenêtre « Réglages » : onglets clairs, gros boutons, interrupteurs."""
import tkinter as tk
from tkinter import messagebox, ttk

from . import __version__
from .settings import BRANDS, COUNTRY_NAMES

TEAL, MUTED, INK = "#0a7d8c", "#6b7a84", "#14232b"
UI = "Segoe UI"


class SettingsWindow:
    def __init__(self, app):
        self.app = app
        self.s = app.settings
        self.win = win = tk.Toplevel(app.root)
        win.title(f"Réglages – CARim v{__version__}")
        win.transient(app.root)
        win.geometry("800x620")
        win.minsize(700, 540)
        win.configure(bg="white")
        self.vars = {}

        head = tk.Frame(win, bg=TEAL)
        head.pack(fill="x")
        tk.Label(head, text="⚙  Réglages", font=(UI, 16, "bold"), fg="white", bg=TEAL).pack(
            side="left", padx=18, pady=12)
        tk.Label(head, text=f"CARim v{__version__}", font=(UI, 10), fg="#cdeff2", bg=TEAL).pack(
            side="right", padx=18)

        foot = tk.Frame(win, bg="white")
        foot.pack(side="bottom", fill="x", padx=18, pady=14)
        ttk.Button(foot, text="Enregistrer", style="Accent.TButton", command=self.save).pack(
            side="right")
        ttk.Button(foot, text="Annuler", command=win.destroy).pack(side="right", padx=8)
        tk.Label(foot, text="Les changements s'appliquent tout de suite après « Enregistrer ».",
                 font=(UI, 9), fg=MUTED, bg="white").pack(side="left")

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=18, pady=(14, 0))
        for title, build in [("🔎  Recherche", self.tab_search), ("📍  Zone", self.tab_zone),
                             ("🚗  Marques", self.tab_brands), ("📱  WhatsApp", self.tab_whatsapp),
                             ("🛠  Avancé", self.tab_advanced)]:
            page = ttk.Frame(nb, padding=18)
            nb.add(page, text=title)
            build(page)

    # ---------- petits outils ----------
    def section(self, parent, text, hint=None):
        tk.Label(parent, text=text, font=(UI, 11, "bold"), fg=INK, bg=self._bg(parent)).pack(
            anchor="w", pady=(10, 0))
        if hint:
            tk.Label(parent, text=hint, font=(UI, 9), fg=MUTED, bg=self._bg(parent),
                     wraplength=660, justify="left").pack(anchor="w")

    @staticmethod
    def _bg(widget):
        try:
            return ttk.Style().lookup("TFrame", "background") or "white"
        except tk.TclError:
            return "white"

    def number(self, parent, key, label, lo, hi, step, suffix="", hint=None):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=5)
        ttk.Label(row, text=label, width=30).pack(side="left")
        v = tk.StringVar(value=str(getattr(self.s, key)))
        ttk.Spinbox(row, from_=lo, to=hi, increment=step, textvariable=v, width=10).pack(side="left")
        if suffix:
            ttk.Label(row, text=suffix, foreground=MUTED).pack(side="left", padx=6)
        if hint:
            ttk.Label(row, text=hint, foreground=MUTED, font=(UI, 9)).pack(side="left", padx=10)
        self.vars[key] = (v, int)

    def text(self, parent, key, label, hint=None, width=28):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(5, 0 if hint else 5))
        ttk.Label(row, text=label, width=30).pack(side="left")
        v = tk.StringVar(value=str(getattr(self.s, key) or ""))
        ttk.Entry(row, textvariable=v, width=width).pack(side="left")
        if hint:
            h = ttk.Frame(parent)
            h.pack(fill="x", pady=(1, 5))
            ttk.Label(h, text="", width=30).pack(side="left")
            ttk.Label(h, text=hint, foreground=MUTED, font=(UI, 9)).pack(side="left")
        self.vars[key] = (v, str)

    def switch(self, parent, key, label):
        v = tk.BooleanVar(value=getattr(self.s, key))
        ttk.Checkbutton(parent, text=label, variable=v, style="Switch.TCheckbutton").pack(
            anchor="w", pady=4)
        self.vars[key] = (v, bool)

    # ---------- onglets ----------
    def tab_search(self, p):
        self.section(p, "Prix et âge")
        self.number(p, "max_price", "Prix maximum", 1000, 200000, 500, "€")
        self.number(p, "min_price", "Prix minimum", 0, 200000, 500, "€", "évite les locations au mois")
        self.number(p, "max_age_years", "Âge maximum", 1, 20, 1, "ans", "5 ans = FCR Tunisie")
        self.number(p, "max_km", "Kilométrage maximum", 0, 400000, 10000, "km", "0 = pas de limite")
        cols = ttk.Frame(p)
        cols.pack(fill="x")
        p = ttk.Frame(cols)
        p.pack(side="left", anchor="n", padx=(0, 40))
        self.section(p, "Type de voiture")
        self.switch(p, "include_electric", "100 % électrique")
        self.switch(p, "include_plugin_hybrid", "Hybride rechargeable")
        p = ttk.Frame(cols)
        p.pack(side="left", anchor="n")
        self.section(p, "Masquer")
        self.switch(p, "hide_microcars", "Les voitures sans permis (Ami, Ligier…)")
        self.switch(p, "hide_damaged", "Les voitures accidentées")
        self.switch(p, "hide_battery_rental", "Les voitures avec batterie en location")

    def tab_zone(self, p):
        self.section(p, "Autour de chez vous")
        self.text(p, "home_zip", "Code postal de départ", "94350 = Villiers-sur-Marne", width=10)
        row = ttk.Frame(p)
        row.pack(fill="x", pady=8)
        ttk.Label(row, text="Distance maximum", width=30).pack(side="left")
        v = tk.IntVar(value=int(self.s.radius_km))
        val = ttk.Label(row, text=f"{v.get()} km", width=9, font=(UI, 10, "bold"))
        ttk.Scale(row, from_=50, to=1500, variable=v, length=300,
                  command=lambda x: (v.set(int(float(x)) // 50 * 50),
                                     val.config(text=f"{v.get()} km"))).pack(side="left")
        val.pack(side="left", padx=10)
        self.vars["radius_km"] = (v, int)
        tk.Label(p, text="Repères : Bruxelles ≈ 270 km  •  Cologne ≈ 400 km  •  Berlin ≈ 880 km  "
                         "•  Munich ≈ 690 km", font=(UI, 9), fg=MUTED,
                 bg=self._bg(p)).pack(anchor="w")
        self.section(p, "Pays")
        grid = ttk.Frame(p)
        grid.pack(anchor="w", pady=4)
        self.country_vars = {}
        for i, (code, name) in enumerate(COUNTRY_NAMES.items()):
            cv = tk.BooleanVar(value=code in self.s.countries)
            ttk.Checkbutton(grid, text=name, variable=cv, style="Switch.TCheckbutton").grid(
                row=i // 3, column=i % 3, sticky="w", padx=(0, 30), pady=4)
            self.country_vars[code] = cv

    def tab_brands(self, p):
        self.section(p, "Marques", "Aucune cochée = toutes les marques. "
                                   "Astuce : BYD, Tesla… ont très peu de voitures sous 10 000 €.")
        top = ttk.Frame(p)
        top.pack(fill="x", pady=(6, 4))
        grid = ttk.Frame(p)
        grid.pack(anchor="w")
        self.brand_vars = {}
        for i, b in enumerate(BRANDS):
            bv = tk.BooleanVar(value=b in self.s.brands)
            ttk.Checkbutton(grid, text=b, variable=bv).grid(row=i // 5, column=i % 5, sticky="w",
                                                           padx=(0, 18), pady=2)
            self.brand_vars[b] = bv
        ttk.Button(top, text="Tout décocher (toutes les marques)",
                   command=lambda: [bv.set(False) for bv in self.brand_vars.values()]).pack(side="left")
        self.section(p, "Modèles", "Séparés par des virgules. Vide = tous les modèles.")
        self.text(p, "models", "Modèles", "ex. Spring, Zoe, 208, Twingo", width=34)

    def tab_whatsapp(self, p):
        self.section(p, "Compte WhatsApp")
        row = ttk.Frame(p)
        row.pack(fill="x", pady=6)
        own = f"+{self.s.own_phone}" if self.s.own_phone else "pas encore connecté"
        ttk.Label(row, text="Connecté avec le numéro :", width=30).pack(side="left")
        ttk.Label(row, text=own, font=(UI, 11, "bold")).pack(side="left")
        ttk.Button(row, text="Changer de compte", command=self.relink).pack(side="right")
        self.section(p, "Qui reçoit les annonces")
        self.switch(p, "send_to_self", "Moi (mon propre WhatsApp, discussion « Vous »)")
        self.text(p, "contact_phone", "Et aussi à", "numéro avec indicatif, ex. +216 12 345 678 (vide = personne)")
        self.switch(p, "auto_send", "Envoyer automatiquement chaque nouvelle annonce "
                                    "(sinon : seulement quand je clique)")
        self.section(p, "En cas de problème")
        self.text(p, "error_phone", "Prévenir ce numéro", "reçoit un message WhatsApp si CARim a un souci")
        row = ttk.Frame(p)
        row.pack(fill="x", pady=(14, 0))
        ttk.Button(row, text="📱  Envoyer un message de test",
                   command=self.app.engine.send_test).pack(side="left")

    def tab_advanced(self, p):
        self.section(p, "Sites")
        self.switch(p, "use_autoscout24", "AutoScout24 (France, Allemagne, Belgique, Luxembourg, Pays-Bas)")
        self.switch(p, "use_leboncoin", "Leboncoin (France)")
        self.switch(p, "use_aramisauto", "Aramis Auto (France, voitures livrées partout)")
        self.switch(p, "use_mobilede", "mobile.de (bloque les robots : laisser éteint)")
        self.section(p, "Rythme")
        self.number(p, "interval_minutes", "Chercher toutes les", 5, 240, 5, "minutes")
        self.number(p, "max_messages_per_scan", "Messages max par recherche", 1, 50, 1, "",
                    "pour l'envoi automatique")

    # ---------- actions ----------
    def relink(self):
        if messagebox.askyesno(
                "CARim", "Déconnecter ce compte WhatsApp et en connecter un autre ?\n\n"
                "Un nouveau code QR va s'afficher : scannez-le avec le BON téléphone\n"
                "(WhatsApp > Appareils connectés > Connecter un appareil).", parent=self.win):
            self.win.destroy()
            self.app.engine.relink_whatsapp()

    def save(self):
        s = self.s
        try:
            for key, (v, kind) in self.vars.items():
                raw = v.get()
                if kind is int:
                    setattr(s, key, int(float(str(raw).strip() or 0)))
                elif kind is bool:
                    setattr(s, key, bool(raw))
                else:
                    setattr(s, key, str(raw).strip())
        except ValueError:
            messagebox.showerror("CARim", "Chiffres uniquement dans les cases de nombres.",
                                 parent=self.win)
            return
        countries = [c for c, v in self.country_vars.items() if v.get()]
        if not countries:
            messagebox.showerror("CARim", "Choisissez au moins un pays (onglet Zone).", parent=self.win)
            return
        if not (s.include_electric or s.include_plugin_hybrid):
            messagebox.showerror("CARim", "Choisissez au moins un type de voiture (onglet Recherche).",
                                 parent=self.win)
            return
        s.countries = countries
        s.brands = [b for b, v in self.brand_vars.items() if v.get()]
        s.interval_minutes = max(5, s.interval_minutes)
        s.save()
        self.win.destroy()
        self.app.settings_saved()
