import logging
from PyQt5.QtSerialPort import QSerialPort, QSerialPortInfo
from PyQt5.QtCore import QObject, pyqtSignal
from utils import debug_print, level_debug, level_info, level_error, level_warn

# logger = logging.getLogger('DiagECAS')

class SerialCommunication(QObject):
    """Класс для управления последовательной связью"""
    
    data_received = pyqtSignal(bytes)
    connection_changed = pyqtSignal(bool)
    error_occurred = pyqtSignal(str)
    
    def __init__(self):
        super().__init__()
        self.serial_port = QSerialPort()
        self.is_connected = False
        self.setup_serial()
        
    def setup_serial(self):
        """Настройка последовательного порта"""
        self.serial_port.readyRead.connect(self.on_data_received)
        self.serial_port.errorOccurred.connect(self.on_error)
        
    def apply_settings(self, settings):
        """Применение настроек связи"""
        self.settings = settings
        
    def connect(self):
        """Подключение к устройству"""
        if self.is_connected:
            return True
            
        try:
            if not self.settings:
                raise Exception("No communication settings configured")
                
            self.serial_port.setPortName(self.settings['port'])
            self.serial_port.setBaudRate(self.settings['baudrate'])
            
            # Настройка параметров порта
            # (здесь нужно добавить преобразование data_bits, parity, etc.)
            
            if self.serial_port.open(QSerialPort.ReadWrite):
                self.is_connected = True
                self.connection_changed.emit(True)
                debug_print(level=level_info, message=f"Connected to {self.settings['port']}")
                return True
            else:
                raise Exception(f"Failed to open port {self.settings['port']}")
                
        except Exception as e:
            debug_print(level=level_error, message=f"Connection error: {e}")
            self.error_occurred.emit(str(e))
            return False
            
    def disconnect(self):
        """Отключение от устройства"""
        if self.serial_port.isOpen():
            self.serial_port.close()
            self.is_connected = False
            self.connection_changed.emit(False)
            debug_print(level=level_info, message="Disconnected from device")
            
    def on_data_received(self):
        """Обработка входящих данных"""
        data = self.serial_port.readAll()
        if data:
            self.data_received.emit(data)
            
    def on_error(self, error):
        """Обработка ошибок связи"""
        if error == QSerialPort.ResourceError:
            self.disconnect()
            self.error_occurred.emit("Device disconnected")
            
    def send_data(self, data):
        """Отправка данных"""
        if self.is_connected and self.serial_port.isOpen():
            bytes_written = self.serial_port.write(data)
            return bytes_written == len(data)
        return False