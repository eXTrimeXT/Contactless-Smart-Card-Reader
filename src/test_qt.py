import sys
from PyQt5.QtWidgets import QApplication, QLabel

app = QApplication(sys.argv)
label = QLabel("Qt работает!")
label.show()
print(f"Версия Qt: {app.qt_version()}")
sys.exit(app.exec_())