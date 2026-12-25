"""
GUI приложение для чтения смарт-карт
"""

import sys

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QLabel, QPushButton, QTextEdit,
                             QStatusBar, QGroupBox)
from PyQt5.QtCore import QThread, pyqtSignal, Qt
from PyQt5.QtGui import QFont

from card_service import CardReaderService


class CardReaderWorker(QThread):
    """Поток для работы с ридером"""

    card_scanned = pyqtSignal(str, bool)  # signal: card_id, success
    status_update = pyqtSignal(str)       # signal: message

    def __init__(self, api_url):
        super().__init__()
        self.service = CardReaderService(api_url)
        self.running = True

    def run(self):
        """Основной цикл в отдельном потоке"""
        def callback(card_id, success):
            self.card_scanned.emit(card_id, success)

        self.status_update.emit("Запуск сервиса...")
        self.service.start(callback)

    def stop(self):
        """Останавливаем поток"""
        self.running = False
        self.service.stop()
        self.wait()


class MainWindow(QMainWindow):
    """Главное окно приложения"""

    def __init__(self):
        super().__init__()
        self.worker = None
        self.init_ui()

    def init_ui(self):
        """Инициализация интерфейса"""
        self.setWindowTitle("Считыватель табельных карт")
        self.setMinimumSize(800, 600)

        # Центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # Заголовок
        title_label = QLabel("СИСТЕМА УЧЕТА РАБОЧЕГО ВРЕМЕНИ")
        title_label.setFont(QFont("Arial", 16, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(title_label)

        # Статус подключения
        status_group = QGroupBox("Статус системы")
        status_layout = QVBoxLayout()

        self.status_label = QLabel("Не подключено")
        self.status_label.setFont(QFont("Arial", 12))
        status_layout.addWidget(self.status_label)

        status_group.setLayout(status_layout)
        main_layout.addWidget(status_group)

        # Последняя карта
        card_group = QGroupBox("Последняя считанная карта")
        card_layout = QVBoxLayout()

        self.card_id_label = QLabel("Нет данных")
        self.card_id_label.setFont(QFont("Courier New", 14, QFont.Bold))
        self.card_id_label.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(self.card_id_label)

        self.result_label = QLabel("")
        self.result_label.setFont(QFont("Arial", 11))
        self.result_label.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(self.result_label)

        card_group.setLayout(card_layout)
        main_layout.addWidget(card_group)

        # Лог операций
        log_group = QGroupBox("Журнал операций")
        log_layout = QVBoxLayout()

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Courier New", 9))
        log_layout.addWidget(self.log_text)

        log_group.setLayout(log_layout)
        main_layout.addWidget(log_group)

        # Кнопки управления
        button_layout = QHBoxLayout()

        self.start_button = QPushButton("Запустить")
        self.start_button.setFont(QFont("Arial", 11))
        self.start_button.clicked.connect(self.start_reader)
        button_layout.addWidget(self.start_button)

        self.stop_button = QPushButton("Остановить")
        self.stop_button.setFont(QFont("Arial", 11))
        self.stop_button.clicked.connect(self.stop_reader)
        self.stop_button.setEnabled(False)
        button_layout.addWidget(self.stop_button)

        main_layout.addLayout(button_layout)

        # Статус бар
        self.statusBar().showMessage("Готов к работе")

    def log_message(self, message):
        """Добавляем сообщение в лог"""
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        self.log_text.verticalScrollBar().setValue(
            self.log_text.verticalScrollBar().maximum()
        )

    def start_reader(self):
        """Запускаем чтение карт"""
        api_url = "https://gps-test.hmmr.ru/api/get_info_card_user"

        self.worker = CardReaderWorker(api_url)
        self.worker.card_scanned.connect(self.on_card_scanned)
        self.worker.status_update.connect(self.on_status_update)
        self.worker.start()

        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.status_label.setText("Подключено и ожидает карты...")
        self.status_label.setStyleSheet("color: green; font-weight: bold;")
        self.log_message("Сервис запущен")

    def stop_reader(self):
        """Останавливаем чтение"""
        if self.worker:
            self.worker.stop()
            self.worker = None

        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.status_label.setText("Остановлено")
        self.status_label.setStyleSheet("color: red;")
        self.log_message("Сервис остановлен")

    def on_card_scanned(self, card_id, success):
        """Обработка события считывания карты"""
        self.card_id_label.setText(card_id)

        if success:
            self.result_label.setText("Успешно отправлено на сервер")
            self.result_label.setStyleSheet("color: green;")
            self.log_message(f"Карта {card_id} - УСПЕХ")
        else:
            self.result_label.setText("Ошибка отправки на сервер")
            self.result_label.setStyleSheet("color: red;")
            self.log_message(f"Карта {card_id} - ОШИБКА")

    def on_status_update(self, message):
        """Обновление статуса"""
        self.log_message(message)

    def closeEvent(self, event):
        """Обработка закрытия окна"""
        if self.worker:
            self.worker.stop()
        event.accept()


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()