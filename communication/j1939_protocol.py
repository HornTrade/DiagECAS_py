import logging
import struct
import time
from datetime import datetime
from enum import Enum
from threading import Lock
import binascii

from utils import level_warn
from utils import debug_print, level_debug, level_info, level_error, level_warn

# logger = logging.getLogger('DiagECAS')

class J1939Priority(Enum):
    """Приоритеты J1939 сообщений"""
    HIGHEST = 0
    HIGH = 1
    MEDIUM = 2
    LOW = 3
    LOWEST = 4

class J1939PGN(Enum):
    """Известные PGN (Parameter Group Numbers)"""
    # Диагностические PGN
    DIAGNOSTIC_MESSAGE_1 = 0x00FECA  # DM1 - Active diagnostic trouble codes
    DIAGNOSTIC_MESSAGE_2 = 0x00FECB  # DM2 - Previously active DTCs
    DIAGNOSTIC_MESSAGE_3 = 0x00FECC  # DM3 - Diagnostic data readiness
    REQUEST_FOR_DM = 0x00EA00        # Запрос диагностических сообщений
    
    # Данные ECAS
    VEHICLE_AIR_PRESSURE = 0x00FEF1  # Давление в пневмосистеме
    VEHICLE_HEIGHT = 0x00FEF2        # Высота транспортного средства
    SUSPENSION_CONTROL = 0x00FEF3    # Управление подвеской
    
    # Общие PGN
    SOFTWARE_IDENTIFICATION = 0x00FEDA  # Идентификация ПО
    COMPONENT_IDENTIFICATION = 0x00FEDC # Идентификация компонента

class J1939Message:
    """Класс для представления J1939 сообщения"""
    
    def __init__(self, priority=J1939Priority.MEDIUM, pgn=0, source_address=0, 
                 destination_address=0xFF, data=b''):
        self.priority = priority
        self.pgn = pgn
        self.source_address = source_address
        self.destination_address = destination_address
        self.data = data
        self.timestamp = datetime.now()
        
    @property
    def can_id(self):
        """Вычисление CAN ID из компонентов J1939"""
        # J1939 CAN ID структура:
        # [Priority (3 bit)][Reserved (1 bit)][DP (1 bit)][PF (8 bit)][PS (8 bit)][SA (8 bit)]
        priority_bits = self.priority.value & 0x07
        dp_bit = 0  # Data Page
        pf = (self.pgn >> 8) & 0xFF  # PDU Format
        ps = self.pgn & 0xFF         # PDU Specific
        
        # Определяем PS (Destination Address или Group Extension)
        if pf < 0xF0:
            # PDU1 format - PS содержит Destination Address
            ps = self.destination_address
        else:
            # PDU2 format - PS содержит Group Extension
            ps = self.pgn & 0xFF
            
        can_id = (priority_bits << 26) | (dp_bit << 25) | (pf << 16) | (ps << 8) | self.source_address
        return can_id & 0x1FFFFFFF  # 29-bit CAN ID
        
    def to_bytes(self):
        """Преобразование сообщения в байты для отправки"""
        # Формируем CAN ID
        can_id = self.can_id
        
        # Формируем данные (максимум 8 байт для CAN)
        data_bytes = self.data[:8]
        
        return can_id.to_bytes(4, byteorder='big') + data_bytes
        
    @classmethod
    def from_bytes(cls, data):
        """Создание сообщения из полученных байтов"""
        if len(data) < 4:
            raise ValueError("Data too short for J1939 message")
            
        # Извлекаем CAN ID
        can_id = int.from_bytes(data[:4], byteorder='big')
        
        # Парсим CAN ID
        priority = (can_id >> 26) & 0x07
        dp = (can_id >> 25) & 0x01  # Data Page
        pf = (can_id >> 16) & 0xFF  # PDU Format
        ps = (can_id >> 8) & 0xFF   # PDU Specific
        sa = can_id & 0xFF          # Source Address
        
        # Определяем PGN
        if pf < 0xF0:
            # PDU1 format
            pgn = (dp << 16) | (pf << 8) | ps
            destination_address = ps
        else:
            # PDU2 format
            pgn = (dp << 16) | (pf << 8) | ps
            destination_address = 0xFF  # Broadcast
            
        data_bytes = data[4:]
        
        return cls(
            priority=J1939Priority(priority),
            pgn=pgn,
            source_address=sa,
            destination_address=destination_address,
            data=data_bytes
        )
        
    def __str__(self):
        return (f"J1939[P:{self.priority.value} PGN:{self.pgn:06X} "
                f"SA:{self.source_address:02X} DA:{self.destination_address:02X} "
                f"Data:{self.data.hex().upper()}]")

