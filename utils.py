import threading
import logging
from dataclasses import dataclass
import datetime
from inspect import currentframe, getframeinfo
from typing import List, Optional, Dict

# debug_log_area:scrolledtext.ScrolledText = None
# debug_log_size:int = 0

level_info = 1
level_error = 2
level_critical = level_error
level_FATAL = level_error
level_debug = 3
level_warn = 4
level_warn = level_warn
level_NOTSET = 0

# Настройка логирования
logging.basicConfig(level=logging.WARN)
logger = logging.getLogger('DiagECAS')

def debug_print( level:int = 0, message:str = "") -> None:
    # global debug_log_area
    # global debug_log_size
    #logging.info(message)
    timestamp = datetime.datetime.now().strftime("%X")
    frame_info = getframeinfo(currentframe().f_back)
    thread_name = threading.current_thread().name
    print_msg = f"{timestamp}: {thread_name}: {message} - ({frame_info.function})[File \"{frame_info.filename}\", line {frame_info.lineno}]"
    print(print_msg)
    if level == level_debug:
        logger.debug(print_msg)
    elif level == level_warn:
        logger.warning(print_msg)
    elif level == level_error:
        logger.error(print_msg)
    elif level == level_info:
        logger.info(print_msg)
    # if debug_log_area and level < 4:
    #     print_msg = f"{timestamp}: " + frame_info.filename.split('\\')[-1] + f", {frame_info.lineno}: {message}\n"
    #     debug_log_area.config(state="normal")
    #     debug_log_area.insert('end', print_msg, "green_tag" if level == 1 else "red_tag" if level == 2 else "blue_tag")
    #     debug_log_size = int(debug_log_area.index("end").split(".")[0])
    #     # debug_log_area.config(state="disabled")
    #     if debug_log_size > 100:
    #         debug_log_area.delete('1.0', f"{debug_log_size - 100}.0")
    #     debug_log_area.see('end')
    #     debug_log_area.config(state="disabled")


