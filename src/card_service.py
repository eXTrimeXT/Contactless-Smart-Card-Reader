# card_service.py — логика чтения карт и мониторинга ридера.

import time
from dataclasses import dataclass
from typing import Optional

import requests
from smartcard.System import readers
from smartcard.Exceptions import NoCardException

from src.sound import play_card_sound

API_URL = "http://gps-test.hmmr.ru/api/get_info_card_user"

POLL_CARD_MS        = 0.3
AFTER_READ_DELAY    = 2.5
AFTER_NO_CARD_DELAY = 0.2
AFTER_ERROR_DELAY   = 1.0

READER_CHECK_INTERVAL = 5.0   # как часто проверять наличие ридера


@dataclass
class ReadResult:
    uid: str
    status: str
    name: str
    ok: bool


def format_uid(uid_bytes: bytes) -> Optional[str]:
    if len(uid_bytes) >= 4:
        return "".join(f"{b:02X}" for b in uid_bytes[:4][::-1])
    return None


def send_to_server(card_id: str, timeout: int = 60) -> ReadResult:
    try:
        resp = requests.post(API_URL, json={"card": card_id}, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            return ReadResult(card_id, "OK", data.get("name", "N/A"), True)
        try:
            detail = resp.json()
        except Exception:
            detail = resp.text[:200]
        return ReadResult(card_id, f"HTTP {resp.status_code}", str(detail), False)
    except Exception as e:
        return ReadResult(card_id, "NET", str(e), False)


def reader_available() -> bool:
    """Проверяет, есть ли хоть один PC/SC-ридер."""
    try:
        return len(readers()) > 0
    except Exception:
        return False


class CardReader:
    """
    Фоновый читатель.
    on_card(result: ReadResult) — вызывается при чтении карты.
    on_status(text: str, kind: str) — состояние устройства:
        kind = "ok"    — ридер подключён, ждём карту
        kind = "error" — ридер не найден / ошибка
    """

    def __init__(self, on_card, on_status):
        self._on_card = on_card
        self._on_status = on_status
        self._stop = False
        self._reader = None
        self._last_reader_state = None

    def stop(self):
        self._stop = True

    def _emit_reader_state(self, connected: bool):
        """Шлёт статус только при изменении состояния ридера."""
        if connected == self._last_reader_state:
            return
        self._last_reader_state = connected
        if connected:
            self._on_status(f"Подключён: '{self._reader}'", "ok")
        else:
            self._on_status("Нет доступных сканеров!", "error")

    def _refresh_reader(self):
        """Перечитывает список ридеров. Возвращает True, если ридер есть."""
        try:
            rs = readers()
        except Exception as e:
            self._emit_reader_state(False)
            return False
        if not rs:
            self._reader = None
            self._emit_reader_state(False)
            return False
        self._reader = rs[0]
        self._emit_reader_state(True)
        return True

    def run(self):
        last_check = 0.0

        while not self._stop:
            now = time.time()

            # Периодическая перепроверка наличия ридера
            if now - last_check >= READER_CHECK_INTERVAL:
                last_check = now
                if not self._refresh_reader():
                    time.sleep(0.5)
                    continue

            if self._reader is None:
                if not self._refresh_reader():
                    time.sleep(0.5)
                    continue

            try:
                conn = self._reader.createConnection()
                conn.connect()
                data, sw1, sw2 = conn.transmit([0xFF, 0xCA, 0x00, 0x00, 0x00])
                conn.disconnect()

                if sw1 == 0x90 and sw2 == 0x00:
                    uid = format_uid(data)
                    if uid:
                        result = send_to_server(uid)
                        self._on_card(result)
                        play_card_sound("./gus.mp3")
                        time.sleep(AFTER_READ_DELAY)
                        continue

                time.sleep(AFTER_NO_CARD_DELAY)

            except NoCardException:
                time.sleep(AFTER_NO_CARD_DELAY)
            except Exception:
                # Ошибка связи с ридером — перепроверим на следующем круге
                self._reader = None
                time.sleep(AFTER_ERROR_DELAY)