# gui.py — современный GUI на CustomTkinter + работа в трее.
# Чтение карт стартует автоматически, кнопки запуска нет.
# Закрытие окна сворачивает в трей; выход — через меню трея.
import os
import sys
import threading
import time
from pathlib import Path

import customtkinter as ctk
import pystray
from PIL import Image, ImageDraw

from src.single_instance import acquire, release
from src.card_service import CardReader, ReadResult
from src import autostart


def _get_asset_path(name: str = "logo/logo_3.ico") -> Path:
    """
    Получает АБСОЛЮТНЫЙ путь к ресурсам.
    Работает и из исходников, и из .exe (PyInstaller).
    """
    if getattr(sys, '_MEIPASS', None):
        base = Path(sys._MEIPASS)
    else:
        # gui.py лежит в src/, значит logo на уровень выше
        base = Path(__file__).resolve().parent.parent

    return base / name


def _make_tray_icon() -> Image.Image:
    """
    Пытается загрузить logo_1.png.
    Если не удалось — рисует запасной синий круг.
    """
    try:
        icon_path = _get_asset_path()
        if icon_path.exists():
            img = Image.open(icon_path)
            # Трей требует размер ~64x64, масштабируем с сохранением пропорций
            return img.resize((64, 64), Image.LANCZOS).convert("RGBA")
    except Exception:
        pass

    # Fallback: программная отрисовка
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, size - 2, size - 2), fill=(26, 26, 46, 255))
    d.rounded_rectangle((14, 20, 50, 44), radius=5,
                        outline=(100, 181, 246, 255), width=3)
    d.line((18, 30, 46, 30), fill=(100, 181, 246, 255), width=2)
    return img


