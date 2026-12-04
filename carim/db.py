"""SQLite store: remembers every car seen so nothing is ever sent twice."""
import os
import sqlite3
import threading
import time

from .settings import APP_DIR

DB_FILE = os.path.join(APP_DIR, "carim.db")


class Store:
    def __init__(self, path=DB_FILE):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute("""CREATE TABLE IF NOT EXISTS cars(
            uid TEXT PRIMARY KEY, fingerprint TEXT, source TEXT, title TEXT, price INTEGER,
            reg TEXT, km TEXT, city TEXT, country TEXT, url TEXT, first_seen REAL,
            status TEXT)""")  # status: pending | sent | skipped
        self.conn.execute("CREATE INDEX IF NOT EXISTS fp ON cars(fingerprint)")
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(cars)")]
        for col, kind in [("image", "TEXT DEFAULT ''"),          # 1.5
                          ("make", "TEXT DEFAULT ''"), ("fuel", "TEXT DEFAULT ''"),  # 1.6: what the
                          ("kmn", "INTEGER DEFAULT -1"), ("regy", "INTEGER DEFAULT 0"),  # filters need
                          ("regm", "INTEGER DEFAULT 0"), ("damaged", "INTEGER DEFAULT 0"),
                          ("ftext", "TEXT DEFAULT ''"), ("last_seen", "REAL DEFAULT 0"),
                          ("published", "REAL DEFAULT 0")]:   # 1.6: date the ad went online
            if col not in cols:
                self.conn.execute(f"ALTER TABLE cars ADD COLUMN {col} {kind}")
        self.conn.commit()

    def is_empty(self):
        with self.lock:
            return self.conn.execute("SELECT COUNT(*) FROM cars").fetchone()[0] == 0

    def add_if_new(self, car, status):
        """Insert the car. Returns True only if it was never seen (on any site)."""
        with self.lock:
            cur = self.conn.execute("SELECT 1 FROM cars WHERE uid=? OR fingerprint=?",
                                    (car.uid, car.fingerprint))
            if cur.fetchone():
                return False
            now = time.time()
            self.conn.execute(
                "INSERT INTO cars(uid,fingerprint,source,title,price,reg,km,city,country,url,"
                "first_seen,status,image,make,fuel,kmn,regy,regm,damaged,ftext,last_seen,published) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                    car.uid, car.fingerprint, car.source, car.title, car.price, car.reg_label(),
                    car.km_label(), car.city, car.country, car.url, now, status,
                    car.image or "", car.make, car.fuel, car.km, car.reg_year, car.reg_month,
                    int(car.damaged), car.text[:2000], now, car.published or 0))
            self.conn.commit()
            return True

    def update_details(self, car):
        """Keep a known car's data current (price drops, photos, details for the filters)."""
        with self.lock:
            self.conn.execute(
                "UPDATE cars SET price=?, km=?, reg=?, make=?, fuel=?, kmn=?, regy=?, regm=?, "
                "damaged=?, ftext=?, last_seen=?, "
                "published=CASE WHEN ?>0 THEN ? ELSE published END, image=CASE WHEN image IS NULL OR image='' "
                "THEN ? ELSE image END WHERE uid=?", (
                    car.price, car.km_label(), car.reg_label(), car.make, car.fuel, car.km,
                    car.reg_year, car.reg_month, int(car.damaged), car.text[:2000], time.time(),
                    car.published or 0, car.published or 0, car.image or "", car.uid))
            self.conn.commit()

    def set_published(self, uid, ts):
        """ts > 0: the date the ad went online. -1: the site has no date for it (don't retry)."""
        with self.lock:
            self.conn.execute("UPDATE cars SET published=? WHERE uid=?", (ts, uid))
            self.conn.commit()

    def set_image(self, uid, image):
        with self.lock:
            self.conn.execute("UPDATE cars SET image=? WHERE uid=? AND (image IS NULL OR image='')",
                              (image, uid))
            self.conn.commit()

    def pending(self, limit):
        with self.lock:
            return self.conn.execute(
                "SELECT uid,title,price,reg,km,city,country,url,source FROM cars "
                "WHERE status='pending' ORDER BY first_seen LIMIT ?", (limit,)).fetchall()

    def set_status(self, uid, status):
        with self.lock:
            self.conn.execute("UPDATE cars SET status=? WHERE uid=?", (status, uid))
            self.conn.commit()

    def counts(self):
        with self.lock:
            total = self.conn.execute("SELECT COUNT(*) FROM cars").fetchone()[0]
            sent = self.conn.execute("SELECT COUNT(*) FROM cars WHERE status='sent'").fetchone()[0]
        return total, sent

    def stop_auto_queue(self):
        """Cars waiting for an automatic send become plain 'new' listings."""
        with self.lock:
            self.conn.execute("UPDATE cars SET status='new' WHERE status='pending'")
            self.conn.commit()

    def get(self, uid):
        with self.lock:
            return self.conn.execute(
                "SELECT uid,title,price,reg,km,city,country,url,source FROM cars WHERE uid=?",
                (uid,)).fetchone()

    def recent(self, limit=300):
        with self.lock:
            return self.conn.execute(
                "SELECT first_seen,title,price,reg,km,city,country,status,url,uid,source,image,"
                "make,fuel,kmn,regy,regm,damaged,ftext,published FROM cars "
                "ORDER BY first_seen DESC LIMIT ?", (limit,)).fetchall()
