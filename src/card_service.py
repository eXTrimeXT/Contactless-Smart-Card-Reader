# reader.py — логика чтения карт и отправки на сервер.
# Никакого tkinter здесь нет: только smartcard и requests.

import time
from dataclasses import dataclass
from typing import Optional

import requests
from smartcard.System import readers
from smartcard.Exceptions import NoCardException

API_URL = "http://gps-test.hmmr.ru/api/get_info_card_user"

# Интервалы (сек)
POLL_CARD_MS        = 0.3     # как часто опрашивать ридер
AFTER_READ_DELAY    = 2.5     # пауза после успешного чтения (антидребезг)
AFTER_NO_CARD_DELAY = 0.2     # пауза, когда карты нет
AFTER_ERROR_DELAY   = 1.0     # пауза после ошибки


@dataclass
class ReadResult:
    uid: str
    status: str        # "✅ OK" | "❌ 500" | "❌ Net" ...
    name: str          # имя сотрудника или текст ошибки
    ok: bool


def format_uid(uid_bytes: bytes) -> Optional[str]:
    if len(uid_bytes) >= 4:
        return "".join(f"{b:02X}" for b in uid_bytes[:4][::-1])
    return None


def send_to_server(card_id: str, timeout: int = 60) -> ReadResult:
    """Отправляет UID на сервер и возвращает ReadResult."""
    try:
        resp = requests.post(API_URL, json={"card": card_id}, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            return ReadResult(card_id, "✅ OK", data.get("name", "N/A"), True)
        # ошибка HTTP
        try:
            detail = resp.json()
        except Exception:
            detail = resp.text[:200]
        return ReadResult(card_id, f"❌ {resp.status_code}", str(detail), False)
    except Exception as e:
        return ReadResult(card_id, "❌ Net", str(e), False)


class CardReader:
    """
    Фоновый читатель. Запускается один раз в daemon-потоке.
    on_card(result: ReadResult) вызывается из фонового потока —
    GUI обязан сам перекинуть вызов в главный поток (через .after).
    on_status(text: str, kind: str) — kind: "ok" | "wait" | "error"
    """

    def __init__(self, on_card, on_status):
        self._on_card = on_card
        self._on_status = on_status
        self._stop = False
        self._reader = None

    def stop(self):
        self._stop = True

    def _init_reader(self) -> bool:
        try:
            rs = readers()
        except Exception as e:
            self._on_status(f"Ошибка инициализации: {e}", "error")
            return False
        if not rs:
            self._on_status("❌ Нет ридера", "error")
            return False
        self._reader = rs[0]
        return True

    def run(self):
        if not self._init_reader():
            return

        self._on_status("🟢 Жду карту…", "ok")

        while not self._stop:
            try:
                conn = self._reader.createConnection()
                conn.connect()
                data, sw1, sw2 = conn.transmit([0xFF, 0xCA, 0x00, 0x00, 0x00])
                conn.disconnect()

                if sw1 == 0x90 and sw2 == 0x00:
                    uid = format_uid(data)
                    if uid:
                        self._on_status(f"📡 {uid}", "ok")
                        result = send_to_server(uid)
                        self._on_card(result)
                        time.sleep(AFTER_READ_DELAY)
                        continue

                time.sleep(AFTER_NO_CARD_DELAY)

            except NoCardException:
                time.sleep(AFTER_NO_CARD_DELAY)
            except Exception as e:
                self._on_status(f"⚠ {e}", "error")
                time.sleep(AFTER_ERROR_DELAY)