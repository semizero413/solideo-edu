"""
메모리 모니터링 모듈
RAM 및 스왑 메모리 사용량을 수집합니다.
"""
import psutil
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)


def bytes_to_gb(bytes_value: float) -> float:
    """바이트를 GB로 변환"""
    return round(bytes_value / (1024 ** 3), 2)


def get_memory_info() -> Dict[str, Any]:
    """메모리 관련 모든 정보를 수집하여 반환"""
    try:
        # 가상 메모리 (RAM)
        virtual = psutil.virtual_memory()

        # 스왑 메모리
        swap = psutil.swap_memory()

        return {
            'virtual': {
                'total': bytes_to_gb(virtual.total),
                'available': bytes_to_gb(virtual.available),
                'used': bytes_to_gb(virtual.used),
                'percent': virtual.percent,
                'free': bytes_to_gb(virtual.free)
            },
            'swap': {
                'total': bytes_to_gb(swap.total),
                'used': bytes_to_gb(swap.used),
                'free': bytes_to_gb(swap.free),
                'percent': swap.percent
            }
        }
    except Exception as e:
        logger.error(f"Error getting memory info: {e}", exc_info=True)
        return {'error': str(e)}
