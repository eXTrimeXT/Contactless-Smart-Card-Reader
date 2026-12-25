# single_instance.py — защита от второго экземпляра приложения.
# Лок-файл содержит PID. Если процесс с этим PID уже не существует,
# лок считается устаревшим и перезаписывается.

import os
import sys
from pathlib import Path

LOCK_NAME = ".card_reader.lock"


def _lock_path() -> Path:
    # Лок кладём в домашний каталог, чтобы он не мешал git и не зависел от cwd
    return Path.home() / LOCK_NAME


def _pid_alive(pid: int) -> bool:
    """Проверяет, существует ли процесс с данным PID."""
    if pid <= 0:
        return False
    try:
        # os.kill(pid, 0) не убивает процесс, а только проверяет его наличие
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        # Процесс есть, но мы не имеем прав на сигнал — значит, он жив
        return True
    except OSError:
        return False


def acquire() -> bool:
    """
    Пытается захватить лок.
    Возвращает True, если лок получен (можно запускаться),
    False — если уже запущен другой экземпляр.
    """
    path = _lock_path()

    if path.exists():
        try:
            old_pid = int(path.read_text().strip())
        except (ValueError, OSError):
            old_pid = -1

        if _pid_alive(old_pid):
            return False

        # Процесс мёртв — лок устарел, удаляем
        try:
            path.unlink()
        except OSError:
            return False

    try:
        path.write_text(str(os.getpid()))
    except OSError:
        return False

    return True


def release():
    """Освобождает лок. Безопасно вызывать несколько раз."""
    path = _lock_path()
    try:
        if path.exists():
            # Удаляем только если PID совпадает с нашим
            try:
                if int(path.read_text().strip()) == os.getpid():
                    path.unlink()
            except (ValueError, OSError):
                path.unlink(missing_ok=True)
    except OSError:
        pass