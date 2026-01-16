"""
CPU 모니터링 모듈
CPU 사용률, 주파수, 코어별 사용률, 온도 정보를 수집합니다.
"""
import psutil
import platform
import logging
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


def get_cpu_info() -> Dict[str, Any]:
    """CPU 관련 모든 정보를 수집하여 반환"""
    try:
        # CPU 사용률 (전체)
        cpu_percent = psutil.cpu_percent(interval=0)

        # CPU 코어별 사용률
        cpu_percent_per_core = psutil.cpu_percent(interval=0, percpu=True)

        # CPU 주파수
        cpu_freq = psutil.cpu_freq()
        current_freq = cpu_freq.current if cpu_freq else 0
        max_freq = cpu_freq.max if cpu_freq else 0

        # CPU 코어 수
        cpu_count_logical = psutil.cpu_count(logical=True)
        cpu_count_physical = psutil.cpu_count(logical=False)

        # CPU 온도
        cpu_temp = get_cpu_temperature()

        # CPU 시간 통계
        cpu_times = psutil.cpu_times_percent(interval=0)

        return {
            'percent': cpu_percent,
            'percent_per_core': cpu_percent_per_core,
            'frequency_current': round(current_freq, 2),
            'frequency_max': round(max_freq, 2),
            'cores_logical': cpu_count_logical,
            'cores_physical': cpu_count_physical,
            'temperature': cpu_temp,
            'times': {
                'user': round(cpu_times.user, 2),
                'system': round(cpu_times.system, 2),
                'idle': round(cpu_times.idle, 2)
            }
        }
    except Exception as e:
        logger.error(f"Error getting CPU info: {e}", exc_info=True)
        return {'error': str(e), 'percent': 0}


def get_cpu_temperature() -> Optional[float]:
    """CPU 온도를 가져옵니다"""
    try:
        if platform.system() == 'Windows':
            return _get_windows_cpu_temperature()
        else:
            return _get_unix_cpu_temperature()
    except Exception as e:
        logger.debug(f"CPU temperature not available: {e}")
        return None


def _get_windows_cpu_temperature() -> Optional[float]:
    """Windows에서 CPU 온도를 가져옵니다"""
    try:
        import wmi
        w = wmi.WMI(namespace="root\\wmi")
        temperature_info = w.MSAcpi_ThermalZoneTemperature()
        if temperature_info:
            # 온도는 10분의 1 켈빈 단위로 반환됨
            temp_kelvin = temperature_info[0].CurrentTemperature / 10.0
            temp_celsius = temp_kelvin - 273.15
            return round(temp_celsius, 1)
    except ImportError:
        logger.debug("WMI module not available")
    except (AttributeError, IndexError) as e:
        logger.debug(f"Error accessing WMI temperature: {e}")
    except Exception as e:
        logger.debug(f"Unexpected error getting Windows CPU temperature: {e}")
    return None


def _get_unix_cpu_temperature() -> Optional[float]:
    """Linux/Mac에서 CPU 온도를 가져옵니다"""
    try:
        temps = psutil.sensors_temperatures()
        if temps:
            for name, entries in temps.items():
                if entries:
                    return round(entries[0].current, 1)
    except (AttributeError, OSError) as e:
        logger.debug(f"Error getting Unix CPU temperature: {e}")
    except Exception as e:
        logger.debug(f"Unexpected error getting Unix CPU temperature: {e}")
    return None
