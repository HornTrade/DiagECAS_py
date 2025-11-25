import logging
import serial
import serial.tools.list_ports
from threading import Thread, Lock
from queue import Queue, Empty
import time
from datetime import datetime
from utils import debug_print, level_debug, level_info, level_error, level_warn

# logger = logging.getLogger('DiagECAS')

class SerialManager:
    """
    Менеджер последовательного порта для управления подключением,
    отправкой и получением данных
    """
    
    def __init__(self):
        self.serial_port = None
        self.is_connected = False
        self.is_reading = False
        self.read_thread = None
        self.write_queue = Queue()
        self.write_thread = None
        self.lock = Lock()
        
        # Callbacks для уведомлений
        self.data_received_callback = None
        self.connection_changed_callback = None
        self.error_callback = None
        
        # Статистика
        self.bytes_received = 0
        self.bytes_sent = 0
        self.last_activity = None
        self.j1939_callback = None

    def set_j1939_callback(self, callback):
        """Установка callback для J1939 сообщений"""
        self.j1939_callback = callback

    def send_j1939_message(self, message):
        """Отправка J1939 сообщения"""
        if not self.is_connected:
            return False

        try:
            if hasattr(message, 'to_bytes'):
                # Если передали объект J1939Message
                data = message.to_bytes()
            else:
                # Если передали готовые байты
                data = message

            return self.send_data(data)
        except Exception as e:
            debug_print(level=level_error, message=f"Error sending J1939 message: {e}")
            return False

    def set_callbacks(self, data_received=None, connection_changed=None, error=None):
        """Установка callback функций"""
        self.data_received_callback = data_received
        self.connection_changed_callback = connection_changed
        self.error_callback = error
        
    def get_available_ports(self):
        """Получение списка доступных COM портов"""
        try:
            ports = []
            for port in serial.tools.list_ports.comports():
                port_info = {
                    'device': port.device,
                    'name': port.name,
                    'description': port.description,
                    'hwid': port.hwid,
                    'vid': port.vid if port.vid else 'N/A',
                    'pid': port.pid if port.pid else 'N/A'
                }
                ports.append(port_info)
            return ports
        except Exception as e:
            debug_print(level=level_error, message=f"Error scanning ports: {e}")
            return []
            
    def get_port_info(self, port_name):
        """Получение информации о конкретном порте"""
        ports = self.get_available_ports()
        for port in ports:
            if port['device'] == port_name:
                return port
        return None
        
    def connect(self, port_settings):
        """
        Подключение к последовательному порту
        
        Args:
            port_settings (dict): Настройки порта {
                'port': 'COM1',
                'baudrate': 9600,
                'bytesize': 8,
                'parity': 'N',
                'stopbits': 1,
                'timeout': 1,
                'xonxoff': False,
                'rtscts': False
            }
        """
        try:
            with self.lock:
                if self.is_connected:
                    self.disconnect()
                    
                # Преобразование параметров
                parity_map = {'N': serial.PARITY_NONE, 'E': serial.PARITY_EVEN, 
                            'O': serial.PARITY_ODD, 'M': serial.PARITY_MARK, 
                            'S': serial.PARITY_SPACE}
                stopbits_map = {1: serial.STOPBITS_ONE, 1.5: serial.STOPBITS_ONE_POINT_FIVE, 
                              2: serial.STOPBITS_TWO}
                bytesize_map = {5: serial.FIVEBITS, 6: serial.SIXBITS, 
                              7: serial.SEVENBITS, 8: serial.EIGHTBITS}
                
                # Создание и настройка порта
                self.serial_port = serial.Serial()
                self.serial_port.port = port_settings['port']
                self.serial_port.baudrate = port_settings['baudrate']
                self.serial_port.bytesize = bytesize_map.get(port_settings.get('bytesize', 8), serial.EIGHTBITS)
                self.serial_port.parity = parity_map.get(port_settings.get('parity', 'N'), serial.PARITY_NONE)
                self.serial_port.stopbits = stopbits_map.get(port_settings.get('stopbits', 1), serial.STOPBITS_ONE)
                self.serial_port.timeout = port_settings.get('timeout', 1)
                self.serial_port.xonxoff = port_settings.get('xonxoff', False)
                self.serial_port.rtscts = port_settings.get('rtscts', False)
                
                # Открытие порта
                self.serial_port.open()
                
                if self.serial_port.is_open:
                    self.is_connected = True
                    self.is_reading = True
                    
                    # Сброс статистики
                    self.bytes_received = 0
                    self.bytes_sent = 0
                    self.last_activity = datetime.now()
                    
                    # Запуск потоков чтения/записи
                    self.start_read_thread()
                    self.start_write_thread()
                    
                    debug_print(level=level_info, message=f"Connected to {port_settings['port']} at {port_settings['baudrate']} baud")
                    
                    if self.connection_changed_callback:
                        self.connection_changed_callback(True, f"Connected to {port_settings['port']}")
                        
                    return True
                else:
                    raise Exception("Failed to open serial port")
                    
        except Exception as e:
            error_msg = f"Connection error: {str(e)}"
            debug_print(level=level_error, message=error_msg)
            if self.error_callback:
                self.error_callback(error_msg)
            return False
            
    def disconnect(self):
        """Отключение от порта"""
        try:
            with self.lock:
                self.is_reading = False
                self.is_connected = False
                
                # Остановка потоков
                if self.read_thread and self.read_thread.is_alive():
                    self.read_thread.join(timeout=2.0)
                    
                if self.write_thread and self.write_thread.is_alive():
                    self.write_thread.join(timeout=2.0)
                
                # Закрытие порта
                if self.serial_port and self.serial_port.is_open:
                    self.serial_port.close()
                    
                self.serial_port = None
                
                debug_print(level=level_info, message="Disconnected from serial port")
                
                if self.connection_changed_callback:
                    self.connection_changed_callback(False, "Disconnected")
                    
        except Exception as e:
            debug_print(level=level_error, message=f"Disconnection error: {e}")
            
    def start_read_thread(self):
        """Запуск потока для чтения данных"""
        def read_loop():
            debug_print(level=level_debug, message="Serial read thread started")
            while self.is_reading and self.serial_port and self.serial_port.is_open:
                try:
                    if self.serial_port.in_waiting > 0:
                        data = self.serial_port.read(self.serial_port.in_waiting)
                        if data:
                            self.bytes_received += len(data)
                            self.last_activity = datetime.now()
                            
                            if self.data_received_callback:
                                self.data_received_callback(data)
                                
                    time.sleep(0.01)  # Небольшая задержка для снижения нагрузки
                    
                except Exception as e:
                    if self.is_reading:  # Только если не преднамеренная остановка
                        debug_print(level=level_error, message=f"Read thread error: {e}")
                        if self.error_callback:
                            self.error_callback(f"Read error: {str(e)}")
                        break
                        
            debug_print(level=level_debug, message="Serial read thread stopped")
            
        self.read_thread = Thread(target=read_loop, daemon=True)
        self.read_thread.start()
        
    def start_write_thread(self):
        """Запуск потока для отправки данных"""
        def write_loop():
            debug_print(level=level_debug, message="Serial write thread started")
            while self.is_reading:
                try:
                    # Блокирующее ожидание данных с таймаутом
                    data = self.write_queue.get(timeout=1.0)
                    
                    if data and self.serial_port and self.serial_port.is_open:
                        bytes_written = self.serial_port.write(data)
                        self.bytes_sent += bytes_written
                        self.last_activity = datetime.now()
                        debug_print(level=level_debug, message=f"Sent {bytes_written} bytes")
                        
                except Empty:
                    continue  # Таймаут - проверяем условие цикла
                except Exception as e:
                    if self.is_reading:  # Только если не преднамеренная остановка
                        debug_print(level=level_error, message=f"Write thread error: {e}")
                        if self.error_callback:
                            self.error_callback(f"Write error: {str(e)}")
                    break
                    
            debug_print(level=level_debug, message="Serial write thread stopped")
            
        self.write_thread = Thread(target=write_loop, daemon=True)
        self.write_thread.start()
        
    def send_data(self, data):
        """
        Отправка данных через порт
        
        Args:
            data: bytes или bytearray для отправки
        """
        if not self.is_connected:
            debug_print(level=level_warn, message="Not connected - cannot send data")
            return False
            
        try:
            if isinstance(data, str):
                data = data.encode('utf-8')
            elif not isinstance(data, (bytes, bytearray)):
                debug_print(level=level_error, message="Data must be string, bytes or bytearray")
                return False
                
            self.write_queue.put(data)
            return True
            
        except Exception as e:
            debug_print(level=level_error, message=f"Send data error: {e}")
            return False
            
    def send_hex(self, hex_string):
        """
        Отправка HEX данных
        
        Args:
            hex_string (str): HEX строка (например, "A0 12 34 FF")
        """
        try:
            # Удаляем пробелы и преобразуем
            hex_string = hex_string.replace(' ', '').replace('0x', '')
            data = bytes.fromhex(hex_string)
            return self.send_data(data)
        except ValueError as e:
            debug_print(level=level_error, message=f"Invalid HEX string: {e}")
            return False
            
    def get_stats(self):
        """Получение статистики соединения"""
        return {
            'connected': self.is_connected,
            'bytes_received': self.bytes_received,
            'bytes_sent': self.bytes_sent,
            'last_activity': self.last_activity,
            'queue_size': self.write_queue.qsize()
        }
        
    def clear_stats(self):
        """Очистка статистики"""
        self.bytes_received = 0
        self.bytes_sent = 0
        
    def set_dtr(self, state):
        """Управление линией DTR"""
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.dtr = state
            
    def set_rts(self, state):
        """Управление линией RTS"""
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.rts = state
            
    def flush_buffers(self):
        """Очистка буферов порта"""
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.reset_input_buffer()
            self.serial_port.reset_output_buffer()