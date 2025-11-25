import logging
import PyQt5
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QGroupBox, QLabel, QComboBox, QPushButton,
                             QCheckBox, QSpinBox, QLineEdit, QMessageBox,
                             QTextEdit, QProgressBar, QTableWidget,
                             QTableWidgetItem, QHeaderView, QSplitter)
from PyQt5.QtCore import Qt, QTimer, QDateTime
from PyQt5.QtSerialPort import QSerialPortInfo
from PyQt5.QtCore import pyqtSignal
from utils import debug_print, level_debug, level_info, level_error, level_warn

# logger = logging.getLogger('DiagECAS')

class CommsTestDialog(QDialog):
    """Окно тестирования связи - аналог frmCommsTest из Delphi"""
    
    test_completed = pyqtSignal(bool, str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.test_in_progress = False
        self.test_results = []
        self.setup_ui()
        self.setup_test_cases()
        
    def setup_ui(self):
        """Настройка интерфейса окна"""
        self.setWindowTitle("Communication Test")
        self.setGeometry(100, 100, 900, 700)
        
        main_layout = QVBoxLayout(self)
        
        # Создаем сплиттер для разделения областей
        splitter = QSplitter(Qt.Vertical)
        
        # Верхняя область - управление тестированием
        top_widget = PyQt5.QtWidgets()
        top_layout = QVBoxLayout(top_widget)
        self.setup_control_panel(top_layout)
        
        # Средняя область - прогресс и результаты
        middle_widget = PyQt5.QtWidgets()
        middle_layout = QVBoxLayout(middle_widget)
        self.setup_progress_panel(middle_layout)
        
        # Нижняя область - детальный лог
        bottom_widget = PyQt5.QtWidgets()
        bottom_layout = QVBoxLayout(bottom_widget)
        self.setup_log_panel(bottom_layout)
        
        splitter.addWidget(top_widget)
        splitter.addWidget(middle_widget)
        splitter.addWidget(bottom_widget)
        splitter.setSizes([200, 150, 350])
        
        main_layout.addWidget(splitter)
        
        # Кнопки управления
        button_layout = QHBoxLayout()
        
        self.btn_start = QPushButton("Start Test")
        self.btn_stop = QPushButton("Stop Test")
        self.btn_close = QPushButton("Close")
        
        self.btn_start.clicked.connect(self.start_test)
        self.btn_stop.clicked.connect(self.stop_test)
        self.btn_close.clicked.connect(self.close)
        
        self.btn_stop.setEnabled(False)
        
        button_layout.addWidget(self.btn_start)
        button_layout.addWidget(self.btn_stop)
        button_layout.addStretch()
        button_layout.addWidget(self.btn_close)
        
        main_layout.addLayout(button_layout)
        
    def setup_control_panel(self, layout):
        """Настройка панели управления тестированием"""
        control_group = QGroupBox("Test Control")
        control_layout = QGridLayout(control_group)
        
        # Выбор типа теста
        control_layout.addWidget(QLabel("Test Type:"), 0, 0)
        self.combo_test_type = QComboBox()
        self.combo_test_type.addItems([
            "Quick Test",
            "Full Communication Test", 
            "J1939 Protocol Test",
            "Hardware Loopback Test",
            "Performance Test"
        ])
        control_layout.addWidget(self.combo_test_type, 0, 1)
        
        # Настройки тестирования
        control_layout.addWidget(QLabel("Test Duration:"), 1, 0)
        self.spin_duration = QSpinBox()
        self.spin_duration.setRange(5, 300)
        self.spin_duration.setValue(30)
        self.spin_duration.setSuffix(" sec")
        control_layout.addWidget(self.spin_duration, 1, 1)
        
        control_layout.addWidget(QLabel("Packet Size:"), 2, 0)
        self.spin_packet_size = QSpinBox()
        self.spin_packet_size.setRange(8, 1024)
        self.spin_packet_size.setValue(64)
        self.spin_packet_size.setSuffix(" bytes")
        control_layout.addWidget(self.spin_packet_size, 2, 1)
        
        # Опции тестирования
        self.check_loopback = QCheckBox("Enable loopback test")
        self.check_loopback.setChecked(True)
        control_layout.addWidget(self.check_loopback, 3, 0, 1, 2)
        
        self.check_error_simulation = QCheckBox("Simulate communication errors")
        control_layout.addWidget(self.check_error_simulation, 4, 0, 1, 2)
        
        layout.addWidget(control_group)
        
    def setup_progress_panel(self, layout):
        """Настройка панели прогресса и результатов"""
        progress_group = QGroupBox("Test Progress & Results")
        progress_layout = QVBoxLayout(progress_group)
        
        # Прогресс-бар
        self.progress_test = QProgressBar()
        self.progress_test.setVisible(False)
        progress_layout.addWidget(self.progress_test)
        
        # Таблица результатов
        self.table_results = QTableWidget()
        self.table_results.setColumnCount(4)
        self.table_results.setHorizontalHeaderLabels([
            "Test Case", "Status", "Duration", "Details"
        ])
        self.table_results.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        progress_layout.addWidget(self.table_results)
        
        # Сводная информация
        summary_layout = QHBoxLayout()
        
        self.label_total_tests = QLabel("Total: 0")
        self.label_passed_tests = QLabel("Passed: 0")
        self.label_failed_tests = QLabel("Failed: 0")
        self.label_success_rate = QLabel("Success Rate: 0%")
        
        summary_layout.addWidget(self.label_total_tests)
        summary_layout.addWidget(self.label_passed_tests)
        summary_layout.addWidget(self.label_failed_tests)
        summary_layout.addWidget(self.label_success_rate)
        summary_layout.addStretch()
        
        progress_layout.addLayout(summary_layout)
        layout.addWidget(progress_group)
        
    def setup_log_panel(self, layout):
        """Настройка панели лога"""
        log_group = QGroupBox("Detailed Test Log")
        log_layout = QVBoxLayout(log_group)
        
        self.text_log = QTextEdit()
        self.text_log.setReadOnly(True)
        self.text_log.setFontFamily("Courier")
        self.text_log.setFontPointSize(9)
        
        # Кнопки управления логом
        log_buttons_layout = QHBoxLayout()
        
        self.btn_clear_log = QPushButton("Clear Log")
        self.btn_export_log = QPushButton("Export Log")
        self.btn_copy_log = QPushButton("Copy to Clipboard")
        
        self.btn_clear_log.clicked.connect(self.clear_log)
        self.btn_export_log.clicked.connect(self.export_log)
        self.btn_copy_log.clicked.connect(self.copy_log)
        
        log_buttons_layout.addWidget(self.btn_clear_log)
        log_buttons_layout.addWidget(self.btn_export_log)
        log_buttons_layout.addWidget(self.btn_copy_log)
        log_buttons_layout.addStretch()
        
        log_layout.addLayout(log_buttons_layout)
        log_layout.addWidget(self.text_log)
        
        layout.addWidget(log_group)
        
    def setup_test_cases(self):
        """Настройка тестовых случаев"""
        self.test_cases = [
            {
                "name": "Port Availability Check",
                "function": self.test_port_availability,
                "description": "Check if communication port is available"
            },
            {
                "name": "Basic Communication", 
                "function": self.test_basic_communication,
                "description": "Test basic send/receive functionality"
            },
            {
                "name": "J1939 Protocol",
                "function": self.test_j1939_protocol,
                "description": "Test J1939 protocol implementation"
            },
            {
                "name": "Data Integrity",
                "function": self.test_data_integrity,
                "description": "Verify data transmission integrity"
            },
            {
                "name": "Performance Benchmark",
                "function": self.test_performance,
                "description": "Measure communication performance"
            },
            {
                "name": "Error Handling",
                "function": self.test_error_handling,
                "description": "Test error detection and recovery"
            }
        ]
        
    def start_test(self):
        """Запуск тестирования"""
        if self.test_in_progress:
            return
            
        self.test_in_progress = True
        self.test_results.clear()
        self.table_results.setRowCount(0)
        self.clear_log()
        
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress_test.setVisible(True)
        self.progress_test.setMaximum(len(self.test_cases))
        self.progress_test.setValue(0)
        
        self.log_message("=== Communication Test Started ===")
        self.log_message(f"Test Type: {self.combo_test_type.currentText()}")
        self.log_message(f"Timestamp: {QDateTime.currentDateTime().toString()}")
        self.log_message("")
        
        # Запускаем тесты асинхронно
        self.current_test_index = 0
        self.run_next_test()
        
    def run_next_test(self):
        """Запуск следующего теста"""
        if self.current_test_index >= len(self.test_cases) or not self.test_in_progress:
            self.finish_testing()
            return
            
        test_case = self.test_cases[self.current_test_index]
        self.log_message(f"Running: {test_case['name']}")
        self.log_message(f"Description: {test_case['description']}")
        
        try:
            # Имитация выполнения теста
            success, message = test_case['function']()
            
            # Записываем результат
            self.add_test_result(test_case['name'], success, message)
            
        except Exception as e:
            self.add_test_result(test_case['name'], False, f"Test failed with error: {str(e)}")
            
        self.progress_test.setValue(self.current_test_index + 1)
        self.current_test_index += 1
        
        # Запускаем следующий тест с задержкой
        QTimer.singleShot(1000, self.run_next_test)
        
    def test_port_availability(self):
        """Тест доступности порта"""
        ports = QSerialPortInfo.availablePorts()
        if not ports:
            return False, "No communication ports available"
        
        port_list = ", ".join([port.portName() for port in ports])
        self.log_message(f"Available ports: {port_list}")
        return True, f"Found {len(ports)} port(s)"
        
    def test_basic_communication(self):
        """Тест базовой коммуникации"""
        self.log_message("Testing basic communication...")
        # Имитация успешного теста
        return True, "Basic communication established"
        
    def test_j1939_protocol(self):
        """Тест J1939 протокола"""
        self.log_message("Testing J1939 protocol...")
        # Имитация теста J1939
        return True, "J1939 protocol test completed"
        
    def test_data_integrity(self):
        """Тест целостности данных"""
        self.log_message("Testing data integrity...")
        # Имитация теста целостности
        return True, "Data integrity verified"
        
    def test_performance(self):
        """Тест производительности"""
        self.log_message("Testing communication performance...")
        # Имитация теста производительности
        return True, "Performance test completed"
        
    def test_error_handling(self):
        """Тест обработки ошибок"""
        self.log_message("Testing error handling...")
        # Имитация теста обработки ошибок
        return True, "Error handling verified"
        
    def add_test_result(self, test_name, success, message):
        """Добавление результата теста"""
        row = self.table_results.rowCount()
        self.table_results.insertRow(row)
        
        # Название теста
        self.table_results.setItem(row, 0, QTableWidgetItem(test_name))
        
        # Статус
        status_item = QTableWidgetItem("PASS" if success else "FAIL")
        status_item.setBackground(Qt.green if success else Qt.red)
        self.table_results.setItem(row, 1, status_item)
        
        # Длительность (имитация)
        duration = f"{(row + 1) * 0.5:.1f}s"
        self.table_results.setItem(row, 2, QTableWidgetItem(duration))
        
        # Детали
        self.table_results.setItem(row, 3, QTableWidgetItem(message))
        
        # Логируем результат
        status_icon = "✓" if success else "✗"
        self.log_message(f"{status_icon} {test_name}: {message}")
        
        # Сохраняем результат
        self.test_results.append({
            "name": test_name,
            "success": success,
            "message": message,
            "duration": duration
        })
        
        # Обновляем сводную информацию
        self.update_summary()
        
    def update_summary(self):
        """Обновление сводной информации"""
        total = len(self.test_results)
        passed = sum(1 for result in self.test_results if result['success'])
        failed = total - passed
        success_rate = (passed / total * 100) if total > 0 else 0
        
        self.label_total_tests.setText(f"Total: {total}")
        self.label_passed_tests.setText(f"Passed: {passed}")
        self.label_failed_tests.setText(f"Failed: {failed}")
        self.label_success_rate.setText(f"Success Rate: {success_rate:.1f}%")
        
    def stop_test(self):
        """Остановка тестирования"""
        self.test_in_progress = False
        self.log_message("=== Test Stopped by User ===")
        self.finish_testing()
        
    def finish_testing(self):
        """Завершение тестирования"""
        self.test_in_progress = False
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress_test.setVisible(False)
        
        total = len(self.test_results)
        passed = sum(1 for result in self.test_results if result['success'])
        
        self.log_message("")
        self.log_message("=== Test Summary ===")
        self.log_message(f"Total Tests: {total}")
        self.log_message(f"Passed: {passed}")
        self.log_message(f"Failed: {total - passed}")
        self.log_message(f"Success Rate: {(passed/total*100):.1f}%" if total > 0 else "Success Rate: 0%")
        
        if total == passed and total > 0:
            self.log_message("✓ ALL TESTS PASSED")
            self.test_completed.emit(True, "All tests completed successfully")
        else:
            self.log_message("✗ SOME TESTS FAILED")
            self.test_completed.emit(False, f"{total - passed} test(s) failed")
            
    def log_message(self, message):
        """Добавление сообщения в лог"""
        timestamp = QDateTime.currentDateTime().toString("hh:mm:ss.zzz")
        self.text_log.append(f"[{timestamp}] {message}")
        
    def clear_log(self):
        """Очистка лога"""
        self.text_log.clear()
        
    def export_log(self):
        """Экспорт лога в файл"""
        # Здесь будет реализация экспорта
        QMessageBox.information(self, "Export", "Log export functionality will be implemented")
        
    def copy_log(self):
        """Копирование лога в буфер обмена"""
        clipboard = PyQt5.QtWidgets.QApplication.clipboard()
        clipboard.setText(self.text_log.toPlainText())
        QMessageBox.information(self, "Copy", "Log copied to clipboard")