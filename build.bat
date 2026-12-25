@echo off
REM Сборка exe. Запускать из корня проекта.
pyinstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "CardReader" ^
  --icon=C:\Users\gw07015370\projects\contactless_smart_card_reader\logo\logo_3.ico ^
  --add-data "logo;logo" ^
  --add-data "assets;assets" ^
  --add-data "src;src" ^
  --hidden-import pystray._win32 ^
  --hidden-import PIL._tkinter_finder ^
  --hidden-import smartcard.scard ^
  --collect-all customtkinter ^
  --collect-all pyscard ^
  src\gui.py