"""
네트워크 모니터링 모듈
네트워크 인터페이스별 송수신 트래픽을 수집합니다.
"""
import psutil
import time
import logging
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)

# 이전 네트워크 카운터 저장 (속도 계산용)
_prev_net_counters: Optional[Any] = None
_prev_net_time: Optional[float] = None


def bytes_to_mb(bytes_value: float) -> float:
    """바이트를 MB로 변환"""
    return round(bytes_value / (1024 ** 2), 2)


def bytes_to_kb(bytes_value: float) -> float:
    """바이트를 KB로 변환"""
    return round(bytes_value / 1024, 2)


def get_network_info() -> Dict[str, Any]:
    """네트워크 관련 모든 정보를 수집하여 반환"""
    global _prev_net_counters, _prev_net_time

    try:
        # 전체 네트워크 I/O
        current_net = psutil.net_io_counters()
        current_time = time.time()

        upload_speed = 0.0
        download_speed = 0.0

        if _prev_net_counters and _prev_net_time:
            time_diff = current_time - _prev_net_time
            if time_diff > 0:
                upload_speed = bytes_to_kb((current_net.bytes_sent - _prev_net_counters.bytes_sent) / time_diff)
                download_speed = bytes_to_kb((current_net.bytes_recv - _prev_net_counters.bytes_recv) / time_diff)

        _prev_net_counters = current_net
        _prev_net_time = current_time

        # 인터페이스별 정보
        interfaces: List[Dict[str, Any]] = []
        try:
            net_if_addrs = psutil.net_if_addrs()
            net_if_stats = psutil.net_if_stats()

            for iface_name, addrs in net_if_addrs.items():
                stats = net_if_stats.get(iface_name)
                if stats and stats.isup:
                    ip_addr: Optional[str] = None
                    for addr in addrs:
                        try:
                            if addr.family.name == 'AF_INET':
                                ip_addr = addr.address
                                break
                        except (AttributeError, KeyError):
                            continue

                    interfaces.append({
                        'name': iface_name,
                        'ip': ip_addr,
                        'speed': stats.speed,
                        'is_up': stats.isup
                    })
        except Exception as e:
            logger.debug(f"Error collecting interface details: {e}")

        return {
            'total': {
                'bytes_sent': bytes_to_mb(current_net.bytes_sent),
                'bytes_recv': bytes_to_mb(current_net.bytes_recv),
                'packets_sent': current_net.packets_sent,
                'packets_recv': current_net.packets_recv,
                'upload_speed_kb': max(0, upload_speed),
                'download_speed_kb': max(0, download_speed)
            },
            'interfaces': interfaces
        }
    except Exception as e:
        logger.error(f"Error getting network info: {e}", exc_info=True)
        return {'error': str(e)}
