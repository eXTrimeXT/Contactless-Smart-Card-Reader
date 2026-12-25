# autostart.py — включение/отключение автозапуска при входе в систему.
# Windows: HKCU\Software\Microsoft\Windows\CurrentVersion\Run
# Linux:   ~/.config/autostart/<name>.desktop
# macOS:   ~/Library/LaunchAgents/<bundle_id>.plist

import os
import sys
import platform
from pathlib import Path

APP_NAME = "CardReader"
APP_TITLE = "Сканер смарт карт"


def _exec_command() -> str:
    """
    Команда автозапуска. Всегда с --minimized,
    чтобы при входе в систему окно не показывалось.
    """
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'

    here = Path(__file__).resolve().parent
    for candidate in ("main.py", "gui.py"):
        entry = here / candidate
        if entry.exists():
            return f'"{sys.executable}" "{entry}" --minimized'
    return f'"{sys.executable}" --minimized'


# ---------- Windows ----------
def _win_key_path():
    import winreg
    return (winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run")


def _win_is_enabled() -> bool:
    import winreg
    hkey, sub = _win_key_path()
    try:
        with winreg.OpenKey(hkey, sub, 0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def _win_enable() -> bool:
    import winreg
    hkey, sub = _win_key_path()
    try:
        with winreg.OpenKey(hkey, sub, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, _exec_command())
        return True
    except OSError as e:
        print(f"[autostart] win enable error: {e}")
        return False


def _win_disable() -> bool:
    import winreg
    hkey, sub = _win_key_path()
    try:
        with winreg.OpenKey(hkey, sub, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, APP_NAME)
        return True
    except FileNotFoundError:
        return True
    except OSError as e:
        print(f"[autostart] win disable error: {e}")
        return False


# ---------- Linux ----------
def _linux_desktop_file() -> Path:
    cfg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return cfg / "autostart" / f"{APP_NAME.lower()}.desktop"


def _linux_is_enabled() -> bool:
    return _linux_desktop_file().exists()


def _linux_enable() -> bool:
    path = _linux_desktop_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        cmd = _exec_command().replace('"', '')
        path.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={APP_TITLE}\n"
            f"Exec={cmd}\n"
            "X-GNOME-Autostart-enabled=true\n"
            "Terminal=false\n",
            encoding="utf-8",
        )
        return True
    except OSError as e:
        print(f"[autostart] linux enable error: {e}")
        return False


def _linux_disable() -> bool:
    try:
        _linux_desktop_file().unlink(missing_ok=True)
        return True
    except OSError as e:
        print(f"[autostart] linux disable error: {e}")
        return False


# ---------- macOS ----------
def _mac_plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{APP_NAME.lower()}.plist"


def _mac_is_enabled() -> bool:
    return _mac_plist().exists()


def _mac_enable() -> bool:
    import plistlib
    path = _mac_plist()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        cmd = _exec_command().strip('"')
        parts = cmd.split('" "')
        # Простейший разбор: exe и, если есть, скрипт
        program = parts[0].strip('"')
        args = [p.strip('"') for p in parts[1:]]
        data = {
            "Label": APP_NAME.lower(),
            "ProgramArguments": [program, *args],
            "RunAtLoad": True,
        }
        with path.open("wb") as f:
            plistlib.dump(data, f)
        return True
    except Exception as e:
        print(f"[autostart] mac enable error: {e}")
        return False


def _mac_disable() -> bool:
    try:
        _mac_plist().unlink(missing_ok=True)
        return True
    except OSError as e:
        print(f"[autostart] mac disable error: {e}")
        return False


# ---------- Публичный API ----------
def is_enabled() -> bool:
    system = platform.system()
    if system == "Windows":
        return _win_is_enabled()
    if system == "Linux":
        return _linux_is_enabled()
    if system == "Darwin":
        return _mac_is_enabled()
    return False


def enable() -> bool:
    system = platform.system()
    if system == "Windows":
        return _win_enable()
    if system == "Linux":
        return _linux_enable()
    if system == "Darwin":
        return _mac_enable()
    return False


def disable() -> bool:
    system = platform.system()
    if system == "Windows":
        return _win_disable()
    if system == "Linux":
        return _linux_disable()
    if system == "Darwin":
        return _mac_disable()
    return False


def set_enabled(on: bool) -> bool:
    return enable() if on else disable()