class J1939Decoder:
    """Класс для декодирования J1939 данных"""
    
    @staticmethod
    def decode_dm1(data):
        """Декодирование DM1 (Active diagnostic trouble codes)"""
        if len(data) < 8:
            return "Invalid DM1 data"
            
        try:
            # Парсим DM1 данные
            lamps = data[0]  # Статус ламп
            reserved = data[1]  # Зарезервировано
            dtc_count = (data[2] >> 4) & 0x0F  # Количество DTC
            
            result = f"DM1 - Lamps: 0x{lamps:02X}, DTCs: {dtc_count}\n"
            
            # Читаем DTC (по 4 байта на каждый)
            for i in range(dtc_count):
                offset = 3 + i * 4
                if offset + 4 <= len(data):
                    dtc_data = data[offset:offset + 4]
                    spn = int.from_bytes(dtc_data[:3], byteorder='big', signed=False) & 0x7FFFF
                    fmi = dtc_data[2] & 0x1F
                    cm = (dtc_data[3] >> 7) & 0x01
                    oc = dtc_data[3] & 0x7F
                    
                    result += f"  DTC{i+1}: SPN={spn}, FMI={fmi}, CM={cm}, OC={oc}\n"
                    
            return result
        except Exception as e:
            return f"DM1 decode error: {e}"
            
    @staticmethod
    def decode_vehicle_height(data):
        """Декодирование данных высоты транспортного средства"""
        if len(data) >= 8:
            try:
                # Пример декодирования высоты (зависит от конкретной реализации)
                front_height = data[0]  # Передняя высота
                rear_height = data[1]   # Задняя высота
                return f"Vehicle Height - Front: {front_height}mm, Rear: {rear_height}mm"
            except Exception as e:
                return f"Height decode error: {e}"
        return "Invalid height data"
        
    @staticmethod
    def decode_air_pressure(data):
        """Декодирование данных давления воздуха"""
        if len(data) >= 8:
            try:
                pressures = []
                for i in range(4):
                    pressure = int.from_bytes(data[i*2:i*2+2], byteorder='big') / 10.0
                    pressures.append(pressure)
                return f"Air Pressure - {pressures} kPa"
            except Exception as e:
                return f"Pressure decode error: {e}"
        return "Invalid pressure data"

