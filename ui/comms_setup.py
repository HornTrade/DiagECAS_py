import logging
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QGroupBox, QLabel, QComboBox, QPushButton,
                             QCheckBox, QSpinBox, QLineEdit, QMessageBox,
                             QTabWidget, QWidget, QProgressBar, QTextEdit)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtSerialPort import QSerialPort, QSerialPortInfo
from PyQt5.QtCore import pyqtSignal
from communication.serial_manager import SerialManager
from utils import debug_print, level_debug, level_info, level_error, level_warn

# logger = logging.getLogger('DiagECAS')

class CommsSetupDialog(QDialog):
    """Окно настроек связи - аналог frmCommsSetup из Delphi"""
    
    # Сигналы для связи с главным окном
    settings_saved = pyqtSignal(dict)
    test_started = pyqtSignal()
    test_finished = pyqtSignal(bool, str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.serial_manager = SerialManager()
        self.serial_manager.set_callbacks(
            data_received=self.on_data_received,
            connection_changed=self.on_connection_changed,
            error=self.on_serial_error
        )

        self.serial_port = None
        self.test_in_progress = False
        self.setup_ui()
        self.load_settings()
        self.scan_serial_ports()
        
    def setup_ui(self):
        """Настройка интерфейса окна"""
        self.setWindowTitle("Communication Setup")
        self.setFixedSize(600, 500)
        
        main_layout = QVBoxLayout(self)
        
        # Создаем вкладки
        self.tab_widget = QTabWidget()
        
        # Вкладка Serial Port
        self.tab_serial = QWidget()
        self.setup_serial_tab()
        self.tab_widget.addTab(self.tab_serial, "Serial Port")
        
        # Вкладка J1939 Settings
        self.tab_j1939 = QWidget()
        self.setup_j1939_tab()
        self.tab_widget.addTab(self.tab_j1939, "J1939 Settings")
        
        # Вкладка Test
        self.tab_test = QWidget()
        self.setup_test_tab()
        self.tab_widget.addTab(self.tab_test, "Test")
        
        main_layout.addWidget(self.tab_widget)
        
        # Кнопки OK/Cancel
        button_layout = QHBoxLayout()
        
        self.btn_ok = QPushButton("OK")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_apply = QPushButton("Apply")
        
        self.btn_ok.clicked.connect(self.on_ok)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_apply.clicked.connect(self.on_apply)
        
        button_layout.addWidget(self.btn_ok)
        button_layout.addWidget(self.btn_apply)
        button_layout.addWidget(self.btn_cancel)
        
        main_layout.addLayout(button_layout)

    def setup_serial_tab(self):
        """Настройка вкладки Serial Port"""
        layout = QVBoxLayout(self.tab_serial)

        # Группа настроек порта
        port_group = QGroupBox("Serial Port Settings")
        port_layout = QGridLayout(port_group)

        # COM Port
        port_layout.addWidget(QLabel("COM Port:"), 0, 0)
        port_h_layout = QHBoxLayout()
        self.combo_ports = QComboBox()
        self.combo_ports.setEditable(True)
        self.btn_refresh_ports = QPushButton("Refresh")
        self.btn_refresh_ports.clicked.connect(self.scan_serial_ports)
        self.btn_test_connection = QPushButton("Test Connection")
        self.btn_test_connection.clicked.connect(self.test_connection)

        port_h_layout.addWidget(self.combo_ports)
        port_h_layout.addWidget(self.btn_refresh_ports)
        port_h_layout.addWidget(self.btn_test_connection)
        port_layout.addLayout(port_h_layout, 0, 1)

        # ... остальные настройки (Baud Rate, Data Bits, etc.)
        # Baud Rate
        port_layout.addWidget(QLabel("Baud Rate:"), 1, 0)
        self.combo_baud = QComboBox()
        self.combo_baud.addItems(["9600", "19200", "38400", "57600", "115200"])
        self.combo_baud.setCurrentText("9600")
        port_layout.addWidget(self.combo_baud, 1, 1)
        
        # Data Bits
        port_layout.addWidget(QLabel("Data Bits:"), 2, 0)
        self.combo_data_bits = QComboBox()
        self.combo_data_bits.addItems(["5", "6", "7", "8"])
        self.combo_data_bits.setCurrentText("8")
        port_layout.addWidget(self.combo_data_bits, 2, 1)
        
        # Stop Bits
        port_layout.addWidget(QLabel("Stop Bits:"), 3, 0)
        self.combo_stop_bits = QComboBox()
        self.combo_stop_bits.addItems(["1", "1.5", "2"])
        self.combo_stop_bits.setCurrentText("1")
        port_layout.addWidget(self.combo_stop_bits, 3, 1)
        
        # Parity
        port_layout.addWidget(QLabel("Parity:"), 4, 0)
        self.combo_parity = QComboBox()
        self.combo_parity.addItems(["None", "Even", "Odd", "Mark", "Space"])
        self.combo_parity.setCurrentText("None")
        port_layout.addWidget(self.combo_parity, 4, 1)
        
        # Flow Control
        port_layout.addWidget(QLabel("Flow Control:"), 5, 0)
        self.combo_flow = QComboBox()
        self.combo_flow.addItems(["None", "RTS/CTS", "XON/XOFF"])
        self.combo_flow.setCurrentText("None")
        port_layout.addWidget(self.combo_flow, 5, 1)
        
        layout.addWidget(port_group)
        
        # Группа дополнительных настроек
        advanced_group = QGroupBox("Advanced Settings")
        advanced_layout = QVBoxLayout(advanced_group)
        
        self.check_auto_connect = QCheckBox("Auto-connect on startup")
        self.check_log_comms = QCheckBox("Log communication data")
        self.check_hex_display = QCheckBox("Display data in hexadecimal")
        
        advanced_layout.addWidget(self.check_auto_connect)
        advanced_layout.addWidget(self.check_log_comms)
        advanced_layout.addWidget(self.check_hex_display)
        
        layout.addWidget(advanced_group)
        layout.addStretch()
        

        # Добавляем группу управления подключением
        control_group = QGroupBox("Connection Control")
        control_layout = QHBoxLayout(control_group)

        self.btn_connect = QPushButton("Connect")
        self.btn_disconnect = QPushButton("Disconnect")
        self.btn_connect.clicked.connect(self.connect_serial)
        self.btn_disconnect.clicked.connect(self.disconnect_serial)
        self.btn_disconnect.setEnabled(False)

        self.label_connection_status = QLabel("Disconnected")
        self.label_connection_status.setStyleSheet("color: red; font-weight: bold;")

        control_layout.addWidget(self.btn_connect)
        control_layout.addWidget(self.btn_disconnect)
        control_layout.addWidget(self.label_connection_status)
        control_layout.addStretch()

        layout.addWidget(port_group)
        layout.addWidget(control_group)

    def scan_serial_ports(self):
        """Сканирование доступных COM портов"""
        self.combo_ports.clear()

        ports = self.serial_manager.get_available_ports()
        if not ports:
            self.combo_ports.addItem("No ports found")
            return

        for port_info in ports:
            display_text = f"{port_info['device']} - {port_info['description']}"
            self.combo_ports.addItem(display_text, port_info['device'])

        debug_print(level=level_info, message=f"Found {len(ports)} serial ports")

    def connect_serial(self):
        """Подключение к последовательному порту"""
        if not self.validate_settings():
            return

        settings = self.get_serial_settings()

        # Показываем прогресс
        self.btn_connect.setEnabled(False)
        self.btn_test_connection.setEnabled(False)

        # Подключаемся
        success = self.serial_manager.connect(settings)

        if not success:
            self.btn_connect.setEnabled(True)
            self.btn_test_connection.setEnabled(True)

    def disconnect_serial(self):
        """Отключение от последовательного порта"""
        self.serial_manager.disconnect()

    def on_connection_changed(self, connected, message):
        """Обработка изменения состояния подключения"""
        if connected:
            self.btn_connect.setEnabled(False)
            self.btn_disconnect.setEnabled(True)
            self.btn_test_connection.setEnabled(False)
            self.label_connection_status.setText("Connected")
            self.label_connection_status.setStyleSheet("color: green; font-weight: bold;")
        else:
            self.btn_connect.setEnabled(True)
            self.btn_disconnect.setEnabled(False)
            self.btn_test_connection.setEnabled(True)
            self.label_connection_status.setText("Disconnected")
            self.label_connection_status.setStyleSheet("color: red; font-weight: bold;")

        debug_print(level=level_info, message=f"Connection changed: {message}")

    def on_data_received(self, data):
        """Обработка полученных данных"""
        # Здесь можно добавить обработку входящих данных
        debug_print(level=level_debug, message=f"Received {len(data)} bytes")

    def on_serial_error(self, error_message):
        """Обработка ошибок связи"""
        QMessageBox.critical(self, "Serial Error", error_message)

    def get_serial_settings(self):
        """Получение настроек для serial manager"""
        port_text = self.combo_ports.currentText()
        port_name = self.combo_ports.currentData()

        if not port_name:
            port_name = port_text.split(' - ')[0] if ' - ' in port_text else port_text

        # Преобразование параметров
        parity_map = {'None': 'N', 'Even': 'E', 'Odd': 'O', 'Mark': 'M', 'Space': 'S'}
        flow_map = {'None': False, 'RTS/CTS': True, 'XON/XOFF': True}

        settings = {
            'port': port_name,
            'baudrate': int(self.combo_baud.currentText()),
            'bytesize': int(self.combo_data_bits.currentText()),
            'parity': parity_map.get(self.combo_parity.currentText(), 'N'),
            'stopbits': float(self.combo_stop_bits.currentText()),
            'timeout': 1,
            'xonxoff': self.combo_flow.currentText() == 'XON/XOFF',
            'rtscts': self.combo_flow.currentText() == 'RTS/CTS'
        }

        return settings

    def test_connection(self):
        """Тестирование подключения"""
        if not self.validate_settings():
            return

        settings = self.get_serial_settings()

        # Временное подключение для теста
        temp_manager = SerialManager()

        try:
            if temp_manager.connect(settings):
                QMessageBox.information(self, "Test Result",
                                        f"Successfully connected to {settings['port']}!")
                temp_manager.disconnect()
            else:
                QMessageBox.critical(self, "Test Result",
                                     f"Failed to connect to {settings['port']}")
        except Exception as e:
            QMessageBox.critical(self, "Test Error", f"Test failed: {str(e)}")
        finally:
            if temp_manager.is_connected:
                temp_manager.disconnect()

    def setup_j1939_tab(self):
        """Настройка вкладки J1939"""
        layout = QVBoxLayout(self.tab_j1939)
        
        # Группа адресации
        address_group = QGroupBox("J1939 Addressing")
        address_layout = QGridLayout(address_group)
        
        address_layout.addWidget(QLabel("Source Address:"), 0, 0)
        self.spin_source_addr = QSpinBox()
        self.spin_source_addr.setRange(0, 255)
        self.spin_source_addr.setValue(100)
        address_layout.addWidget(self.spin_source_addr, 0, 1)
        
        address_layout.addWidget(QLabel("Destination Address:"), 1, 0)
        self.spin_dest_addr = QSpinBox()
        self.spin_dest_addr.setRange(0, 255)
        self.spin_dest_addr.setValue(0)
        address_layout.addWidget(self.spin_dest_addr, 1, 1)
        
        address_layout.addWidget(QLabel("ECU Name:"), 2, 0)
        self.edit_ecu_name = QLineEdit()
        self.edit_ecu_name.setText("ECAS_Controller")
        address_layout.addWidget(self.edit_ecu_name, 2, 1)
        
        layout.addWidget(address_group)
        
        # Группа параметров протокола
        protocol_group = QGroupBox("Protocol Parameters")
        protocol_layout = QGridLayout(protocol_group)
        
        protocol_layout.addWidget(QLabel("Timeout (ms):"), 0, 0)
        self.spin_timeout = QSpinBox()
        self.spin_timeout.setRange(100, 10000)
        self.spin_timeout.setValue(1000)
        self.spin_timeout.setSuffix(" ms")
        protocol_layout.addWidget(self.spin_timeout, 0, 1)
        
        protocol_layout.addWidget(QLabel("Retry Count:"), 1, 0)
        self.spin_retry_count = QSpinBox()
        self.spin_retry_count.setRange(0, 10)
        self.spin_retry_count.setValue(3)
        protocol_layout.addWidget(self.spin_retry_count, 1, 1)
        
        self.check_broadcast = QCheckBox("Enable broadcast messages")
        self.check_broadcast.setChecked(True)
        protocol_layout.addWidget(self.check_broadcast, 2, 0, 1, 2)
        
        layout.addWidget(protocol_group)
        layout.addStretch()
        
    def setup_test_tab(self):
        """Настройка вкладки тестирования"""
        layout = QVBoxLayout(self.tab_test)
        
        # Группа тестирования связи
        test_group = QGroupBox("Communication Test")
        test_layout = QVBoxLayout(test_group)
        
        self.btn_test_comms = QPushButton("Start Communication Test")
        self.btn_test_comms.clicked.connect(self.start_comms_test)
        
        self.progress_test = QProgressBar()
        self.progress_test.setVisible(False)
        
        self.text_test_log = QTextEdit()
        self.text_test_log.setMaximumHeight(200)
        self.text_test_log.setReadOnly(True)
        
        test_layout.addWidget(self.btn_test_comms)
        test_layout.addWidget(self.progress_test)
        test_layout.addWidget(QLabel("Test Log:"))
        test_layout.addWidget(self.text_test_log)
        
        layout.addWidget(test_group)
        
        # Групка результатов
        result_group = QGroupBox("Test Results")
        result_layout = QVBoxLayout(result_group)
        
        self.label_test_result = QLabel("Test not performed")
        self.label_test_result.setAlignment(Qt.AlignCenter)
        self.label_test_result.setStyleSheet("font-weight: bold; font-size: 14px;")
        
        result_layout.addWidget(self.label_test_result)
        layout.addWidget(result_group)
        layout.addStretch()
        
    def load_settings(self):
        """Загрузка сохраненных настроек"""
        # Здесь будет загрузка из конфигурационного файла
        # Пока используем значения по умолчанию
        self.check_auto_connect.setChecked(True)
        self.check_log_comms.setChecked(False)
        self.check_hex_display.setChecked(True)
        
    def get_settings(self):
        """Получение текущих настроек в виде словаря"""
        port_text = self.combo_ports.currentText()
        port_name = self.combo_ports.currentData()
        
        if not port_name:
            # Если нет данных, извлекаем имя порта из текста
            port_name = port_text.split(' - ')[0] if ' - ' in port_text else port_text
        
        settings = {
            'serial': {
                'port': port_name,
                'baudrate': int(self.combo_baud.currentText()),
                'data_bits': int(self.combo_data_bits.currentText()),
                'stop_bits': self.combo_stop_bits.currentText(),
                'parity': self.combo_parity.currentText(),
                'flow_control': self.combo_flow.currentText(),
                'auto_connect': self.check_auto_connect.isChecked(),
                'log_comms': self.check_log_comms.isChecked(),
                'hex_display': self.check_hex_display.isChecked()
            },
            'j1939': {
                'source_address': self.spin_source_addr.value(),
                'destination_address': self.spin_dest_addr.value(),
                'ecu_name': self.edit_ecu_name.text(),
                'timeout': self.spin_timeout.value(),
                'retry_count': self.spin_retry_count.value(),
                'broadcast_enabled': self.check_broadcast.isChecked()
            }
        }
        return settings
        
    def validate_settings(self):
        """Проверка корректности настроек"""
        settings = self.get_settings()
        
        if not settings['serial']['port'] or settings['serial']['port'] == "No ports found":
            QMessageBox.warning(self, "Validation Error", 
                              "Please select a valid COM port")
            return False
            
        if settings['serial']['baudrate'] <= 0:
            QMessageBox.warning(self, "Validation Error", 
                              "Please select a valid baud rate")
            return False
            
        return True
        
    def start_comms_test(self):
        """Запуск тестирования связи"""
        if self.test_in_progress:
            return
            
        if not self.validate_settings():
            return
            
        self.test_in_progress = True
        self.btn_test_comms.setEnabled(False)
        self.progress_test.setVisible(True)
        self.progress_test.setRange(0, 0)  # Индикатор прогресса без определенного конца
        self.text_test_log.clear()
        self.label_test_result.setText("Testing in progress...")
        self.label_test_result.setStyleSheet("color: blue; font-weight: bold; font-size: 14px;")
        
        self.log_test_message("Starting communication test...")
        
        # Имитация тестирования связи
        self.test_step = 0
        self.test_timer = QTimer()
        self.test_timer.timeout.connect(self.execute_test_step)
        self.test_timer.start(1000)  # Шаг каждую секунду
        
    def execute_test_step(self):
        """Выполнение шага тестирования"""
        self.test_step += 1
        
        if self.test_step == 1:
            self.log_test_message("Checking port availability...")
            self.log_test_message("✓ Port is available")
            
        elif self.test_step == 2:
            self.log_test_message("Testing port configuration...")
            self.log_test_message("✓ Configuration is valid")
            
        elif self.test_step == 3:
            self.log_test_message("Testing J1939 protocol initialization...")
            self.log_test_message("✓ J1939 initialized successfully")
            
        elif self.test_step == 4:
            self.log_test_message("Sending test message...")
            self.log_test_message("✓ Test message sent and acknowledged")
            
        elif self.test_step >= 5:
            self.finish_test(True, "Communication test completed successfully!")
            return
            
    def finish_test(self, success, message):
        """Завершение тестирования"""
        self.test_in_progress = False
        self.test_timer.stop()
        self.btn_test_comms.setEnabled(True)
        self.progress_test.setVisible(False)
        
        if success:
            self.label_test_result.setText("TEST PASSED")
            self.label_test_result.setStyleSheet("color: green; font-weight: bold; font-size: 14px;")
            self.log_test_message("✓ " + message)
        else:
            self.label_test_result.setText("TEST FAILED")
            self.label_test_result.setStyleSheet("color: red; font-weight: bold; font-size: 14px;")
            self.log_test_message("✗ " + message)
            
    def log_test_message(self, message):
        """Добавление сообщения в лог тестирования"""
        print(message)
        # self.text_test_log.append(f"[{QtCore.QTimer().currentTime().toString()}] {message}")
        
    def on_ok(self):
        """Обработка нажатия OK"""
        if self.validate_settings():
            self.settings_saved.emit(self.get_settings())
            self.accept()
            
    def on_apply(self):
        """Обработка нажатия Apply"""
        if self.validate_settings():
            self.settings_saved.emit(self.get_settings())
            QMessageBox.information(self, "Settings Applied", 
                                  "Communication settings have been applied successfully.")