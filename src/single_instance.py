# single_instance.py — атомарная защита от второго экземпляра + IPC.
#
# Ключевой момент: захват лока атомарный.
#   - Windows: CreateMutexW (ядерный объект, атомарен)
#   - Linux/macOS: fcntl.flock на лок-файле (атомарен)
#   - Дополнительно: лок-файл с PID для диагностики и fallback
#
# Второй экземпляр не просто выходит — он шлёт первому команду SHOW
# по локальному TCP-сокету, чтобы тот показал окно из трея.

import os
import socket
import sys
import threading
from pathlib import Path

LOCK_NAME = ".card_reader.lock"
IPC_HOST = "127.0.0.1"
IPC_PORT = 47653
IPC_CMD_SHOW = b"SHOW\n"


def _lock_path() -> Path:
    return Path.home() / LOCK_NAME


# ---------- Атомарный захват на уровне ОС ----------
_os_lock_handle = None          # Windows: HANDLE мьютекса
_os_lock_file = None            # Linux/macOS: файл с flock


def _os_acquire() -> bool:
    """
    Атомарно захватывает лок на уровне ОС.
    True  — лок получен (первый экземпляр).
    False — лок уже занят другим процессом.
    """
    global _os_lock_handle, _os_lock_file

    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            CreateMutexW = kernel32.CreateMutexW
            CreateMutexW.argtypes = [
                wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR,
            ]
            CreateMutexW.restype = wintypes.HANDLE

            handle = CreateMutexW(None, False, "Global\\CardReader_SingleInstance")
            if not handle:
                return True  # не смогли создать — не блокируем

            ERROR_ALREADY_EXISTS = 183
            if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
                kernel32.CloseHandle(handle)
                return False

            _os_lock_handle = handle
            return True
        except Exception:
            return True

    # Linux / macOS: flock на лок-файле
    try:
        import fcntl
        path = _lock_path()
        f = open(path, "a+")
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            f.close()
            return False
        _os_lock_file = f
        return True
    except Exception:
        return True


def _os_release():
    global _os_lock_handle, _os_lock_file

    if sys.platform == "win32" and _os_lock_handle:
        try:
            import ctypes
            ctypes.WinDLL("kernel32").CloseHandle(_os_lock_handle)
        except Exception:
            pass
        _os_lock_handle = None

    if _os_lock_file is not None:
        try:
            import fcntl
            fcntl.flock(_os_lock_file.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        try:
            _os_lock_file.close()
        except Exception:
            pass
        _os_lock_file = None


# ---------- IPC ----------
_ipc_socket = None
_ipc_thread = None
_ipc_stop = threading.Event()
_ipc_on_show = None


def _ipc_serve():
    global _ipc_socket
    try:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((IPC_HOST, IPC_PORT))
        srv.listen(1)
        srv.settimeout(0.5)
        _ipc_socket = srv
    except OSError:
        return

    while not _ipc_stop.is_set():
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break

        try:
            conn.settimeout(1.0)
            data = conn.recv(64)
            if data.strip() == IPC_CMD_SHOW.strip() and _ipc_on_show:
                try:
                    _ipc_on_show()
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    try:
        srv.close()
    except Exception:
        pass


def _start_ipc_server(on_show):
    global _ipc_on_show, _ipc_thread
    _ipc_on_show = on_show
    _ipc_stop.clear()
    _ipc_thread = threading.Thread(target=_ipc_serve, daemon=True)
    _ipc_thread.start()


def _stop_ipc_server():
    _ipc_stop.set()
    if _ipc_socket:
        try:
            _ipc_socket.close()
        except Exception:
            pass


def _send_show() -> bool:
    try:
        with socket.create_connection((IPC_HOST, IPC_PORT), timeout=1.0) as s:
            s.sendall(IPC_CMD_SHOW)
        return True
    except OSError:
        return False


# ---------- Публичный API ----------
def acquire(on_show=None) -> bool:
    """
    Атомарно захватывает лок.
    Возвращает True, если это первый экземпляр.
    False — если уже запущен другой; в этом случае второму экземпляру
    отправляется запрос SHOW, чтобы первый показал окно.
    """
    # 1. Атомарный захват на уровне ОС — главный барьер
    if not _os_acquire():
        _send_show()
        return False

    # 2. Лок-файл с PID — для диагностики и fallback
    path = _lock_path()
    try:
        path.write_text(str(os.getpid()))
    except OSError:
        pass

    # 3. Запускаем IPC-сервер, чтобы принимать SHOW от других экземпляров
    if on_show is not None:
        _start_ipc_server(on_show)

    return True


def release():
    """Освобождает лок и останавливает IPC-сервер."""
    _stop_ipc_server()
    _os_release()

    path = _lock_path()
    try:
        if path.exists():
            try:
                if int(path.read_text().strip()) == os.getpid():
                    path.unlink()
            except (ValueError, OSError):
                path.unlink(missing_ok=True)
    except OSError:
        pass