class J1939Manager:
    """
    Менеджер J1939 протокола для обработки сообщений и управления состоянием
    """
    
    def __init__(self, serial_manager=None):
        self.serial_manager = serial_manager
        self.lock = Lock()
        self.source_address = 0x80  # Адрес по умолчанию для диагностического инструмента
        self.destination_address = 0x00  # Адрес получателя по умолчанию
        
        # Callbacks
        self.message_received_callback = None
        self.error_callback = None
        
        # Статистика
        self.messages_sent = 0
        self.messages_received = 0
        self.last_message_time = None
        
        # Декодер
        self.decoder = J1939Decoder()
        
    def set_callbacks(self, message_received=None, error=None):
        """Установка callback функций"""
        self.message_received_callback = message_received
        self.error_callback = error
        
    def set_addresses(self, source, destination=0xFF):
        """Установка адресов источника и назначения"""
        self.source_address = source & 0xFF
        self.destination_address = destination & 0xFF
        
    def send_message(self, pgn, data, priority=J1939Priority.MEDIUM, destination=None):
        """Отправка J1939 сообщения"""
        if not self.serial_manager or not self.serial_manager.is_connected:
            debug_print(level=level_warn, message="Not connected - cannot send J1939 message")
            return False
            
        try:
            if destination is None:
                destination = self.destination_address
                
            message = J1939Message(
                priority=priority,
                pgn=pgn,
                source_address=self.source_address,
                destination_address=destination,
                data=data
            )
            
            # Преобразуем в байты и отправляем
            message_bytes = message.to_bytes()
            success = self.serial_manager.send_data(message_bytes)
            
            if success:
                self.messages_sent += 1
                self.last_message_time = datetime.now()
                debug_print(level=level_debug, message=f"J1939 message sent: {message}")
                
            return success
            
        except Exception as e:
            error_msg = f"Failed to send J1939 message: {e}"
            debug_print(level=level_error, message=error_msg)
            if self.error_callback:
                self.error_callback(error_msg)
            return False
            
    def request_dm1(self, destination=None):
        """Запрос DM1 (Active diagnostic trouble codes)"""
        return self.send_message(
            pgn=J1939PGN.REQUEST_FOR_DM.value,
            data=b'\xFE\xCA\x00\x00\x00\x00\x00\x00',  # Запрос DM1
            destination=destination
        )
        
    def request_dm2(self, destination=None):
        """Запрос DM2 (Previously active diagnostic trouble codes)"""
        return self.send_message(
            pgn=J1939PGN.REQUEST_FOR_DM.value,
            data=b'\xFE\xCB\x00\x00\x00\x00\x00\x00',  # Запрос DM2
            destination=destination
        )
        
    def request_vehicle_height(self, destination=None):
        """Запрос данных высоты транспортного средства"""
        return self.send_message(
            pgn=J1939PGN.REQUEST_FOR_DM.value,
            data=b'\xFE\xF2\x00\x00\x00\x00\x00\x00',  # Запрос высоты
            destination=destination
        )
        
    def request_air_pressure(self, destination=None):
        """Запрос данных давления воздуха"""
        return self.send_message(
            pgn=J1939PGN.REQUEST_FOR_DM.value,
            data=b'\xFE\xF1\x00\x00\x00\x00\x00\x00',  # Запрос давления
            destination=destination
        )
        
    def send_test_message(self):
        """Отправка тестового сообщения"""
        test_data = bytes([0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08])
        return self.send_message(
            pgn=0x12345,  # Тестовый PGN
            data=test_data,
            priority=J1939Priority.LOW
        )
        
    def process_received_data(self, data):
        """Обработка полученных данных как J1939 сообщений"""
        try:
            if len(data) < 12:  # Минимальная длина для J1939 over serial
                return
                
            # Пытаемся распарсить как J1939 сообщение
            message = J1939Message.from_bytes(data)
            self.messages_received += 1
            self.last_message_time = datetime.now()
            
            debug_print(level=level_debug, message=f"J1939 message received: {message}")
            
            # Декодируем данные в зависимости от PGN
            decoded_info = self.decode_message_data(message)
            
            if self.message_received_callback:
                self.message_received_callback(message, decoded_info)
                
        except Exception as e:
            debug_print(level=level_warn, message=f"Failed to parse J1939 message: {e}")
            
    def decode_message_data(self, message):
        """Декодирование данных сообщения в зависимости от PGN"""
        try:
            if message.pgn == J1939PGN.DIAGNOSTIC_MESSAGE_1.value:
                return self.decoder.decode_dm1(message.data)
            elif message.pgn == J1939PGN.VEHICLE_HEIGHT.value:
                return self.decoder.decode_vehicle_height(message.data)
            elif message.pgn == J1939PGN.VEHICLE_AIR_PRESSURE.value:
                return self.decoder.decode_air_pressure(message.data)
            elif message.pgn == J1939PGN.SOFTWARE_IDENTIFICATION.value:
                return f"Software ID: {message.data.decode('ascii', errors='ignore')}"
            else:
                return f"Raw data: {message.data.hex().upper()}"
                
        except Exception as e:
            return f"Decode error: {e}"
            
    def get_stats(self):
        """Получение статистики"""
        return {
            'messages_sent': self.messages_sent,
            'messages_received': self.messages_received,
            'last_message_time': self.last_message_time,
            'source_address': self.source_address,
            'destination_address': self.destination_address
        }
        
    def clear_stats(self):
        """Очистка статистики"""
        self.messages_sent = 0
        self.messages_received = 0