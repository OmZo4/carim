"""La fenêtre CARim (simple, en français)."""
import os
import queue
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from .engine import Engine
from .settings import BRANDS, COUNTRY_NAMES, Settings

FIELDS = [  # (réglage, libellé, type)
    ("max_price", "Prix maximum (€)", int),
    ("min_price", "Prix minimum (€)", int),
    ("max_age_years", "Âge maximum (ans)", int),
    ("max_km", "Kilométrage max (0 = illimité)", int),
    ("home_zip", "Autour du code postal", str),
    ("radius_km", "Distance maximum (km)", int),
    ("interval_minutes", "Chercher toutes les (minutes)", int),
    ("contact_phone", "Envoyer aussi à (n° avec indicatif)", str),
    ("error_phone", "Prévenir en cas de problème (n°)", str),
    ("max_messages_per_scan", "Messages max par recherche", int),
    ("models", "Modèles (ex. Spring, Zoe, 208 ; vide = tous)", str),
]
CHECKS = [
    ("send_to_self", "Envoyer les annonces sur mon WhatsApp"),
    ("include_electric", "100 % électrique"),
    ("include_plugin_hybrid", "Hybride rechargeable"),
    ("hide_microcars", "Masquer les voitures sans permis (Ami, Ligier…)"),
    ("hide_damaged", "Masquer les voitures accidentées"),
    ("hide_battery_rental", "Masquer les voitures avec batterie en location"),
    ("use_autoscout24", "Site : AutoScout24 (FR, DE, BE, LU, NL)"),
    ("use_mobilede", "Site : mobile.de (bloqué par le site, laisser décoché)"),
    ("use_leboncoin", "Site : Leboncoin (France)"),
    ("auto_send", "Envoyer automatiquement chaque nouvelle annonce (sinon : seulement au clic)"),
]
STATUS_LABELS = {"sent": "Envoyée ✓", "pending": "En attente d'envoi", "skipped": "Déjà en ligne",
                 "new": "Déjà vue"}
NEW_FOR_HOURS = 24   # a listing shows "Nouvelle annonce" during its first 24 hours


