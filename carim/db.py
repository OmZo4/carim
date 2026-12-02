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
        if "image" not in cols:   # added in 1.5
            self.conn.execute("ALTER TABLE cars ADD COLUMN image TEXT DEFAULT ''")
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
            self.conn.execute(
                "INSERT INTO cars(uid,fingerprint,source,title,price,reg,km,city,country,url,"
                "first_seen,status,image) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                    car.uid, car.fingerprint, car.source, car.title, car.price, car.reg_label(),
                    car.km_label(), car.city, car.country, car.url, time.time(), status,
                    car.image or ""))
            self.conn.commit()
            return True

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
                "SELECT first_seen,title,price,reg,km,city,country,status,url,uid,source,image FROM cars "
                "ORDER BY first_seen DESC LIMIT ?", (limit,)).fetchall()
