"""La fenêtre CARim (simple, en français)."""
import os
import queue
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from .engine import Engine
from .images import BIG, THUMB, Photos, placeholder
from .settings import Settings

STATUS_LABELS = {"sent": "Envoyée ✓", "pending": "En attente d'envoi"}
NEW_FOR_HOURS = 24   # a listing shows "Nouvelle annonce" during its first 24 hours


def day_text(ts):
    """04/12/2026 -> "aujourd'hui", "hier" or "le 04/12/2026"."""
    day = time.localtime(ts)
    today = time.localtime()
    if day[:3] == today[:3]:
        return "aujourd'hui"
    if day[:3] == time.localtime(time.time() - 86400)[:3]:
        return "hier"
    return time.strftime("le %d/%m/%Y", day)


def online_text(published, seen, source=""):
    """Text for the "Mise en ligne" column: the real date when the site gives it,
    otherwise the day CARim first saw the ad."""
    if published and published > 0:
        return f"En ligne {day_text(published)}"
    if source == "AutoScout24" and not published:
        return "Date en cours…"     # read from the ad's page in the background
    return f"Vue {day_text(seen)}"


def sort_key(row):
    """Newest ads first. Ads without a date go after the dated ones, unless just found."""
    seen, status, published = row[0], row[7], row[19]
    if published and published > 0:
        return published
    fresh = status in ("new", "pending") and time.time() - seen < NEW_FOR_HOURS * 3600
    return seen if fresh else seen - 10 * 365 * 86400


class NoPhotos:
    thumbs, bigs = {}, {}

    def want(self, uid, url):
        pass

    def poll(self):
        return []


ICON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icon.png")


