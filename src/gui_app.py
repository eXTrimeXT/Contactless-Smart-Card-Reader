# tkinter_builtin.py - работает на ЛЮБОМ Python, включая 3.14
import tkinter as tk
from tkinter import ttk
import threading
import time
import requests
from smartcard.System import readers
from smartcard.Exceptions import NoCardException


class CardApp:
    def __init__(self):
        self.api_url = "http://gps-test.hmmr.ru/api/get_info_card_user"
        self.is_running = False

        # Настройка окна
        self.root = tk.Tk()
        self.root.title("Система учета рабочего времени")
        self.root.geometry("600x700")
        self.root.configure(bg="#1a1a2e")

        # Стили
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("TFrame", background="#1a1a2e")
        style.configure("TLabel", background="#1a1a2e", foreground="#e0e0e0", font=("Segoe UI", 12))
        style.configure("Title.TLabel", font=("Segoe UI", 18, "bold"), foreground="#ffffff")
        style.configure("Status.TLabel", font=("Consolas", 14), foreground="#64b5f6")
        style.configure("Accent.TButton", font=("Segoe UI", 12, "bold"), padding=15)

        # UI
        main_frame = ttk.Frame(self.root, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="СИСТЕМА УЧЕТА ВРЕМЕНИ",
                  style="Title.TLabel").pack(pady=(0, 20))

        self.status_label = ttk.Label(main_frame, text="⏳ Готов к работе",
                                      style="Status.TLabel")
        self.status_label.pack(pady=10)

        self.btn = ttk.Button(main_frame, text="▶ ЗАПУСТИТЬ",
                              style="Accent.TButton",
                              command=self.toggle_reader)
        self.btn.pack(pady=20, ipadx=30)

        # Таблица
        cols = ("time", "uid", "status", "name")
        self.tree = ttk.Treeview(main_frame, columns=cols, show="headings", height=12)
        for col, text in zip(cols, ["Время", "UID", "Статус", "Сотрудник"]):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=120 if col != "name" else 150)
        self.tree.pack(fill=tk.BOTH, expand=True, pady=10)

        scrollbar = ttk.Scrollbar(self.tree, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def format_uid(self, uid_bytes):
        if len(uid_bytes) >= 4:
            return ' '.join(f'{b:02X}' for b in uid_bytes[:4][::-1]).replace(" ", "")
        return None

    def send_to_server(self, card_id):
        try:
            resp = requests.post(self.api_url, json={"card": card_id}, timeout=60)
            if resp.status_code == 200:
                data = resp.json()
                self.root.after(0, lambda: self.add_row(card_id, "✅ OK", data.get('name', 'N/A')))
                return True
            else:
                self.root.after(0, lambda: self.add_row(card_id, f"❌ {resp.status_code}", f"{resp.json()}"))
                return False
        except Exception as e:
            self.root.after(0, lambda err=e: self.add_row(card_id, "❌ Net", str(err)))
            return False

    def add_row(self, uid, status, name):
        now = time.strftime("%H:%M:%S")
        self.tree.insert("", tk.END, values=(now, uid, status, name))
        self.tree.see(self.tree.get_children()[-1])

    def reader_loop(self):
        r = readers()
        if not r:
            self.root.after(0, lambda: self.status_label.config(text="❌ Нет ридера"))
            return

        self.root.after(0, lambda: self.status_label.config(text="🟢 Жду карту..."))

        while self.is_running:
            try:
                conn = r[0].createConnection()
                conn.connect()
                data, sw1, sw2 = conn.transmit([0xFF, 0xCA, 0x00, 0x00, 0x00])

                if sw1 == 0x90 and sw2 == 0x00:
                    uid = self.format_uid(data)
                    if uid:
                        self.root.after(0, lambda u=uid: self.status_label.config(text=f"📡 {u}"))
                        self.send_to_server(uid)
                        time.sleep(2.5)

                conn.disconnect()
                time.sleep(0.3)
            except NoCardException:
                time.sleep(0.2)
            except Exception as e:
                time.sleep(1)

    def toggle_reader(self):
        if not self.is_running:
            self.is_running = True
            self.btn.config(text="⏹ ОСТАНОВИТЬ")
            t = threading.Thread(target=self.reader_loop, daemon=True)
            t.start()
        else:
            self.is_running = False
            self.btn.config(text="▶ ЗАПУСТИТЬ")
            self.status_label.config(text="⛔ Остановлено")

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    CardApp().run()