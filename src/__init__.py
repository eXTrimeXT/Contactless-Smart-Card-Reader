# import os, sys
# LOCK = os.path.join(os.path.expanduser("~"), ".card_reader.lock")
# try:
#     fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_RDWR)
#     os.write(fd, str(os.getpid()).encode())
# except FileExistsError:
#     sys.exit("Уже запущено")