class App:
    def __init__(self):
        self.settings = Settings.load()
        self.root = tk.Tk()
        self.root.title("CARim – voitures électriques pas chères")
        self.root.geometry("1040x720")
        self.root.minsize(820, 560)
        self.icon_img = None
        icon = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "carim_small.png")
        if os.path.exists(icon):
            try:
                self.icon_img = tk.PhotoImage(file=icon)
                self.root.iconphoto(True, self.icon_img)
                self.header_img = self.icon_img.subsample(3, 3)
            except tk.TclError:
                self.icon_img = None
        self.logq = queue.Queue()
        self.engine = Engine(self.settings, log=self.logq.put,
                             on_change=lambda: self.logq.put(None))
        self._build()
        self._refresh_table()
        self.root.after(300, self._poll)
        self.root.protocol("WM_DELETE_WINDOW", self._quit)
        self.engine.start()   # démarre tout seul : aucun bouton à cliquer

    # ---------- fenêtre principale ----------
    TEAL, GREEN, INK, MUTED, BG = "#0a7d8c", "#11c26d", "#14232b", "#6b7a84", "#f4f7f8"

    def _build(self):
        try:
            import sv_ttk   # Windows 11 look
            sv_ttk.set_theme("light")
        except Exception:
            pass
        ui = "Segoe UI"
        style = ttk.Style()
        style.configure("Treeview", rowheight=32, font=(ui, 10))
        style.configure("Treeview.Heading", font=(ui, 10, "bold"))
        style.configure("TButton", font=(ui, 10))
        style.configure("Accent.TButton", font=(ui, 10, "bold"))
        self.root.configure(bg=self.BG)

        # Bandeau du haut
        head = tk.Frame(self.root, bg=self.TEAL, height=72)
        head.pack(fill="x")
        if self.icon_img:
            self.head_icon = self.icon_img.subsample(2, 2)
            tk.Label(head, image=self.head_icon, bg=self.TEAL).pack(side="left", padx=(18, 10), pady=8)
        brand = tk.Frame(head, bg=self.TEAL)
        brand.pack(side="left", pady=8)
        name = tk.Frame(brand, bg=self.TEAL)
        name.pack(anchor="w")
        tk.Label(name, text="CAR", font=(ui, 22, "bold"), fg="white", bg=self.TEAL).pack(side="left")
        tk.Label(name, text="im", font=(ui, 22, "bold"), fg="#7dffb8", bg=self.TEAL).pack(side="left")
        from . import __version__
        tk.Label(name, text=f"  v{__version__}", font=(ui, 10), fg="#cdeff2",
                 bg=self.TEAL).pack(side="left", anchor="s", pady=(0, 6))
        tk.Label(brand, text="Voitures électriques à petit prix, direct sur WhatsApp",
                 font=(ui, 10), fg="#cdeff2", bg=self.TEAL).pack(anchor="w")
        ttk.Button(head, text="⚙  Réglages", command=self._open_settings).pack(side="right", padx=18)

        # Boutons (placés avant la liste pour rester visibles même sur petit écran)
        bottom = tk.Frame(self.root, bg=self.BG)
        bottom.pack(side="bottom", fill="x", padx=18, pady=14)
        ttk.Button(bottom, text="📲  Envoyer sur WhatsApp", style="Accent.TButton",
                   command=self._send_selected).pack(side="left")
        ttk.Button(bottom, text="🔍  Chercher maintenant",
                   command=self.engine.scan_now).pack(side="left", padx=8)
        ttk.Button(bottom, text="Message de test", command=self.engine.send_test).pack(side="left")
        self.logline = tk.Label(bottom, text="", font=(ui, 9), fg=self.MUTED, bg=self.BG, anchor="e")
        self.logline.pack(side="right")
        self.history = []

        body = tk.Frame(self.root, bg=self.BG)
        body.pack(fill="both", expand=True, padx=18, pady=(14, 0))

        # Bandeau d'état (couleur selon la situation)
        self.status_box = tk.Frame(body, bg="#e6f4ea")
        self.status_box.pack(fill="x")
        self.status_bar = tk.Frame(self.status_box, bg=self.GREEN, width=6)
        self.status_bar.pack(side="left", fill="y")
        self.status = tk.Label(self.status_box, text="Démarrage…", font=(ui, 12, "bold"),
                               bg="#e6f4ea", fg="#145a2a", anchor="w", justify="left",
                               padx=14, pady=12, wraplength=900)
        self.status.pack(side="left", fill="x", expand=True)

        # Trois cartes de chiffres
        cards = tk.Frame(body, bg=self.BG)
        cards.pack(fill="x", pady=12)
        self.card_vals = {}
        for i, (key, label, color) in enumerate([
                ("found", "Voitures trouvées", self.TEAL),
                ("new", "Nouvelles annonces (24 h)", "#1a73e8"),
                ("sent", "Envoyées sur WhatsApp", self.GREEN),
                ("next", "Prochaine recherche", "#f0a500")]):
            card = tk.Frame(cards, bg="white", highlightbackground="#dde5e8", highlightthickness=1)
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
            cards.columnconfigure(i, weight=1)
            tk.Frame(card, bg=color, height=4).pack(fill="x")
            v = tk.Label(card, text="–", font=(ui, 22, "bold"), fg=self.INK, bg="white")
            v.pack(anchor="w", padx=14, pady=(8, 0))
            tk.Label(card, text=label, font=(ui, 10), fg=self.MUTED, bg="white").pack(
                anchor="w", padx=14, pady=(0, 10))
            self.card_vals[key] = v

        # Liste des voitures
        tk.Label(body, text="Double-clic sur une voiture pour voir l'annonce  •  "
                            "Sélectionnez-la puis « Envoyer sur WhatsApp »",
                 font=(ui, 9), fg=self.MUTED, bg=self.BG).pack(anchor="w", pady=(0, 4))
        cols = ("date", "voiture", "prix", "année", "km", "lieu", "statut")
        heads = ("Ajoutée", "Voiture", "Prix", "Année", "Km", "Lieu", "Statut")
        widths = (100, 270, 80, 70, 95, 180, 175)
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(frame, columns=cols, show="headings", selectmode="extended")
        for c, h, w in zip(cols, heads, widths):
            self.table.heading(c, text=h, anchor="w")
            self.table.column(c, width=w, anchor="w", stretch=(c in ("voiture", "lieu")))
        self.table.tag_configure("odd", background="#f7fafb")
        self.table.tag_configure("sent", foreground="#138a4b")
        self.table.tag_configure("pending", foreground="#b56b00")
        self.table.tag_configure("new", foreground="#0b57d0", background="#e8f0fe",
                                 font=("Segoe UI", 10, "bold"))
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=sb.set)
        self.table.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.table.bind("<Double-1>", self._open_listing)
        self.empty = tk.Label(frame, text="", font=("Segoe UI", 11), fg=self.MUTED, bg="#fafafa",
                              justify="center", wraplength=640)
        self.urls = {}

    def _status_text(self):
        e, s = self.engine, self.settings
        if not e.running:
            return "⏹  Arrêté. Fermez et rouvrez CARim pour relancer.", "#fdecea", "#8a1c1c", "#d93025"
        if s.whatsapp_enabled and e.whatsapp_ok is None:
            return ("📱  Connexion à WhatsApp… Si un code QR s'affiche dans la fenêtre du navigateur : "
                    "sur le téléphone, WhatsApp ▸ Appareils connectés ▸ Connecter un appareil, "
                    "puis scannez le code (une seule fois)."), "#fff4e0", "#7a4a00", "#f0a500"
        if s.whatsapp_enabled and e.whatsapp_ok is False:
            return ("⚠  WhatsApp n'est pas connecté. Scannez le code QR dans la fenêtre du navigateur "
                    "(WhatsApp ▸ Appareils connectés ▸ Connecter un appareil)."), "#fff4e0", "#7a4a00", "#f0a500"
        how = ("chaque nouvelle voiture part sur WhatsApp." if s.auto_send else
               "les nouvelles annonces s'affichent en bleu. Pour en partager une : cliquez dessus "
               "puis « Envoyer sur WhatsApp ».")
        return (f"✅  CARim cherche toutes les {s.interval_minutes} minutes : {how} "
                "Laissez CARim ouvert (vous pouvez le réduire)."), \
            "#e6f4ea", "#145a2a", self.GREEN

    def _refresh_table(self):
        self.table.delete(*self.table.get_children())
        self.urls.clear()
        self.uids = {}
        from types import SimpleNamespace
        from .filters import brand_matches, model_matches
        new_count = 0
        for seen, title, price, reg, km, city, country, status, url, uid in self.engine.store.recent():
            car = SimpleNamespace(make=title.split(" ")[0], title=title, text=title)
            if (self.settings.brands and not brand_matches(car, self.settings.brands)) or \
                    not model_matches(car, self.settings.models) or price > self.settings.max_price:
                continue
            n = len(self.urls)
            tags = ("odd",) if n % 2 else ()
            fresh = status in ("new", "pending") and time.time() - seen < NEW_FOR_HOURS * 3600
            label = STATUS_LABELS.get(status, status)
            if fresh:
                tags += ("new",)
                label = "🆕 Nouvelle annonce"
                new_count += 1
            elif status in ("sent", "pending"):
                tags += (status,)
            item = self.table.insert("", "end", tags=tags, values=(
                time.strftime("%d/%m %H:%M", time.localtime(seen)), title, f"{price} €",
                reg, km, f"{city} ({country})", label))
            self.urls[item] = url
            self.uids[item] = uid
        if self.urls:
            self.empty.place_forget()
        else:
            s = self.settings
            extra = (f"\n\nMarques choisies : {', '.join(s.brands)}. Certaines marques (BYD, Tesla…) "
                     f"n'ont presque rien sous {s.max_price} € : augmentez le prix maximum "
                     "ou choisissez d'autres marques dans Réglages.") if s.brands else \
                "\n\nLes nouvelles annonces apparaîtront ici dès qu'elles seront en ligne."
            self.empty.config(text="Aucune voiture ne correspond à vos filtres pour le moment." + extra)
            self.empty.place(relx=0.5, rely=0.5, anchor="center")
        _total, sent = self.engine.store.counts()
        self.card_vals["found"].config(text=str(len(self.urls)))
        self.card_vals["sent"].config(text=str(sent))
        self.card_vals["new"].config(text=str(new_count))

    def _send_selected(self):
        items = self.table.selection()
        if not items:
            messagebox.showinfo("CARim", "Cliquez d'abord sur une voiture dans la liste.")
            return
        for item in items[:5]:
            self.engine.send_one(self.uids[item])
        self.logline.config(text="Envoi sur WhatsApp en cours…")

    def _poll(self):
        changed = False
        while True:
            try:
                msg = self.logq.get_nowait()
            except queue.Empty:
                break
            if msg is None:
                changed = True
            else:
                self.history.append(time.strftime("%H:%M ") + msg)
                self.history = self.history[-200:]
                self.logline.config(text=self.history[-1][:80])
        if changed:
            self._refresh_table()
        if self.engine.new_arrived:
            n, self.engine.new_arrived = self.engine.new_arrived, 0
            self.root.bell()
            self.root.title(f"🆕 {n} nouvelle(s) annonce(s) – CARim")
            self.root.after(60000, lambda: self.root.title("CARim – voitures électriques pas chères"))
        if self.engine.restart_requested and not self.engine.thread.is_alive():
            from . import updater
            self.on_restart()
            updater.restart()
            self.root.destroy()
            return
        text, bg, fg, accent = self._status_text()
        self.status.config(text=text, bg=bg, fg=fg)
        self.status_box.config(bg=bg)
        self.status_bar.config(bg=accent)
        e = self.engine
        self.card_vals["next"].config(
            text=time.strftime("%H:%M", time.localtime(e.next_scan)) if e.next_scan else "…")
        self.root.after(500, self._poll)

    def _open_listing(self, _event):
        for item in self.table.selection():
            webbrowser.open(self.urls.get(item, ""))

    def _quit(self):
        if messagebox.askyesno("CARim", "Si vous fermez CARim, il ne cherche plus de voitures.\n\n"
                                           "Fermer quand même ?"):
            self.engine.stop()
            self.root.after(800, self.root.destroy)

    # ---------- réglages ----------
    def _open_settings(self):
        win = tk.Toplevel(self.root)
        from . import __version__
        win.title(f"Réglages CARim (version {__version__})")
        win.transient(self.root)
        f = ttk.Frame(win, padding=14)
        f.pack(fill="both", expand=True)
        s = self.settings
        own = f"+{s.own_phone}" if s.own_phone else "pas encore détecté"
        ttk.Label(f, text=f"Mon numéro WhatsApp : {own}").grid(row=0, column=0, sticky="w")

        def relink():
            if messagebox.askyesno(
                    "CARim", "Déconnecter ce compte WhatsApp et en connecter un autre ?\n\n"
                    "Un nouveau code QR va s'afficher : scannez-le avec le BON téléphone\n"
                    "(WhatsApp > Appareils connectés > Connecter un appareil).", parent=win):
                win.destroy()
                self.engine.relink_whatsapp()
        ttk.Button(f, text="Changer de compte WhatsApp", command=relink).grid(row=0, column=2, sticky="w", padx=(24, 0))
        vars_, row = {}, 1
        for key, label, kind in FIELDS:
            ttk.Label(f, text=label).grid(row=row, column=0, sticky="w", pady=2)
            v = tk.StringVar(value=str(getattr(s, key)) if getattr(s, key) != 0 or kind is int else "")
            ttk.Entry(f, textvariable=v, width=20).grid(row=row, column=1, sticky="w", padx=(10, 0))
            vars_[key] = (v, kind)
            row += 1
        ttk.Label(f, text="Pays").grid(row=row, column=0, sticky="nw", pady=(8, 0))
        cf = ttk.Frame(f)
        cf.grid(row=row, column=1, sticky="w", pady=(8, 0))
        country_vars = {}
        for i, (code, name) in enumerate(COUNTRY_NAMES.items()):
            v = tk.BooleanVar(value=code in s.countries)
            ttk.Checkbutton(cf, text=name, variable=v).grid(row=i // 2, column=i % 2, sticky="w")
            country_vars[code] = v
        row += 1
        ttk.Label(f, text="Marques\n(rien de choisi\n= toutes)").grid(row=row, column=0, sticky="nw", pady=(8, 0))
        bfr = ttk.Frame(f)
        bfr.grid(row=row, column=1, sticky="w", pady=(8, 0))
        brand_list = tk.Listbox(bfr, selectmode="multiple", height=6, exportselection=False, width=22)
        bsb = ttk.Scrollbar(bfr, orient="vertical", command=brand_list.yview)
        brand_list.configure(yscrollcommand=bsb.set)
        for i, b in enumerate(BRANDS):
            brand_list.insert("end", b)
            if b in s.brands:
                brand_list.selection_set(i)
        brand_list.pack(side="left")
        bsb.pack(side="left", fill="y")
        row += 1
        check_vars = {}
        right = ttk.Frame(f, padding=(24, 0, 0, 0))
        right.grid(row=1, column=2, rowspan=row, sticky="nw")
        ttk.Label(right, text="Options", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        for key, label in CHECKS:
            v = tk.BooleanVar(value=getattr(s, key))
            ttk.Checkbutton(right, text=label, variable=v).pack(anchor="w", pady=1)
            check_vars[key] = v

        def save():
            try:
                for key, (v, kind) in vars_.items():
                    setattr(s, key, kind(v.get().strip() or (0 if kind is int else "")))
            except ValueError:
                messagebox.showerror("CARim", "Chiffres uniquement dans les cases de nombres.", parent=win)
                return
            countries = [c for c, v in country_vars.items() if v.get()]
            if not countries:
                messagebox.showerror("CARim", "Choisissez au moins un pays.", parent=win)
                return
            s.countries = countries
            s.brands = [BRANDS[i] for i in brand_list.curselection()]
            for key, v in check_vars.items():
                setattr(s, key, v.get())
            s.interval_minutes = max(5, s.interval_minutes)
            s.save()
            if not s.auto_send:
                self.engine.store.stop_auto_queue()
            win.destroy()
            self._refresh_table()
            self.engine.scan_now(deep=True)   # new filters: search deeper right away

        bf = ttk.Frame(f)
        bf.grid(row=row, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(bf, text="Annuler", command=win.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(bf, text="Enregistrer", command=save).pack(side="right")

    on_restart = staticmethod(lambda: None)   # set by carim.pyw to free the single-instance lock

    def run(self):
        self.root.mainloop()
