"""
src/sound.py — Надёжное воспроизведение звука с fallback
"""
import sys
import shutil
import subprocess
import threading
from pathlib import Path


def _get_asset_path(name: str) -> Path:
    """
    Получает АБСОЛЮТНЫЙ путь к ресурсам.
    Работает и из исходников, и из .exe (PyInstaller).
    """
    if getattr(sys, '_MEIPASS', None):
        base = Path(sys._MEIPASS)
    else:
        # Ищем папку assets относительно ЭТОГО файла
        # sound.py лежит в src/, значит assets на уровень выше
        base = Path(__file__).resolve().parent.parent

    full_path = base / "assets" / name

    # 🔍 ОТЛАДКА: Выводим путь в консоль, чтобы убедиться что он верный
    print(f"[SOUND] Ищу файл: {full_path}")
    print(f"[SOUND] Файл существует: {full_path.exists()}")

    return full_path


def _play_file_windows(path: Path) -> bool:
    """
    Воспроизведение на Windows.
    Используем mciSendString — он поддерживает MP3, WAV и работает надёжнее winsound.PlaySound.
    """
    try:
        import ctypes
        winmm = ctypes.windll.winmm

        # mciSendString требует C-строку
        cmd_open = f'open "{path}" type mpegvideo alias mediafile'
        cmd_play = 'play mediafile from 0'

        err = winmm.mciSendStringW(cmd_open, None, 0, None)
        if err != 0:
            print(f"[SOUND] mci open error: {err}")
            return False

        err = winmm.mciSendStringW(cmd_play, None, 0, None)
        if err != 0:
            print(f"[SOUND] mci play error: {err}")
            return False

        # Закрываем через 3 секунды (или можно оставить открытым)
        def close_later():
            import time
            time.sleep(3)
            winmm.mciSendStringW('close mediafile', None, 0, None)

        threading.Thread(target=close_later, daemon=True).start()
        return True

    except Exception as e:
        print(f"[SOUND] mci error: {e}")
        return False


def _play_file_unix(path: Path) -> bool:
    """Воспроизведение на macOS/Linux."""
    try:
        if sys.platform == "darwin":
            subprocess.run(["afplay", str(path)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        else:
            for cmd in [["paplay", str(path)], ["aplay", "-q", str(path)]]:
                if shutil.which(cmd[0]):
                    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return True
    except Exception as e:
        print(f"[SOUND] unix play error: {e}")
    return False


def _play_system_beep():
    """Fallback: системный звук."""
    try:
        if sys.platform == "win32":
            import winsound
            winsound.MessageBeep(winsound.MB_OK)
        elif sys.platform == "darwin":
            subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            if shutil.which("beep"):
                subprocess.run(["beep", "-f", "1000", "-l", "150"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def play_card_sound(filename: str = "beep.wav"):
    """
    Главная функция. Играет файл или fallback.
    Всегда запускается в отдельном потоке.
    """
    def _run():
        path = _get_asset_path(filename)

        if not path.exists():
            print(f"[SOUND] ❌ Файл НЕ НАЙДЕН! Включаю fallback.")
            _play_system_beep()
            return

        played = False
        if sys.platform == "win32":
            played = _play_file_windows(path)
        else:
            played = _play_file_unix(path)

        if not played:
            print(f"[SOUND] ❌ Не удалось воспроизвести файл! Включаю fallback.")
            _play_system_beep()
        else:
            print(f"[SOUND] ✅ Файл успешно воспроизведён.")

    threading.Thread(target=_run, daemon=True).start()