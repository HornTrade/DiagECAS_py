import sys
import os
import logging
import PyQt5
# from PyQt5.QtGui import QIcon
# from PyQt5.QtCore import QTimer
from ui.main_window import MainWindow
from utils import debug_print, level_debug, level_info, level_error, level_warn

def main():
    """Главная функция приложения"""
    try:
        app = PyQt5.QtWidgets.QApplication(sys.argv)
        app.setApplicationName("DiagECAS")
        app.setApplicationVersion("1.0")
        
        # Создаем главное окно
        main_window = MainWindow()
        main_window.show()
        
        debug_print(level=level_info, message="DiagECAS Python version started successfully")
        
        return app.exec_()
        
    except Exception as e:
        debug_print(level=level_error, message=f"Application error: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())