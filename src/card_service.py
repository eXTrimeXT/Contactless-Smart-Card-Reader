"""
Основной модуль для чтения карт и отправки данных на сервер
"""

import requests
from smartcard.System import readers
from smartcard.Exceptions import NoCardException
import time


class CardReaderService:
    """Сервис для чтения карт и отправки данных"""

    def __init__(self, api_url="https://gps-test.hmmr.ru/api/get_info_card_user"):
        self.api_url = api_url
        self.running = False

    @staticmethod
    def format_uid(uid_bytes):
        """Форматируем UID: берем первые 4 байта и переворачиваем порядок"""
        if len(uid_bytes) >= 4:
            reversed_bytes = uid_bytes[:4][::-1]
            return ' '.join([f'{b:02X}' for b in reversed_bytes])
        return None

    def send_card_data(self, card_id):
        """Отправляем данные карты на сервер"""
        try:
            payload = {"card": card_id}
            response = requests.post(self.api_url, json=payload, timeout=10)

            if response.status_code == 200:
                print(f"Успешно отправлено: {card_id}")
                print(f"Ответ сервера: {response.json()}")
                return True
            else:
                print(f"Ошибка сервера: {response.status_code}")
                print(f"Ответ: {response.text}")
                return False

        except requests.exceptions.RequestException as e:
            print(f"Ошибка сети: {e}")
            return False
        except Exception as e:
            print(f"Ошибка отправки: {e}")
            return False

    def wait_for_card(self, reader, callback=None):
        """Ждем появления карты (блокирующая операция)"""
        while self.running:
            try:
                connection = reader.createConnection()
                connection.connect()

                # Карта обнаружена
                atr = connection.getATR()

                # Получаем UID
                apdu_get_uid = [0xFF, 0xCA, 0x00, 0x00, 0x00]
                data, sw1, sw2 = connection.transmit(apdu_get_uid)

                if sw1 == 0x90 and sw2 == 0x00:
                    formatted_uid = self.format_uid(data)

                    if formatted_uid:
                        print(f"Считана карта: {formatted_uid}")

                        # Отправляем на сервер
                        success = self.send_card_data(formatted_uid)

                        if callback:
                            callback(formatted_uid, success)

                connection.disconnect()

                # Ждем пока карту уберут (debounce)
                time.sleep(2)

            except NoCardException:
                # Карты нет, ждем
                time.sleep(0.5)
            except Exception as e:
                print(f"Ошибка при чтении: {e}")
                time.sleep(1)

    def start(self, callback=None):
        """Запускаем бесконечный цикл чтения"""
        self.running = True

        r = readers()

        if not r:
            print("Нет доступных ридеров")
            return

        reader = r[0]
        print(f"Используем ридер: {reader}")
        print("Ожидание карт... (нажмите Ctrl+C для остановки)")

        try:
            self.wait_for_card(reader, callback)
        except KeyboardInterrupt:
            print("\nОстановлено пользователем")
        finally:
            self.running = False

    def stop(self):
        """Останавливаем чтение"""
        self.running = False