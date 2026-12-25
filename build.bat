@echo off
REM Сборка exe. Запускать из корня проекта.
pyinstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "CardReader" ^
  --add-data "assets;assets" ^
  --add-data "src;src" ^
  --hidden-import pystray._win32 ^
  --hidden-import PIL._tkinter_finder ^
  --hidden-import smartcard.scard ^
  --collect-all customtkinter ^
  --collect-all pyscard ^
  src\gui.py