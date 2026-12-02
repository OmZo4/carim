"""Lance CARim (double-clic sur l'icône CARim du Bureau)."""
import os
import socket
import sys
import traceback

LOG_DIR = os.path.join(os.path.expanduser("~"), ".carim")


def setup_log():
    """pythonw n'a pas de console : on écrit les erreurs dans ~/.carim/carim.log."""
    os.makedirs(LOG_DIR, exist_ok=True)
    path = os.path.join(LOG_DIR, "carim.log")
    try:
        if os.path.getsize(path) > 2_000_000:
            os.remove(path)
    except OSError:
        pass
    f = open(path, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None or not sys.stdout.isatty():
        sys.stdout = f
        sys.stderr = f


def single_instance():
    """Empêche d'ouvrir CARim deux fois (démarrage de Windows + clic sur l'icône)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 47291))
    except OSError:
        return None
    s.listen(1)
    return s


def message(text, error=False):
    import tkinter as tk
    from tkinter import messagebox
    r = tk.Tk()
    r.withdraw()
    (messagebox.showerror if error else messagebox.showinfo)("CARim", text)
    r.destroy()


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.getcwd())
    setup_log()
    lock = single_instance()
    if lock is None and "--after-update" in sys.argv:
        import time
        for _ in range(20):          # the old CARim is still closing
            time.sleep(0.5)
            lock = single_instance()
            if lock:
                break
    if lock is None:
        message("CARim est déjà ouvert.")
        sys.exit(0)
    try:
        from carim.gui import App
        app = App()
        app.on_restart = lock.close
        app.run()
    except Exception:
        traceback.print_exc()
        message("CARim a rencontré un problème et doit se fermer.\n\n"
                f"Détails dans : {os.path.join(LOG_DIR, 'carim.log')}", error=True)
