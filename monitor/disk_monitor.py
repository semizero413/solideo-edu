"""
디스크 모니터링 모듈
디스크 파티션별 용량, 사용량, I/O 속도를 수집합니다.
"""
import psutil
import time
import logging
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)

# 이전 I/O 카운터 저장 (속도 계산용)
_prev_io_counters: Optional[Any] = None
_prev_io_time: Optional[float] = None


def bytes_to_gb(bytes_value: float) -> float:
    """바이트를 GB로 변환"""
    return round(bytes_value / (1024 ** 3), 2)


def bytes_to_mb(bytes_value: float) -> float:
    """바이트를 MB로 변환"""
    return round(bytes_value / (1024 ** 2), 2)


def get_disk_info() -> Dict[str, Any]:
    """디스크 관련 모든 정보를 수집하여 반환"""
    global _prev_io_counters, _prev_io_time

    try:
        partitions: List[Dict[str, Any]] = []

        # 디스크 파티션 정보
        for partition in psutil.disk_partitions():
            try:
                usage = psutil.disk_usage(partition.mountpoint)
                partitions.append({
                    'device': partition.device,
                    'mountpoint': partition.mountpoint,
                    'fstype': partition.fstype,
                    'total': bytes_to_gb(usage.total),
                    'used': bytes_to_gb(usage.used),
                    'free': bytes_to_gb(usage.free),
                    'percent': usage.percent
                })
            except (PermissionError, OSError) as e:
                logger.debug(f"Skipping inaccessible partition: {partition.mountpoint} - {e}")
                continue

        # 디스크 I/O 통계
        try:
            current_io = psutil.disk_io_counters()
            current_time = time.time()

            read_speed = 0.0
            write_speed = 0.0

            if _prev_io_counters and _prev_io_time:
                time_diff = current_time - _prev_io_time
                if time_diff > 0:
                    read_speed = bytes_to_mb((current_io.read_bytes - _prev_io_counters.read_bytes) / time_diff)
                    write_speed = bytes_to_mb((current_io.write_bytes - _prev_io_counters.write_bytes) / time_diff)

            _prev_io_counters = current_io
            _prev_io_time = current_time

            return {
                'partitions': partitions,
                'io': {
                    'read_speed_mb': max(0, read_speed),
                    'write_speed_mb': max(0, write_speed),
                    'read_count': current_io.read_count,
                    'write_count': current_io.write_count,
                    'read_bytes_total': bytes_to_gb(current_io.read_bytes),
                    'write_bytes_total': bytes_to_gb(current_io.write_bytes)
                }
            }
        except (AttributeError, OSError) as e:
            logger.debug(f"Disk I/O counters not available: {e}")
            return {
                'partitions': partitions,
                'io': {
                    'read_speed_mb': 0,
                    'write_speed_mb': 0,
                    'read_count': 0,
                    'write_count': 0,
                    'read_bytes_total': 0,
                    'write_bytes_total': 0
                }
            }

    except Exception as e:
        logger.error(f"Error getting disk info: {e}", exc_info=True)
        return {'error': str(e)}
