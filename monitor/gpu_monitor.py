"""
GPU 모니터링 모듈
NVIDIA GPU의 사용률, 메모리, 온도 정보를 수집합니다.
GPUtil이 실패할 경우 Windows Performance Counters를 사용하여 폴백합니다.
"""
import platform

# 전역 Windows 모니터 객체
_windows_gpu_monitor = None

class WindowsGPUMonitor:
    def __init__(self):
        self.enabled = False
        self.pdh_available = False
        if platform.system() == 'Windows':
            try:
                import win32pdh
                self.win32pdh = win32pdh
                self.query = self.win32pdh.OpenQuery()
                self.counter_handles = []
                self.pdh_available = True
                
                # 시도할 카운터 이름들 (영어, 한글)
                # 인스턴스는 * (모든 엔진)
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
                        break # 성공하면 중단
                    except Exception:
                        continue
                        
            except ImportError:
                pass
            except Exception as e:
                pass

    def get_max_load(self):
        if not self.enabled:
            return 0
        try:
            self.win32pdh.CollectQueryData(self.query)
            max_val = 0.0
            
            for handle in self.counter_handles:
                try:
                    data = self.win32pdh.GetFormattedCounterArray(handle, self.win32pdh.PDH_FMT_DOUBLE)
                    # data is dict mapping instance names to values
                    for name, value in data.items():
                        if value > max_val:
                            max_val = value
                except Exception:
                    pass
            
            return round(max_val, 1)
        except Exception:
            return 0

def get_gpu_info():
    """GPU 관련 모든 정보를 수집하여 반환"""
    gpus = []
    
    # 1. GPUtil 시도 (NVIDIA)
    nvidia_success = False
    try:
        import GPUtil
        gpu_list = GPUtil.getGPUs()
        if gpu_list:
            for gpu in gpu_list:
                # NaN 체크
                load = gpu.load
                if load != load: load = 0
                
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
                nvidia_success = True
    except Exception:
        pass
        
    if nvidia_success:
        return {'gpus': gpus}
        
    # 2. Windows Fallback (GPUtil 실패 또는 GPU 없음)
    # 전역 모니터 객체 초기화
    global _windows_gpu_monitor
    if _windows_gpu_monitor is None:
        _windows_gpu_monitor = WindowsGPUMonitor()
    
    try:
        import wmi
        w = wmi.WMI()
        try:
            controllers = w.Win32_VideoController()
        except:
            controllers = []
        
        load = _windows_gpu_monitor.get_max_load()
        
        found_gpu = False
        if controllers:
            for i, controller in enumerate(controllers):
                if not getattr(controller, 'Name', None):
                    continue
                    
                found_gpu = True
                
                # 메모리 정보
                mem_total_mb = 0
                adapter_ram = getattr(controller, 'AdapterRAM', None)
                if adapter_ram:
                    try:
                        ram_bytes = int(adapter_ram)
                        if ram_bytes < 0: ram_bytes += 2**32
                        mem_total_mb = round(ram_bytes / (1024**2), 0)
                    except: pass
                
                gpus.append({
                    'id': i,
                    'name': controller.Name,
                    'load': load, 
                    'memory_total': mem_total_mb,
                    'memory_used': 0, 
                    'memory_free': 0, 
                    'memory_percent': 0,
                    'temperature': None,
                    'uuid': None
                })
            
    except Exception as e:
        pass
    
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
