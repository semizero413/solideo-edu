"""
GPU 모니터링 모듈
NVIDIA GPU의 사용률, 메모리, 온도 정보를 수집합니다.
GPUtil이 실패할 경우 Windows Performance Counters를 사용하여 폴백합니다.
"""
import platform
import logging
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)

# 전역 Windows 모니터 객체
_windows_gpu_monitor: Optional['WindowsGPUMonitor'] = None

class WindowsGPUMonitor:
    """Windows에서 GPU 모니터링을 위한 클래스"""
    def __init__(self) -> None:
        self.enabled = False
        self.pdh_available = False
        self.win32pdh: Optional[Any] = None
        self.query: Optional[Any] = None
        self.counter_handles: List[Any] = []

        if platform.system() == 'Windows':
            try:
                import win32pdh
                self.win32pdh = win32pdh
                self.query = self.win32pdh.OpenQuery()
                self.counter_handles = []
                self.pdh_available = True

                # 시도할 카운터 이름들 (영어, 한글)
                candidates = [
                    (None, 'GPU Engine', '*', None, -1, 'Utilization Percentage'),
                    (None, 'GPU 엔진', '*', None, -1, '사용률(%)')
                ]

                for candidate in candidates:
                    try:
                        path = self.win32pdh.MakeCounterPath(candidate)
                        handle = self.win32pdh.AddCounter(self.query, path)
                        self.counter_handles.append(handle)
                        # 초기 데이터 수집
                        self.win32pdh.CollectQueryData(self.query)
                        self.enabled = True
                        logger.debug("Windows GPU monitoring initialized")
                        break  # 성공하면 중단
                    except Exception as e:
                        logger.debug(f"Counter path failed: {e}")
                        continue

            except ImportError:
                logger.debug("win32pdh module not available")
            except Exception as e:
                logger.debug(f"Error initializing Windows GPU monitor: {e}")

    def get_max_load(self) -> float:
        """최대 GPU 사용률 반환"""
        if not self.enabled or not self.win32pdh or not self.query:
            return 0.0

        try:
            self.win32pdh.CollectQueryData(self.query)
            max_val = 0.0

            for handle in self.counter_handles:
                try:
                    data = self.win32pdh.GetFormattedCounterArray(handle, self.win32pdh.PDH_FMT_DOUBLE)
                    # data is dict mapping instance names to values
                    for name, value in data.items():
                        if isinstance(value, (int, float)) and value > max_val:
                            max_val = value
                except Exception as e:
                    logger.debug(f"Error getting counter data: {e}")
                    pass

            return round(max_val, 1)
        except Exception as e:
            logger.debug(f"Error in get_max_load: {e}")
            return 0.0

def get_gpu_info() -> Dict[str, List[Dict[str, Any]]]:
    """GPU 관련 모든 정보를 수집하여 반환"""
    gpus: List[Dict[str, Any]] = []

    # 1. GPUtil 시도 (NVIDIA)
    nvidia_success = _try_gputil_nvidia(gpus)
    if nvidia_success:
        return {'gpus': gpus}

    # 2. Windows Fallback (GPUtil 실패 또는 GPU 없음)
    _try_windows_fallback(gpus)

    # GPU를 찾을 수 없으면 기본값 반환
    if not gpus:
        gpus.append({
            'id': 0,
            'name': 'GPU Not Detected',
            'load': 0,
            'memory_total': 0,
            'memory_used': 0,
            'memory_free': 0,
            'memory_percent': 0,
            'temperature': None,
            'uuid': None
        })

    return {'gpus': gpus}


def _try_gputil_nvidia(gpus: List[Dict[str, Any]]) -> bool:
    """GPUtil을 사용하여 NVIDIA GPU 정보 수집"""
    try:
        import GPUtil
        gpu_list = GPUtil.getGPUs()
        if not gpu_list:
            return False

        for gpu in gpu_list:
            # NaN 체크
            load = gpu.load
            if load != load:  # NaN check
                load = 0

            gpus.append({
                'id': gpu.id,
                'name': gpu.name,
                'load': round(load * 100, 1),
                'memory_total': round(gpu.memoryTotal, 0),
                'memory_used': round(gpu.memoryUsed, 0),
                'memory_free': round(gpu.memoryFree, 0),
                'memory_percent': round((gpu.memoryUsed / gpu.memoryTotal) * 100, 1) if gpu.memoryTotal > 0 else 0,
                'temperature': gpu.temperature,
                'uuid': gpu.uuid
            })
        return True

    except ImportError:
        logger.debug("GPUtil not installed")
        return False
    except Exception as e:
        logger.debug(f"Error getting NVIDIA GPU info with GPUtil: {e}")
        return False


def _try_windows_fallback(gpus: List[Dict[str, Any]]) -> None:
    """Windows에서 WMI를 사용하여 GPU 정보 수집"""
    global _windows_gpu_monitor

    if _windows_gpu_monitor is None:
        _windows_gpu_monitor = WindowsGPUMonitor()

    try:
        import wmi
        w = wmi.WMI()
        try:
            controllers = w.Win32_VideoController()
        except Exception as e:
            logger.debug(f"Error querying WMI for video controllers: {e}")
            controllers = []

        load = _windows_gpu_monitor.get_max_load()

        if controllers:
            for i, controller in enumerate(controllers):
                try:
                    controller_name = getattr(controller, 'Name', None)
                    if not controller_name:
                        continue

                    # 메모리 정보
                    mem_total_mb = 0
                    adapter_ram = getattr(controller, 'AdapterRAM', None)
                    if adapter_ram:
                        try:
                            ram_bytes = int(adapter_ram)
                            if ram_bytes < 0:
                                ram_bytes += 2 ** 32
                            mem_total_mb = round(ram_bytes / (1024 ** 2), 0)
                        except (ValueError, TypeError) as e:
                            logger.debug(f"Error parsing AdapterRAM: {e}")

                    gpus.append({
                        'id': i,
                        'name': controller_name,
                        'load': load,
                        'memory_total': mem_total_mb,
                        'memory_used': 0,
                        'memory_free': 0,
                        'memory_percent': 0,
                        'temperature': None,
                        'uuid': None
                    })
                except Exception as e:
                    logger.debug(f"Error processing controller {i}: {e}")
                    continue

    except ImportError:
        logger.debug("WMI module not available")
    except Exception as e:
        logger.debug(f"Error in Windows GPU fallback: {e}")