class App:
    def __init__(self):
        self.settings = Settings.load()
        self.root = tk.Tk()
        self.root.title("CARim – voitures électriques pas chères")
        self.root.geometry("1220x760")
        self.root.minsize(980, 600)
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
        try:
            import importlib.util   # photos need Pillow; without it CARim still works
            if importlib.util.find_spec("PIL") is None:
                raise ImportError("Pillow missing")
            self.photos = Photos()
            self.ph_big = placeholder(BIG, ICON)
            self.ph_thumb = placeholder(THUMB, ICON)
        except Exception:
            self.photos = NoPhotos()
            self.ph_big = tk.PhotoImage(width=BIG[0], height=BIG[1])
            self.ph_thumb = tk.PhotoImage(width=THUMB[0], height=THUMB[1])
        self.rows = {}         # tree item -> row data
        self.items_by_uid = {}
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
        style.configure("Treeview", rowheight=70, font=(ui, 10))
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
        ttk.Button(bottom, text="🔍  Chercher maintenant",
                   command=self._search_now).pack(side="left", padx=(0, 8))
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
        self.status = tk.Label(self.status_box, text="Démarrage…", font=(ui, 11, "bold"),
                               bg="#e6f4ea", fg="#145a2a", anchor="w", justify="left",
                               padx=14, pady=8, wraplength=1100)
        self.status.pack(side="left", fill="x", expand=True)

        # Trois cartes de chiffres
        cards = tk.Frame(body, bg=self.BG)
        cards.pack(fill="x", pady=10)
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
            v = tk.Label(card, text="–", font=(ui, 18, "bold"), fg=self.INK, bg="white")
            v.pack(side="left", padx=(14, 8), pady=8)
            tk.Label(card, text=label, font=(ui, 10), fg=self.MUTED, bg="white",
                     justify="left", wraplength=150).pack(side="left", pady=8)
            self.card_vals[key] = v

        # Liste des voitures (gauche) + fiche de la voiture choisie (droite)
        main = tk.Frame(body, bg=self.BG)
        main.pack(fill="both", expand=True)
        detail = tk.Frame(main, bg="white", highlightbackground="#dde5e8", highlightthickness=1,
                          width=BIG[0] + 28)
        detail.pack(side="right", fill="y", padx=(14, 0))
        detail.pack_propagate(False)
        self._build_detail(detail)

        left = tk.Frame(main, bg=self.BG)
        left.pack(side="left", fill="both", expand=True)
        tk.Label(left, text="Cliquez sur une voiture pour voir sa photo  •  double-clic pour ouvrir l'annonce",
                 font=(ui, 9), fg=self.MUTED, bg=self.BG).pack(anchor="w", pady=(0, 4))
        cols = ("voiture", "prix", "année", "km", "statut")
        heads = ("Voiture", "Prix", "Année", "Km", "Mise en ligne")
        widths = (250, 80, 70, 95, 160)
        frame = ttk.Frame(left)
        frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(frame, columns=cols, show="tree headings", selectmode="extended")
        self.table.column("#0", width=THUMB[0] + 16, stretch=False, anchor="center")
        self.table.heading("#0", text="Photo")
        for c, h, w in zip(cols, heads, widths):
            self.table.heading(c, text=h, anchor="w")
            self.table.column(c, width=w, anchor="w", stretch=(c == "voiture"))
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
        self.table.bind("<<TreeviewSelect>>", lambda _e: self._show_detail())
        self.empty = tk.Label(frame, text="", font=("Segoe UI", 11), fg=self.MUTED, bg="#fafafa",
                              justify="center", wraplength=520)
        self.urls = {}

    def _build_detail(self, box):
        ui = "Segoe UI"
        btns = tk.Frame(box, bg="white")
        btns.pack(side="bottom", fill="x", padx=14, pady=12)
        ttk.Button(btns, text="📲  Envoyer sur WhatsApp", style="Accent.TButton",
                   command=self._send_selected).pack(fill="x")
        ttk.Button(btns, text="🌐  Voir l'annonce", command=self._open_listing).pack(fill="x", pady=(6, 0))
        self.d_photo = tk.Label(box, image=self.ph_big, bg="white")
        self.d_photo.pack(padx=14, pady=(14, 8))
        self.d_badge = tk.Label(box, text="", font=(ui, 9, "bold"), fg="white", bg="#0b57d0",
                                padx=8, pady=2)
        self.d_title = tk.Label(box, text="Choisissez une voiture dans la liste",
                                font=(ui, 14, "bold"), fg=self.INK, bg="white",
                                wraplength=BIG[0], justify="left", anchor="w")
        self.d_title.pack(fill="x", padx=14)
        self.d_price = tk.Label(box, text="", font=(ui, 20, "bold"), fg=self.TEAL, bg="white", anchor="w")
        self.d_price.pack(fill="x", padx=14, pady=(0, 4))
        self.d_line1 = tk.Label(box, text="", font=(ui, 10, "bold"), fg=self.INK, bg="white", anchor="w")
        self.d_line1.pack(fill="x", padx=14)
        self.d_line2 = tk.Label(box, text="", font=(ui, 10), fg=self.MUTED, bg="white", anchor="w",
                                wraplength=BIG[0], justify="left")
        self.d_line2.pack(fill="x", padx=14, pady=(2, 0))

    def _show_detail(self):
        sel = self.table.selection()
        if not sel or sel[0] not in self.rows:
            return
        r = self.rows[sel[0]]
        self.d_photo.config(image=self.photos.bigs.get(r["uid"], self.ph_big))
        self.d_title.config(text=r["title"])
        self.d_price.config(text=f"{r['price']:,} €".replace(",", " "))
        self.d_line1.config(text=f"📅 {r['reg']}      🛣 {r['km']}")
        self.d_line2.config(text=f"🕒 {r['online']}\n📍 {r['city']} ({r['country']})  •  "
                                 f"{r['source'] or ''}")
        if r["fresh"]:
            self.d_badge.config(text="NOUVELLE ANNONCE", bg="#0b57d0")
        elif r["status"] == "sent":
            self.d_badge.config(text="ENVOYÉE SUR WHATSAPP ✓", bg="#138a4b")
        else:
            self.d_badge.config(text="")
        if self.d_badge.cget("text"):
            self.d_badge.pack(before=self.d_title, anchor="w", padx=14, pady=(0, 6))
        else:
            self.d_badge.pack_forget()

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
               "les nouvelles annonces sont en bleu.")
        return (f"✅  CARim cherche toutes les {s.interval_minutes} minutes, {how} "
                "Laissez-le ouvert (vous pouvez le réduire)."), \
            "#e6f4ea", "#145a2a", self.GREEN

    def _refresh_table(self):
        sel = self.table.selection()
        selected_uid = self.uids.get(sel[0]) if sel and hasattr(self, "uids") else None
        self.table.delete(*self.table.get_children())
        self.urls.clear()
        self.uids = {}
        from .filters import listing_from_row, visible
        new_count = 0
        self.rows.clear()
        self.items_by_uid.clear()
        for (seen, title, price, reg, km, city, country, status, url, uid, source, image,
             make, fuel, kmn, regy, regm, damaged, ftext, published) in sorted(
                self.engine.store.recent(1000), key=sort_key, reverse=True):
            car = listing_from_row(title, price, reg, km, country, source, make, fuel, kmn,
                                   regy, regm, damaged, ftext)
            if not visible(car, self.settings):
                continue
            n = len(self.urls)
            tags = ("odd",) if n % 2 else ()
            fresh = status in ("new", "pending") and time.time() - seen < NEW_FOR_HOURS * 3600
            online = online_text(published, seen, source)
            label = online
            if fresh:
                tags += ("new",)
                label = f"🆕 Nouvelle annonce\n{online}"
                new_count += 1
            elif status in ("sent", "pending"):
                tags += (status,)
                label = f"{STATUS_LABELS[status]}\n{online}"
            item = self.table.insert("", "end", tags=tags,
                                     image=self.photos.thumbs.get(uid, self.ph_thumb), values=(
                f"{title}\n{city} ({country})", f"{price} €", reg, km, label))
            self.urls[item] = url
            self.uids[item] = uid
            self.items_by_uid[uid] = item
            self.rows[item] = dict(uid=uid, title=title, price=price, reg=reg, km=km, city=city,
                                   country=country, status=status, url=url, source=source,
                                   seen=seen, fresh=fresh, online=online)
            self.photos.want(uid, image)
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
        if selected_uid in self.items_by_uid:
            self.table.selection_set(self.items_by_uid[selected_uid])
        elif self.urls and not self.table.selection():
            self.table.selection_set(next(iter(self.urls)))
        _total, sent = self.engine.store.counts()
        self.card_vals["found"].config(text=str(len(self.urls)))
        self.card_vals["sent"].config(text=str(sent))
        self.card_vals["new"].config(text=str(new_count))

    def _search_now(self):
        """Re-apply the filters to the list right away, then search the sites again."""
        self._refresh_table()
        self.logline.config(text="Recherche en cours…")
        self.engine.scan_now(deep=True)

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
        for uid in self.photos.poll():
            item = self.items_by_uid.get(uid)
            if item and self.table.exists(item):
                self.table.item(item, image=self.photos.thumbs[uid])
                if item in self.table.selection():
                    self._show_detail()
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

    def _open_listing(self, _event=None):
        for item in self.table.selection():
            webbrowser.open(self.urls.get(item, ""))

    def _quit(self):
        if messagebox.askyesno("CARim", "Si vous fermez CARim, il ne cherche plus de voitures.\n\n"
                                           "Fermer quand même ?"):
            self.engine.stop()
            self.root.after(800, self.root.destroy)

    # ---------- réglages ----------
    def _open_settings(self):
        from .settings_window import SettingsWindow
        SettingsWindow(self)

    def settings_saved(self):
        if not self.settings.auto_send:
            self.engine.store.stop_auto_queue()
        self._refresh_table()
        self.engine.scan_now(deep=True)   # new filters: search deeper right away

    on_restart = staticmethod(lambda: None)   # set by carim.pyw to free the single-instance lock

    def run(self):
        self.root.mainloop()
