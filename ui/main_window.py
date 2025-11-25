import os
# import logging
from datetime import datetime
from .comms_setup import CommsSetupDialog
from .comms_test import CommsTestDialog

from PyQt5.QtWidgets import (QMainWindow, QTabWidget, QWidget, QVBoxLayout, QGridLayout,
                             QHBoxLayout, QStatusBar, QGroupBox, QComboBox,
                             QAction, QMessageBox, QLabel, QPushButton, QSpinBox, QLineEdit,
                             QTextEdit, QTreeWidget, QProgressBar, QToolBar)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QIcon, QFont
# from communication.j1939_protocol import J1939Protocol
from communication.serial_comms import SerialCommunication

from communication.serial_manager import SerialManager
from communication.j1939_protocol import J1939Manager, J1939PGN, J1939Priority
from utils import debug_print, level_debug, level_info, level_error, level_warn

# Настройка логирования
# logging.basicConfig(level=logging.INFO)
# logger = logging.getLogger('DiagECAS')

class MainWindow(QMainWindow):
    """Главное окно DiagECAS - аналог frmMain из Delphi"""
    
    # Сигналы
    connection_changed = pyqtSignal(bool)
    data_received = pyqtSignal(bytes)
    
    def __init__(self):
        super().__init__()
        self.comms = SerialCommunication()
        self.serial_manager = SerialManager()
        self.serial_manager.set_callbacks(
            data_received=self.on_serial_data_received,
            connection_changed=self.on_serial_connection_changed,
            error=self.on_serial_error
        )

        # Инициализация J1939 менеджера
        self.j1939_manager = J1939Manager(self.serial_manager)
        self.j1939_manager.set_callbacks(
            message_received=self.on_j1939_message_received,
            error=self.on_j1939_error
        )
        # self.j1939 = J1939Protocol()
        self.is_connected = False
        self.setup_ui()
        self.setup_connections()

    def setup_j1939_tab(self):
        """Вкладка J1939 протокола"""
        layout = QVBoxLayout(self.tab_j1939)

        # Верхняя панель управления
        control_frame = QGroupBox("J1939 Control")
        control_layout = QGridLayout(control_frame)

        # Адресация
        control_layout.addWidget(QLabel("Source Address:"), 0, 0)
        self.spin_source_addr = QSpinBox()
        self.spin_source_addr.setRange(0, 255)
        self.spin_source_addr.setValue(0x80)
        self.spin_source_addr.valueChanged.connect(self.on_address_changed)
        control_layout.addWidget(self.spin_source_addr, 0, 1)

        control_layout.addWidget(QLabel("Destination:"), 0, 2)
        self.spin_dest_addr = QSpinBox()
        self.spin_dest_addr.setRange(0, 255)
        self.spin_dest_addr.setValue(0x00)
        self.spin_dest_addr.valueChanged.connect(self.on_address_changed)
        control_layout.addWidget(self.spin_dest_addr, 0, 3)

        # Кнопки запросов
        request_layout = QHBoxLayout()

        self.btn_request_dm1 = QPushButton("Request DM1")
        self.btn_request_dm2 = QPushButton("Request DM2")
        self.btn_request_height = QPushButton("Request Height")
        self.btn_request_pressure = QPushButton("Request Pressure")
        self.btn_clear_log = QPushButton("Clear Log")

        self.btn_request_dm1.clicked.connect(self.request_dm1)
        self.btn_request_dm2.clicked.connect(self.request_dm2)
        self.btn_request_height.clicked.connect(self.request_height)
        self.btn_request_pressure.clicked.connect(self.request_pressure)
        self.btn_clear_log.clicked.connect(self.clear_j1939_log)

        request_layout.addWidget(self.btn_request_dm1)
        request_layout.addWidget(self.btn_request_dm2)
        request_layout.addWidget(self.btn_request_height)
        request_layout.addWidget(self.btn_request_pressure)
        request_layout.addWidget(self.btn_clear_log)
        request_layout.addStretch()

        control_layout.addLayout(request_layout, 1, 0, 1, 4)

        # Панель отправки сообщений
        send_frame = QGroupBox("Send J1939 Message")
        send_layout = QGridLayout(send_frame)

        send_layout.addWidget(QLabel("PGN:"), 0, 0)
        self.edit_pgn = QLineEdit()
        self.edit_pgn.setText("00FECA")
        self.edit_pgn.setPlaceholderText("Hex PGN (e.g., 00FECA)")
        send_layout.addWidget(self.edit_pgn, 0, 1)

        send_layout.addWidget(QLabel("Priority:"), 0, 2)
        self.combo_priority = QComboBox()
        self.combo_priority.addItems(["Highest (0)", "High (1)", "Medium (2)", "Low (3)", "Lowest (4)"])
        self.combo_priority.setCurrentIndex(2)  # Medium
        send_layout.addWidget(self.combo_priority, 0, 3)

        send_layout.addWidget(QLabel("Data (Hex):"), 1, 0)
        self.edit_j1939_data = QLineEdit()
        self.edit_j1939_data.setPlaceholderText("Hex data (e.g., 01 02 03 FF)")
        send_layout.addWidget(self.edit_j1939_data, 1, 1, 1, 3)

        self.btn_send_j1939 = QPushButton("Send J1939 Message")
        self.btn_send_j1939.clicked.connect(self.send_j1939_message)
        send_layout.addWidget(self.btn_send_j1939, 2, 0, 1, 4)

        # Лог сообщений
        log_frame = QGroupBox("J1939 Message Log")
        log_layout = QVBoxLayout(log_frame)

        self.text_j1939_log = QTextEdit()
        self.text_j1939_log.setFont(QFont("Courier", 9))

        log_layout.addWidget(self.text_j1939_log)

        layout.addWidget(control_frame)
        layout.addWidget(send_frame)
        layout.addWidget(log_frame)

        # Применяем адреса
        self.on_address_changed()

    def on_address_changed(self):
        """Обработка изменения адресов"""
        source = self.spin_source_addr.value()
        destination = self.spin_dest_addr.value()
        self.j1939_manager.set_addresses(source, destination)

    def on_j1939_message_received(self, message, decoded_info):
        """Обработка полученного J1939 сообщения"""
        try:
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]

            log_entry = f"[{timestamp}] RX J1939\n"
            log_entry += f"  PGN: {message.pgn:06X}, Priority: {message.priority.value}\n"
            log_entry += f"  Source: {message.source_address:02X}, Dest: {message.destination_address:02X}\n"
            log_entry += f"  Data: {message.data.hex().upper()}\n"

            if decoded_info:
                log_entry += f"  Decoded: {decoded_info}\n"

            log_entry += "-" * 50 + "\n"

            # Добавляем в лог
            self.text_j1939_log.append(log_entry)

            # Прокручиваем к низу
            cursor = self.text_j1939_log.textCursor()
            cursor.movePosition(cursor.End)
            self.text_j1939_log.setTextCursor(cursor)

        except Exception as e:
            debug_print(level=level_error, message=f"Error processing J1939 message: {e}")

    def on_j1939_error(self, error_message):
        """Обработка ошибок J1939"""
        QMessageBox.critical(self, "J1939 Error", error_message)

    def request_dm1(self):
        """Запрос DM1 (Active DTCs)"""
        if self.j1939_manager.request_dm1():
            self.log_j1939_message("Sent DM1 request")
        else:
            QMessageBox.warning(self, "J1939", "Failed to send DM1 request")

    def request_dm2(self):
        """Запрос DM2 (Previous DTCs)"""
        if self.j1939_manager.request_dm2():
            self.log_j1939_message("Sent DM2 request")
        else:
            QMessageBox.warning(self, "J1939", "Failed to send DM2 request")

    def request_height(self):
        """Запрос данных высоты"""
        if self.j1939_manager.request_vehicle_height():
            self.log_j1939_message("Sent height request")
        else:
            QMessageBox.warning(self, "J1939", "Failed to send height request")

    def request_pressure(self):
        """Запрос данных давления"""
        if self.j1939_manager.request_air_pressure():
            self.log_j1939_message("Sent pressure request")
        else:
            QMessageBox.warning(self, "J1939", "Failed to send pressure request")

    def send_j1939_message(self):
        """Отправка пользовательского J1939 сообщения"""
        try:
            # Парсим PGN
            pgn_text = self.edit_pgn.text().strip()
            if not pgn_text:
                QMessageBox.warning(self, "J1939", "Please enter PGN")
                return

            pgn = int(pgn_text, 16)

            # Парсим данные
            data_text = self.edit_j1939_data.text().strip()
            if data_text:
                # Удаляем пробелы и преобразуем в байты
                data_text = data_text.replace(' ', '')
                data = bytes.fromhex(data_text)
            else:
                data = b''

            # Получаем приоритет
            priority = J1939Priority(self.combo_priority.currentIndex())

            # Отправляем сообщение
            if self.j1939_manager.send_message(pgn, data, priority):
                self.log_j1939_message(f"Sent custom message - PGN: {pgn:06X}")
            else:
                QMessageBox.warning(self, "J1939", "Failed to send message")

        except ValueError as e:
            QMessageBox.critical(self, "J1939 Error", f"Invalid HEX format: {e}")
        except Exception as e:
            QMessageBox.critical(self, "J1939 Error", f"Failed to send message: {e}")

    def log_j1939_message(self, message):
        """Добавление сообщения в J1939 лог"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.text_j1939_log.append(f"[{timestamp}] {message}\n")

    def clear_j1939_log(self):
        """Очистка J1939 лога"""
        self.text_j1939_log.clear()

    # Обновляем обработчик serial данных для J1939
    def on_serial_data_received(self, data):
        """Обработка полученных данных"""
        try:
            # Пытаемся обработать как J1939 сообщение
            self.j1939_manager.process_received_data(data)

            # Также показываем raw данные
            hex_data = ' '.join(f'{b:02X}' for b in data)
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]

            raw_message = f"[{timestamp}] RAW: {hex_data}\n"

            # Добавляем в соответствующие вкладки
            if self.tab_widget.currentWidget() == self.tab_j1939:
                # Для J1939 вкладки показываем только J1939 сообщения (обрабатываются выше)
                pass
            else:
                self.text_output.append(raw_message)

        except Exception as e:
            debug_print(level=level_error, message=f"Error processing received data: {e}")

    def setup_ui(self):
        """Настройка пользовательского интерфейса"""
        self.setWindowTitle("DiagECAS - Electronically Controlled Air Suspension Diagnostic System")
        self.setGeometry(100, 50, 1200, 800)  # x, y, width, height
        
        # Центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Основной layout
        main_layout = QVBoxLayout(central_widget)
        
        # Создаем вкладки как в оригинальном проекте
        self.setup_tabs(main_layout)
        
        # Статусная строка
        self.setup_statusbar()
        
        # Меню
        self.setup_menubar()
        
        # Панель инструментов
        self.setup_toolbar()

        # Добавляем панель управления связью в статусную строку
        self.setup_serial_controls()
        
    def setup_tabs(self, main_layout):
        """Настройка вкладок - аналог PageControl в Delphi"""
        self.tab_widget = QTabWidget()
        
        # Вкладка "Active Diagnostics" - аналог tabActiveDiags
        self.tab_active_diags = QWidget()
        self.setup_active_diags_tab()
        self.tab_widget.addTab(self.tab_active_diags, "Active Diagnostics")
        
        # Вкладка "DTC" - аналог tabDTC
        self.tab_dtc = QWidget()
        self.setup_dtc_tab()
        self.tab_widget.addTab(self.tab_dtc, "DTC")
        
        # Вкладка "J1939" - аналог tabJ1939
        self.tab_j1939 = QWidget()
        self.setup_j1939_tab()
        self.tab_widget.addTab(self.tab_j1939, "J1939")
        
        # Вкладка "Utilities" - аналог tabUtils
        self.tab_utils = QWidget()
        self.setup_utils_tab()
        self.tab_widget.addTab(self.tab_utils, "Utilities")
        
        main_layout.addWidget(self.tab_widget)
    
    def setup_active_diags_tab(self):
        """Вкладка активной диагностики"""
        layout = QVBoxLayout(self.tab_active_diags)
        
        # Верхняя панель с кнопками
        top_layout = QHBoxLayout()
        
        self.btn_read_params = QPushButton("Read Parameters")
        self.btn_clear = QPushButton("Clear")
        self.btn_snapshot = QPushButton("Snapshot")
        
        top_layout.addWidget(self.btn_read_params)
        top_layout.addWidget(self.btn_clear)
        top_layout.addWidget(self.btn_snapshot)
        top_layout.addStretch()
        
        # Область вывода данных
        self.text_output = QTextEdit()
        self.text_output.setFont(QFont("Courier", 9))
        
        layout.addLayout(top_layout)
        layout.addWidget(self.text_output)
    
    def setup_dtc_tab(self):
        """Вкладка диагностических кодов неисправностей"""
        layout = QVBoxLayout(self.tab_dtc)
        
        # Кнопки управления DTC
        dtc_buttons_layout = QHBoxLayout()
        
        self.btn_read_dtc = QPushButton("Read DTCs")
        self.btn_clear_dtc = QPushButton("Clear DTCs")
        self.btn_dtc_info = QPushButton("DTC Info")
        
        dtc_buttons_layout.addWidget(self.btn_read_dtc)
        dtc_buttons_layout.addWidget(self.btn_clear_dtc)
        dtc_buttons_layout.addWidget(self.btn_dtc_info)
        dtc_buttons_layout.addStretch()
        
        # Дерево для отображения DTC
        self.tree_dtc = QTreeWidget()
        self.tree_dtc.setHeaderLabels(["DTC Code", "Description", "Status", "Count"])
        
        layout.addLayout(dtc_buttons_layout)
        layout.addWidget(self.tree_dtc)
    
    # def setup_j1939_tab(self):
    #     """Вкладка J1939 протокола"""
    #     layout = QVBoxLayout(self.tab_j1939)
    #
    #     splitter = QSplitter(Qt.Horizontal)
    #
    #     # Левая панель - отправка сообщений
    #     left_widget = QWidget()
    #     left_layout = QVBoxLayout(left_widget)
    #
    #     # Настройки сообщения
    #     msg_layout = QHBoxLayout()
    #     msg_layout.addWidget(QLabel("PGN:"))
    #     self.edit_pgn = QTextEdit()
    #     self.edit_pgn.setMaximumHeight(30)
    #     msg_layout.addWidget(self.edit_pgn)
    #
    #     msg_layout.addWidget(QLabel("Data:"))
    #     self.edit_data = QTextEdit()
    #     self.edit_data.setMaximumHeight(30)
    #     msg_layout.addWidget(self.edit_data)
    #
    #     self.btn_send_j1939 = QPushButton("Send J1939 Message")
    #
    #     left_layout.addLayout(msg_layout)
    #     left_layout.addWidget(self.btn_send_j1939)
    #     left_layout.addStretch()
    #
    #     # Правая панель - лог сообщений
    #     self.text_j1939_log = QTextEdit()
    #     self.text_j1939_log.setFont(QFont("Courier", 8))
    #
    #     splitter.addWidget(left_widget)
    #     splitter.addWidget(self.text_j1939_log)
    #     splitter.setSizes([300, 500])
    #
    #     layout.addWidget(splitter)
    
    def setup_utils_tab(self):
        """Вкладка утилит"""
        layout = QVBoxLayout(self.tab_utils)
        
        utils_layout = QHBoxLayout()
        
        # Левая колонка - основные утилиты
        left_layout = QVBoxLayout()
        self.btn_firmware_update = QPushButton("Firmware Update")
        self.btn_comms_test = QPushButton("Communications Test")
        self.btn_system_info = QPushButton("System Information")
        
        left_layout.addWidget(self.btn_firmware_update)
        left_layout.addWidget(self.btn_comms_test)
        left_layout.addWidget(self.btn_system_info)
        left_layout.addStretch()
        
        # Правая колонка - дополнительные функции
        right_layout = QVBoxLayout()
        self.btn_calibration = QPushButton("Calibration")
        self.btn_settings = QPushButton("Settings")
        self.btn_about = QPushButton("About")
        
        right_layout.addWidget(self.btn_calibration)
        right_layout.addWidget(self.btn_settings)
        right_layout.addWidget(self.btn_about)
        right_layout.addStretch()
        
        utils_layout.addLayout(left_layout)
        utils_layout.addLayout(right_layout)
        
        layout.addLayout(utils_layout)
        layout.addStretch()
    
    def setup_statusbar(self):
        """Настройка статусной строки"""
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        
        # Элементы статусной строки
        self.lbl_connection = QLabel("Disconnected")
        self.lbl_connection.setStyleSheet("color: red; font-weight: bold;")
        
        self.lbl_device = QLabel("Device: Not Detected")
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(200)
        self.progress_bar.setVisible(False)
        
        self.status_bar.addPermanentWidget(self.lbl_connection)
        self.status_bar.addPermanentWidget(self.lbl_device)
        self.status_bar.addPermanentWidget(self.progress_bar)
        
        self.status_bar.showMessage("Ready")
    
    def setup_menubar(self):
        """Настройка меню"""
        menubar = self.menuBar()
        
        # Меню File
        file_menu = menubar.addMenu("File")
        
        exit_action = QAction("Exit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # Меню Communication
        comms_menu = menubar.addMenu("Communication")
        
        setup_action = QAction("Setup", self)
        setup_action.triggered.connect(self.show_comms_setup)
        comms_menu.addAction(setup_action)
        
        connect_action = QAction("Connect", self)
        connect_action.triggered.connect(self.connect_device)
        comms_menu.addAction(connect_action)
        
        disconnect_action = QAction("Disconnect", self)
        disconnect_action.triggered.connect(self.disconnect_device)
        comms_menu.addAction(disconnect_action)
        
        # Меню Help
        help_menu = menubar.addMenu("Help")
        
        about_action = QAction("About", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)
    
    def setup_toolbar(self):
        """Настройка панели инструментов"""
        toolbar = QToolBar("Main Toolbar")
        self.addToolBar(toolbar)
        
        self.btn_tool_connect = QPushButton("Connect")
        self.btn_tool_disconnect = QPushButton("Disconnect")
        self.btn_tool_refresh = QPushButton("Refresh")
        
        toolbar.addWidget(self.btn_tool_connect)
        toolbar.addWidget(self.btn_tool_disconnect)
        toolbar.addWidget(self.btn_tool_refresh)
    
    def setup_connections(self):
        """Настройка сигналов и слотов"""
        # Кнопки подключения
        self.btn_tool_connect.clicked.connect(self.connect_device)
        self.btn_tool_disconnect.clicked.connect(self.disconnect_device)
        
        # DTC кнопки
        self.btn_read_dtc.clicked.connect(self.read_dtc)
        self.btn_clear_dtc.clicked.connect(self.clear_dtc)
        
        # J1939 кнопки
        self.btn_send_j1939.clicked.connect(self.send_j1939_message)
        
        # Утилиты
        self.btn_about.clicked.connect(self.show_about)
        self.btn_comms_test.clicked.connect(self.show_comms_test)
    
    def connect_device(self):
        """Подключение к устройству"""
        try:
            # Здесь будет логика подключения
            self.is_connected = True
            self.lbl_connection.setText("Connected")
            self.lbl_connection.setStyleSheet("color: green; font-weight: bold;")
            self.status_bar.showMessage("Device connected successfully")
            
        except Exception as e:
            QMessageBox.critical(self, "Connection Error", f"Failed to connect: {str(e)}")
    
    def disconnect_device(self):
        """Отключение от устройства"""
        self.is_connected = False
        self.lbl_connection.setText("Disconnected")
        self.lbl_connection.setStyleSheet("color: red; font-weight: bold;")
        self.status_bar.showMessage("Device disconnected")
    
    def read_dtc(self):
        """Чтение диагностических кодов"""
        if not self.is_connected:
            QMessageBox.warning(self, "Warning", "Please connect to device first")
            return
        
        self.status_bar.showMessage("Reading DTCs...")
        # Здесь будет логика чтения DTC
    
    def clear_dtc(self):
        """Очистка диагностических кодов"""
        if not self.is_connected:
            QMessageBox.warning(self, "Warning", "Please connect to device first")
            return
        
        reply = QMessageBox.question(self, "Clear DTCs", 
                                   "Are you sure you want to clear all DTCs?",
                                   QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            self.status_bar.showMessage("Clearing DTCs...")
            # Здесь будет логика очистки DTC
    
    def send_j1939_message(self):
        """Отправка J1939 сообщения"""
        pgn = self.edit_pgn.toPlainText().strip()
        data = self.edit_data.toPlainText().strip()
        
        if not pgn or not data:
            QMessageBox.warning(self, "Warning", "Please enter PGN and data")
            return
        
        try:
            # Здесь будет логика отправки J1939
            message = f"Sent J1939 - PGN: {pgn}, Data: {data}"
            self.text_j1939_log.append(message)
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to send J1939 message: {str(e)}")
    
    def show_comms_setup(self):
        """Показать настройки связи"""
        dialog = CommsSetupDialog(self)
        dialog.exec_()
    
    def show_comms_test(self):
        """Показать тест связи"""
        try:
            dialog = CommsTestDialog(self)
            dialog.test_completed.connect(self.on_comms_test_completed)
            dialog.exec_()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to open communication test: {str(e)}")

    def on_comms_test_completed(self, success, message):
        """Обработка завершения тестирования связи"""
        if success:
            self.status_bar.showMessage(f"Communication test passed: {message}")
            debug_print(level=level_info, message=f"Communication test passed: {message}")
        else:
            self.status_bar.showMessage(f"Communication test failed: {message}")
            debug_print(level=level_warn, message=f"Communication test failed: {message}")

    def show_about(self):
        """Показать информацию о программе"""
        QMessageBox.about(self, "About DiagECAS",
                         "DiagECAS - Electronically Controlled Air Suspension Diagnostic System\n\n"
                         "Python Version 1.0\n"
                         "Converted from Delphi 7 project\n"
                         "© 2024")
    
    def closeEvent(self, event):
        """Обработка закрытия окна"""
        reply = QMessageBox.question(self, "Exit", 
                                   "Are you sure you want to exit?",
                                   QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            if self.is_connected:
                self.disconnect_device()
            event.accept()
        else:
            event.ignore()
            
    def show_comms_setup(self):
        """Показать настройки связи"""
        try:
            dialog = CommsSetupDialog(self)
            dialog.settings_saved.connect(self.on_comms_settings_saved)
            dialog.exec_()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to open communication setup: {str(e)}")

    def on_comms_settings_saved(self, settings):
        """Обработка сохранения настроек связи"""
        try:
            # Сохраняем настройки
            self.comms_settings = settings
            
            # Применяем настройки к подключению
            if hasattr(self, 'comms'):
                self.comms.apply_settings(self.comms_settings['serial'])
                
            self.status_bar.showMessage("Communication settings applied")
            debug_print(level=level_info, message="Communication settings saved and applied")
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to apply settings: {str(e)}")


    def setup_serial_controls(self):
        """Добавление элементов управления связью в статусную строку"""
        self.btn_quick_connect = QPushButton("Quick Connect")
        self.btn_quick_disconnect = QPushButton("Disconnect")
        self.btn_quick_connect.clicked.connect(self.quick_connect)
        self.btn_quick_disconnect.clicked.connect(self.quick_disconnect)
        self.btn_quick_disconnect.setEnabled(False)

        self.status_bar.addPermanentWidget(self.btn_quick_connect)
        self.status_bar.addPermanentWidget(self.btn_quick_disconnect)


    def quick_connect(self):
        """Быстрое подключение с настройками по умолчанию"""
        # Используем настройки по умолчанию или последние сохраненные
        port_setting = self.comms_settings['serial']

        if self.serial_manager.connect(port_setting):
            self.status_bar.showMessage(f"Connected to {port_setting['port']}")
        else:
            self.status_bar.showMessage("Connection failed")


    def quick_disconnect(self):
        """Быстрое отключение"""
        self.serial_manager.disconnect()
        self.status_bar.showMessage("Disconnected")


    def on_serial_data_received(self, data):
        """Обработка полученных данных"""
        from datetime import datetime
        try:
            # Отображаем данные в hex формате
            hex_data = ' '.join(f'{b:02X}' for b in data)
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]

            message = f"[{timestamp}] RX: {hex_data}\n"

            # Добавляем в соответствующие вкладки
            if self.tab_widget.currentWidget() == self.tab_j1939:
                self.text_j1939_log.append(message)
            else:
                self.text_output.append(message)

        except Exception as e:
            debug_print(level=level_error, message=f"Error processing received data: {e}")


    def on_serial_connection_changed(self, connected, message):
        """Обработка изменения состояния подключения"""
        if connected:
            self.btn_quick_connect.setEnabled(False)
            self.btn_quick_disconnect.setEnabled(True)
            self.lbl_connection.setText("Connected")
            self.lbl_connection.setStyleSheet("color: green; font-weight: bold;")
        else:
            self.btn_quick_connect.setEnabled(True)
            self.btn_quick_disconnect.setEnabled(False)
            self.lbl_connection.setText("Disconnected")
            self.lbl_connection.setStyleSheet("color: red; font-weight: bold;")

        self.status_bar.showMessage(message)


    def on_serial_error(self, error_message):
        """Обработка ошибок связи"""
        QMessageBox.critical(self, "Communication Error", error_message)
        self.status_bar.showMessage(f"Error: {error_message}")


    # Добавляем метод для отправки тестовых данных
    def send_test_message(self):
        from datetime import datetime
        """Отправка тестового сообщения"""
        test_data = bytes([0x01, 0x02, 0x03, 0x04, 0x05])
        if self.serial_manager.send_data(test_data):
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            hex_data = ' '.join(f'{b:02X}' for b in test_data)
            message = f"[{timestamp}] TX: {hex_data}\n"
            self.text_output.append(message)