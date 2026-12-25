"""
Программа для чтения данных с табельной карты
Ждет появления карты в ридере
"""

from smartcard.System import readers
from smartcard.util import toHexString
from smartcard.Exceptions import NoCardException
import time


def wait_for_card(reader, timeout=60):
    """Ждем появления карты в ридере"""
    print("\nПриложите карту к ридеру...")
    start_time = time.time()

    while time.time() - start_time < timeout:
        try:
            connection = reader.createConnection()
            connection.connect()
            print("Карта обнаружена!")
            return connection
        except NoCardException:
            time.sleep(0.5)
            print(".", end="", flush=True)

    print("\nТаймаут ожидания карты")
    return None


def format_uid(uid_bytes):
    """Форматируем UID: берем первые 4 байта и переворачиваем порядок"""
    if len(uid_bytes) >= 4:
        reversed_bytes = uid_bytes[:4][::-1]
        return ' '.join([f'{b:02X}' for b in reversed_bytes]).replace(" ", "")
    return None


def read_card_data():
    """Чтение базовых данных с карты"""

    r = readers()

    if not r:
        print("Не найдено ни одного ридера смарт-карт")
        return None

    print(f"Найдено ридеров: {len(r)}")
    for i, reader in enumerate(r):
        print(f"[{i}] {reader}")

    reader = r[0]
    print(f"\nИспользуем ридер: {reader}")

    # Ждем карту
    connection = wait_for_card(reader, timeout=120)
    if not connection:
        return None

    try:
        atr = connection.getATR()
        print(f"\nATR карты: {toHexString(atr)}")

        print("\nПопытка получения UID...")

        apdu_get_uid = [0xFF, 0xCA, 0x00, 0x00, 0x00]

        data, sw1, sw2 = connection.transmit(apdu_get_uid)

        if sw1 == 0x90 and sw2 == 0x00:
            uid_full = toHexString(data).replace(' ', '')
            print(f"UID карты: {uid_full}")
            print(f"Длина UID: {len(data)} байт")

            formatted_uid = format_uid(data)
            if formatted_uid:
                print(f"\nСырые данные ({len(data)} байт):")
                print(f"HEX: {' '.join([f'{b:02X}' for b in data])}")

                print(f"\nID сотрудника: {formatted_uid}")

                connection.disconnect()
                return formatted_uid
            else:
                print("Не удалось форматировать UID")
        else:
            print(f"Команда не поддерживается или ошибка")
            print(f"Статус: SW1={hex(sw1)}, SW2={hex(sw2)}")

        connection.disconnect()
        return None

    except Exception as e:
        print(f"Ошибка: {e}")
        import traceback
        traceback.print_exc()
        return None


if __name__ == "__main__":
    print("=" * 60)
    print("Чтение данных табельной карты")
    print("=" * 60)
    user_hex = read_card_data()