class CardApp:
    def __init__(self, minimized: bool = False):
        # Проверяем лок до создания окна
        if not acquire(on_show=self._show_from_ipc):
            print("Приложение уже запущено.")
            sys.exit(0)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.name = "GPS RS: Сканер смарт карт"

        self._minimized = minimized

        self.root = ctk.CTk()
        self.root.title(self.name)
        self.root.geometry("400x600")
        self.root.minsize(400, 600)

        # Устанавливаем иконку окна Windows
        try:
            icon_path = _get_asset_path()
            if icon_path.exists():
                self.root.iconbitmap(str(icon_path))
        except Exception:
            pass

        self._reader = None
        self._reader_thread = None
        self._closed = False
        self._tray = None

        self._build_ui()
        self._start_reader()
        self._start_tray()

        # Включаем автозапуск по умолчанию
        autostart.set_enabled(True)

    # ---------- UI ----------
    def _build_ui(self):
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self.root, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(24, 8))
        header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            header,
            text=self.name,
            font=ctk.CTkFont(size=20, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        self.status_dot = ctk.CTkLabel(
            header, text="●", text_color="#2ecc71",
            font=ctk.CTkFont(size=18),
        )
        self.status_dot.grid(row=0, column=1, sticky="e", padx=(0, 8))

        self.status_frame = ctk.CTkFrame(self.root, corner_radius=16)
        self.status_frame.grid(row=1, column=0, sticky="ew", padx=24, pady=8)
        self.status_frame.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(
            self.status_frame, text="⏳ Запуск…",
            font=ctk.CTkFont(size=15),
        )
        self.status_label.grid(row=0, column=0, sticky="w", padx=18, pady=14)

        table_frame = ctk.CTkFrame(self.root, corner_radius=16)
        table_frame.grid(row=2, column=0, sticky="nsew", padx=24, pady=(8, 24))
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            table_frame, text="Журнал событий",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#9aa0a6",
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 6))

        self.tree = ctk.CTkScrollableFrame(table_frame, corner_radius=12)
        self.tree.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

        headers = ("Время", "Статус")
        widths  = (80, 110)
        for col, (text, w) in enumerate(zip(headers, widths)):
            self.tree.grid_columnconfigure(col, weight=0)
            ctk.CTkLabel(
                self.tree, text=text,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color="#9aa0a6", width=w, anchor="w",
            ).grid(row=0, column=col, sticky="w", padx=8, pady=(6, 4))

        self._row = 1

    # ---------- Логика ----------
    def _start_reader(self):
        self._reader = CardReader(
            on_card=self._on_card_from_thread,
            on_status=self._on_status_from_thread,
        )
        self._reader_thread = threading.Thread(
            target=self._reader.run, daemon=True
        )
        self._reader_thread.start()

    def _on_card_from_thread(self, result: ReadResult):
        if not self._closed:
            self.root.after(0, self._add_row, result)

    def _on_status_from_thread(self, text: str, kind: str):
        if not self._closed:
            self.root.after(0, self._set_status, text, kind)

    def _set_status(self, text: str, kind: str):
        colors = {"ok": "#2ecc71", "wait": "#64b5f6", "error": "#e74c3c"}
        self.status_label.configure(text=text)
        self.status_dot.configure(text_color=colors.get(kind, "#00ff00"))

    def _add_row(self, r: ReadResult):
        now = time.strftime("%H:%M:%S")
        values = (now, r.status)
        widths = (80, 110)
        for col, (val, w) in enumerate(zip(values, widths)):
            ctk.CTkLabel(
                self.tree, text=val,
                font=ctk.CTkFont(family="Consolas", size=12),
                width=w, anchor="w",
            ).grid(row=self._row, column=col, sticky="w", padx=8, pady=2)
        self._row += 1
        self.root.after(10, lambda: self.tree._parent_canvas.yview_moveto(1.0))

    # ---------- Трей ----------
    def _start_tray(self):
        self._autostart_var = ctk.BooleanVar(value=autostart.is_enabled())

        menu = pystray.Menu(
            pystray.MenuItem("Показать", self._tray_show, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Автозапуск",
                self._tray_toggle_autostart,
                checked=lambda item: self._autostart_var.get(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Выход", self._tray_quit),
        )
        self._tray = pystray.Icon(
            "card_reader",
            _make_tray_icon(),
            title=self.name,
            menu=menu,
        )
        self._tray.run_detached()

    def _tray_toggle_autostart(self, icon=None, item=None):
        # pystray-колбэк из своего потока → перекидываем в главный
        self.root.after(0, self._toggle_autostart)

    def _toggle_autostart(self):
        new_value = not self._autostart_var.get()
        ok = autostart.set_enabled(new_value)
        if ok:
            self._autostart_var.set(new_value)
            state = "включён" if new_value else "выключен"
            self._notify("Автозапуск", f"Автозапуск {state}")
        else:
            self._notify("Автозапуск", "Не удалось изменить настройку")

    def _notify(self, title: str, message: str):
        if self._tray:
            try:
                self._tray.notify(message, title)
            except Exception:
                pass

    def _tray_show(self, icon=None, item=None):
        # Возвращаем окно из трея — только в главном потоке
        self.root.after(0, self._show_window)

    def _show_from_ipc(self):
        # Вызывается из потока IPC → перекидываем в главный поток
        self.root.after(0, self._show_window)

    def _show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _tray_quit(self, icon=None, item=None):
        self.root.after(0, self._shutdown)

    # ---------- Закрытие ----------
    def _on_close(self):
        # Закрытие окна = свернуть в трей, а не выйти
        self.root.withdraw()

    def _shutdown(self):
        """Полный выход: остановить ридер, погасить трей, закрыть окно."""
        if self._closed:
            return
        self._closed = True

        # 1. Остановить ридер
        if self._reader:
            try:
                self._reader.stop()
            except Exception:
                pass

        # 2. Погасить трей
        if self._tray:
            try:
                self._tray.stop()
            except Exception:
                pass
            self._tray = None

        # 3. Освободить лок
        try:
            release()
        except Exception:
            pass

        # 4. Закрыть окно
        try:
            self.root.quit()      # прерывает mainloop
            self.root.destroy()
        except Exception:
            pass

        # 5. Гарантированно убить процесс (включая поток pystray)
        os._exit(0)

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        if self._minimized:
            # Сразу в трей: окно не показываем
            self.root.withdraw()
        self.root.mainloop()


if __name__ == "__main__":
    minimized = "--minimized" in sys.argv
    app = None
    try:
        app = CardApp(minimized=minimized)
        app.run()
    finally:
        # Если вышли по исключению до _shutdown — лок всё равно снимем
        release()