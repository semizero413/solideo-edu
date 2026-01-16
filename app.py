"""
시스템 리소스 모니터링 시스템 - Flask 메인 서버
실시간 시스템 리소스 모니터링 및 PDF 리포트 생성
"""
from flask import Flask, render_template, jsonify, send_file, request
from flask_socketio import SocketIO, emit
import threading
import time
import json
import os
import logging
from datetime import datetime
from collections import deque
from pathlib import Path
from typing import Dict, List, Any, Optional

from monitor.cpu_monitor import get_cpu_info
from monitor.memory_monitor import get_memory_info
from monitor.disk_monitor import get_disk_info
from monitor.network_monitor import get_network_info
from monitor.gpu_monitor import get_gpu_info

# 로깅 설정
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
# 환경변수에서 SECRET_KEY 읽기 (기본값: dev-key)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-key-change-in-production')

# CORS 설정 제한 (환경변수로 설정 가능)
allowed_origins = os.getenv('CORS_ORIGINS', 'localhost:5000,localhost:3000').split(',')
socketio = SocketIO(app, cors_allowed_origins=allowed_origins, async_mode='threading')

# 설정값
RECORDING_DURATION = int(os.getenv('RECORDING_DURATION', 300))  # 5분 = 300초
HISTORY_LENGTH = int(os.getenv('HISTORY_LENGTH', 60))
MAX_RECORDED_ITEMS = int(os.getenv('MAX_RECORDED_ITEMS', 500))


class MonitorData:
    """Thread-safe 모니터링 데이터 관리 클래스"""
    def __init__(self, history_length: int = 60):
        self.lock = threading.RLock()
        self.recording = False
        self.recorded_data: List[Dict[str, Any]] = []
        self.recording_start_time: Optional[float] = None

        # 히스토리 데이터 (60초)
        self.history_length = history_length
        self.cpu_history = deque(maxlen=history_length)
        self.memory_history = deque(maxlen=history_length)
        self.disk_read_history = deque(maxlen=history_length)
        self.disk_write_history = deque(maxlen=history_length)
        self.net_upload_history = deque(maxlen=history_length)
        self.net_download_history = deque(maxlen=history_length)
        self.gpu_load_history = deque(maxlen=history_length)
        self.gpu_temp_history = deque(maxlen=history_length)
        self.timestamps = deque(maxlen=history_length)

    def start_recording(self) -> bool:
        """기록 시작"""
        with self.lock:
            if self.recording:
                return False
            self.recording = True
            self.recorded_data = []
            self.recording_start_time = time.time()
            return True

    def stop_recording(self) -> bool:
        """기록 중지"""
        with self.lock:
            if not self.recording:
                return False
            self.recording = False
            return True

    def add_data(self, data: Dict[str, Any]) -> None:
        """기록 중인 경우 데이터 추가"""
        with self.lock:
            if self.recording and len(self.recorded_data) < MAX_RECORDED_ITEMS:
                self.recorded_data.append(data)
            elif self.recording and len(self.recorded_data) >= MAX_RECORDED_ITEMS:
                logger.warning("Recording buffer exceeded, stopping recording")
                self.recording = False

    def get_recorded_data(self) -> List[Dict[str, Any]]:
        """기록된 데이터 반환"""
        with self.lock:
            return list(self.recorded_data)

    def clear_recorded_data(self) -> None:
        """기록된 데이터 초기화"""
        with self.lock:
            self.recorded_data = []

    def add_history(self, timestamp: str, cpu: float, memory: float, disk_read: float,
                   disk_write: float, net_upload: float, net_download: float,
                   gpu_load: float, gpu_temp: float) -> None:
        """히스토리 데이터 추가"""
        with self.lock:
            self.timestamps.append(timestamp)
            self.cpu_history.append(cpu)
            self.memory_history.append(memory)
            self.disk_read_history.append(disk_read)
            self.disk_write_history.append(disk_write)
            self.net_upload_history.append(net_upload)
            self.net_download_history.append(net_download)
            self.gpu_load_history.append(gpu_load)
            self.gpu_temp_history.append(gpu_temp)

    def get_history(self) -> Dict[str, List]:
        """히스토리 데이터 반환"""
        with self.lock:
            return {
                'timestamps': list(self.timestamps),
                'cpu': list(self.cpu_history),
                'memory': list(self.memory_history),
                'disk_read': list(self.disk_read_history),
                'disk_write': list(self.disk_write_history),
                'net_upload': list(self.net_upload_history),
                'net_download': list(self.net_download_history),
                'gpu_load': list(self.gpu_load_history),
                'gpu_temp': list(self.gpu_temp_history)
            }


monitor_data = MonitorData(history_length=HISTORY_LENGTH)


def get_all_system_info():
    """모든 시스템 정보를 수집"""
    return {
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'cpu': get_cpu_info(),
        'memory': get_memory_info(),
        'disk': get_disk_info(),
        'network': get_network_info(),
        'gpu': get_gpu_info()
    }


def background_monitor() -> None:
    """백그라운드에서 시스템 정보를 수집하고 전송"""
    logger.info("Background monitor started")

    while True:
        try:
            data = get_all_system_info()

            # 히스토리에 데이터 추가
            timestamp = datetime.now().strftime('%H:%M:%S')
            cpu_percent = data['cpu'].get('percent', 0)
            memory_percent = data['memory'].get('virtual', {}).get('percent', 0)
            disk_read = data['disk'].get('io', {}).get('read_speed_mb', 0)
            disk_write = data['disk'].get('io', {}).get('write_speed_mb', 0)
            net_upload = data['network'].get('total', {}).get('upload_speed_kb', 0)
            net_download = data['network'].get('total', {}).get('download_speed_kb', 0)

            # GPU 데이터
            gpus = data['gpu'].get('gpus', [])
            gpu_load = gpus[0].get('load', 0) if gpus else 0
            gpu_temp = (gpus[0].get('temperature', 0) or 0) if gpus else 0

            # 히스토리 추가
            monitor_data.add_history(timestamp, cpu_percent, memory_percent, disk_read,
                                     disk_write, net_upload, net_download, gpu_load, gpu_temp)

            # 히스토리 데이터 조회
            history = monitor_data.get_history()
            data['history'] = history

            # 기록 중인 경우 데이터 저장
            monitor_data.add_data(data)

            if monitor_data.recording:
                elapsed = time.time() - (monitor_data.recording_start_time or time.time())
                data['recording'] = {
                    'active': True,
                    'elapsed': int(elapsed),
                    'remaining': max(0, RECORDING_DURATION - int(elapsed))
                }

                # RECORDING_DURATION 경과 시 자동 중지
                if elapsed >= RECORDING_DURATION:
                    monitor_data.stop_recording()
                    generate_pdf_report()
                    data['recording']['completed'] = True
            else:
                data['recording'] = {'active': False}

            # WebSocket으로 데이터 전송
            try:
                socketio.emit('system_data', data)
            except Exception as e:
                logger.error(f"Error emitting socket data: {e}", exc_info=True)

        except Exception as e:
            logger.error(f"Error in background monitor: {e}", exc_info=True)

        time.sleep(1)  # 1초마다 업데이트


def generate_pdf_report() -> Optional[str]:
    """HTML 리포트 생성"""
    recorded_data = monitor_data.get_recorded_data()

    if not recorded_data:
        logger.warning("No recorded data available for report generation")
        return None

    try:
        report_time = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_filename = f'system_report_{report_time}.html'
        reports_dir = Path(__file__).parent / 'reports'
        reports_dir.mkdir(parents=True, exist_ok=True)
        report_path = reports_dir / report_filename

        # HTML 리포트 생성
        html_content = generate_html_report(recorded_data)

        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        logger.info(f"Report generated: {report_path}")
        monitor_data.clear_recorded_data()
        return str(report_path)

    except Exception as e:
        logger.error(f"Error generating report: {e}", exc_info=True)
        return None


def generate_html_report(data: List[Dict[str, Any]]) -> str:
    """HTML 형식의 리포트 생성 - 한 번의 순회로 모든 통계 계산"""
    if not data:
        return "<html><body><h1>No data available</h1></body></html>"

    start_time = data[0]['timestamp']
    end_time = data[-1]['timestamp']
    data_len = len(data)

    # 한 번의 순회로 모든 통계 계산 (성능 개선)
    stats = {
        'cpu': {'sum': 0, 'min': float('inf'), 'max': float('-inf'), 'values': []},
        'memory': {'sum': 0, 'min': float('inf'), 'max': float('-inf'), 'values': []},
        'net_up': {'sum': 0, 'values': []},
        'net_down': {'sum': 0, 'values': []},
        'gpu_load': {'sum': 0, 'count': 0, 'values': []},
        'gpu_temp': {'sum': 0, 'count': 0, 'values': []},
    }

    for d in data:
        # CPU 통계
        cpu_val = d['cpu'].get('percent', 0)
        stats['cpu']['sum'] += cpu_val
        stats['cpu']['min'] = min(stats['cpu']['min'], cpu_val)
        stats['cpu']['max'] = max(stats['cpu']['max'], cpu_val)
        stats['cpu']['values'].append(cpu_val)

        # 메모리 통계
        mem_val = d['memory'].get('virtual', {}).get('percent', 0)
        stats['memory']['sum'] += mem_val
        stats['memory']['min'] = min(stats['memory']['min'], mem_val)
        stats['memory']['max'] = max(stats['memory']['max'], mem_val)
        stats['memory']['values'].append(mem_val)

        # 네트워크 통계
        net_up = d['network'].get('total', {}).get('upload_speed_kb', 0)
        net_down = d['network'].get('total', {}).get('download_speed_kb', 0)
        stats['net_up']['sum'] += net_up
        stats['net_down']['sum'] += net_down
        stats['net_up']['values'].append(net_up)
        stats['net_down']['values'].append(net_down)

        # GPU 통계
        gpus = d['gpu'].get('gpus', [])
        if gpus:
            gpu_load = gpus[0].get('load', 0)
            gpu_temp = gpus[0].get('temperature', 0) or 0
            stats['gpu_load']['sum'] += gpu_load
            stats['gpu_temp']['sum'] += gpu_temp
            stats['gpu_load']['count'] += 1
            stats['gpu_temp']['count'] += 1
            stats['gpu_load']['values'].append(gpu_load)
            stats['gpu_temp']['values'].append(gpu_temp)

    # 최종 통계 계산
    avg_cpu = stats['cpu']['sum'] / data_len
    max_cpu = stats['cpu']['max'] if stats['cpu']['max'] != float('-inf') else 0
    min_cpu = stats['cpu']['min'] if stats['cpu']['min'] != float('inf') else 0

    avg_memory = stats['memory']['sum'] / data_len
    max_memory = stats['memory']['max'] if stats['memory']['max'] != float('-inf') else 0

    avg_net_up = stats['net_up']['sum'] / data_len
    avg_net_down = stats['net_down']['sum'] / data_len

    avg_gpu_load = (stats['gpu_load']['sum'] / stats['gpu_load']['count']) if stats['gpu_load']['count'] > 0 else 0
    avg_gpu_temp = (stats['gpu_temp']['sum'] / stats['gpu_temp']['count']) if stats['gpu_temp']['count'] > 0 else 0

    # 차트 데이터 준비 (매 10초마다 샘플링하여 30개 데이터 포인트)
    sample_interval = max(1, data_len // 30)
    sampled_data = data[::sample_interval]
    
    chart_labels = [d['timestamp'].split(' ')[1] for d in sampled_data]
    chart_cpu = [d['cpu'].get('percent', 0) for d in sampled_data]
    chart_memory = [d['memory'].get('virtual', {}).get('percent', 0) for d in sampled_data]
    chart_net_up = [d['network'].get('total', {}).get('upload_speed_kb', 0) for d in sampled_data]
    chart_net_down = [d['network'].get('total', {}).get('download_speed_kb', 0) for d in sampled_data]
    chart_gpu = [d['gpu'].get('gpus', [{}])[0].get('load', 0) for d in sampled_data]
    
    html = f'''<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <title>시스템 리소스 모니터링 리포트</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
            color: #e4e4e7;
            padding: 40px;
            min-height: 100vh;
        }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        .header {{
            text-align: center;
            margin-bottom: 40px;
            padding: 30px;
            background: rgba(255,255,255,0.05);
            border-radius: 20px;
            border: 1px solid rgba(255,255,255,0.1);
        }}
        h1 {{ 
            font-size: 2.5rem;
            background: linear-gradient(90deg, #60a5fa, #a78bfa);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 15px;
        }}
        .time-info {{ color: #a1a1aa; font-size: 1.1rem; }}
        .summary-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 40px;
        }}
        .summary-card {{
            background: rgba(255,255,255,0.05);
            border-radius: 16px;
            padding: 25px;
            border: 1px solid rgba(255,255,255,0.1);
        }}
        .summary-card h3 {{
            color: #60a5fa;
            margin-bottom: 15px;
            font-size: 1.1rem;
        }}
        .stat-row {{
            display: flex;
            justify-content: space-between;
            margin: 10px 0;
            padding: 8px 0;
            border-bottom: 1px solid rgba(255,255,255,0.05);
        }}
        .stat-label {{ color: #a1a1aa; }}
        .stat-value {{ font-weight: 600; color: #f4f4f5; }}
        .chart-section {{
            background: rgba(255,255,255,0.05);
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 30px;
            border: 1px solid rgba(255,255,255,0.1);
        }}
        .chart-section h2 {{
            color: #e4e4e7;
            margin-bottom: 25px;
            font-size: 1.4rem;
        }}
        .chart-container {{ height: 300px; }}
        .footer {{
            text-align: center;
            margin-top: 40px;
            color: #71717a;
            padding: 20px;
        }}
        @media print {{
            body {{ background: white; color: black; }}
            .summary-card, .chart-section {{ border: 1px solid #ddd; }}
            h1 {{ color: #1a1a2e !important; -webkit-text-fill-color: #1a1a2e !important; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 시스템 리소스 모니터링 리포트</h1>
            <p class="time-info">기록 기간: {start_time} ~ {end_time}</p>
            <p class="time-info">총 {len(data)}개의 데이터 포인트 수집</p>
        </div>
        
        <div class="summary-grid">
            <div class="summary-card">
                <h3>🖥️ CPU</h3>
                <div class="stat-row">
                    <span class="stat-label">평균 사용률</span>
                    <span class="stat-value">{avg_cpu:.1f}%</span>
                </div>
                <div class="stat-row">
                    <span class="stat-label">최대 사용률</span>
                    <span class="stat-value">{max_cpu:.1f}%</span>
                </div>
                <div class="stat-row">
                    <span class="stat-label">최소 사용률</span>
                    <span class="stat-value">{min_cpu:.1f}%</span>
                </div>
            </div>
            
            <div class="summary-card">
                <h3>💾 메모리</h3>
                <div class="stat-row">
                    <span class="stat-label">평균 사용률</span>
                    <span class="stat-value">{avg_memory:.1f}%</span>
                </div>
                <div class="stat-row">
                    <span class="stat-label">최대 사용률</span>
                    <span class="stat-value">{max_memory:.1f}%</span>
                </div>
                <div class="stat-row">
                    <span class="stat-label">총 용량</span>
                    <span class="stat-value">{data[0]['memory'].get('virtual', {}).get('total', 0)} GB</span>
                </div>
            </div>
            
            <div class="summary-card">
                <h3>🌐 네트워크</h3>
                <div class="stat-row">
                    <span class="stat-label">평균 업로드</span>
                    <span class="stat-value">{avg_net_up:.1f} KB/s</span>
                </div>
                <div class="stat-row">
                    <span class="stat-label">평균 다운로드</span>
                    <span class="stat-value">{avg_net_down:.1f} KB/s</span>
                </div>
            </div>
            
            <div class="summary-card">
                <h3>🎮 GPU</h3>
                <div class="stat-row">
                    <span class="stat-label">평균 사용률</span>
                    <span class="stat-value">{avg_gpu_load:.1f}%</span>
                </div>
                <div class="stat-row">
                    <span class="stat-label">평균 온도</span>
                    <span class="stat-value">{avg_gpu_temp:.1f}°C</span>
                </div>
            </div>
        </div>
        
        <div class="chart-section">
            <h2>📈 CPU & 메모리 사용률 추이</h2>
            <div class="chart-container">
                <canvas id="cpuMemChart"></canvas>
            </div>
        </div>
        
        <div class="chart-section">
            <h2>📡 네트워크 트래픽 추이</h2>
            <div class="chart-container">
                <canvas id="networkChart"></canvas>
            </div>
        </div>
        
        <div class="chart-section">
            <h2>🎮 GPU 사용률 추이</h2>
            <div class="chart-container">
                <canvas id="gpuChart"></canvas>
            </div>
        </div>
        
        <div class="footer">
            <p>System Resource Monitor - Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        </div>
    </div>
    
    <script>
        const chartLabels = {json.dumps(chart_labels)};
        const cpuData = {json.dumps(chart_cpu)};
        const memoryData = {json.dumps(chart_memory)};
        const netUpData = {json.dumps(chart_net_up)};
        const netDownData = {json.dumps(chart_net_down)};
        const gpuData = {json.dumps(chart_gpu)};
        
        // CPU & Memory Chart
        new Chart(document.getElementById('cpuMemChart'), {{
            type: 'line',
            data: {{
                labels: chartLabels,
                datasets: [{{
                    label: 'CPU 사용률 (%)',
                    data: cpuData,
                    borderColor: '#60a5fa',
                    backgroundColor: 'rgba(96, 165, 250, 0.1)',
                    fill: true,
                    tension: 0.4
                }}, {{
                    label: '메모리 사용률 (%)',
                    data: memoryData,
                    borderColor: '#a78bfa',
                    backgroundColor: 'rgba(167, 139, 250, 0.1)',
                    fill: true,
                    tension: 0.4
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                scales: {{
                    y: {{ min: 0, max: 100 }}
                }}
            }}
        }});
        
        // Network Chart
        new Chart(document.getElementById('networkChart'), {{
            type: 'line',
            data: {{
                labels: chartLabels,
                datasets: [{{
                    label: '업로드 (KB/s)',
                    data: netUpData,
                    borderColor: '#34d399',
                    backgroundColor: 'rgba(52, 211, 153, 0.1)',
                    fill: true,
                    tension: 0.4
                }}, {{
                    label: '다운로드 (KB/s)',
                    data: netDownData,
                    borderColor: '#fbbf24',
                    backgroundColor: 'rgba(251, 191, 36, 0.1)',
                    fill: true,
                    tension: 0.4
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false
            }}
        }});
        
        // GPU Chart
        new Chart(document.getElementById('gpuChart'), {{
            type: 'line',
            data: {{
                labels: chartLabels,
                datasets: [{{
                    label: 'GPU 사용률 (%)',
                    data: gpuData,
                    borderColor: '#f472b6',
                    backgroundColor: 'rgba(244, 114, 182, 0.1)',
                    fill: true,
                    tension: 0.4
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                scales: {{
                    y: {{ min: 0, max: 100 }}
                }}
            }}
        }});
    </script>
</body>
</html>'''
    return html


@app.route('/')
def index():
    """메인 대시보드 페이지"""
    return render_template('index.html')


@app.route('/api/start-recording', methods=['POST'])
def start_recording() -> tuple:
    """5분 기록 시작"""
    if not monitor_data.start_recording():
        logger.warning("Recording start failed - already in progress")
        return jsonify({'error': 'Recording already in progress'}), 400

    logger.info(f"Recording started - duration: {RECORDING_DURATION}s")
    return jsonify({'status': 'recording_started', 'duration': RECORDING_DURATION}), 200


@app.route('/api/stop-recording', methods=['POST'])
def stop_recording() -> tuple:
    """기록 중지 및 리포트 생성"""
    if not monitor_data.stop_recording():
        logger.warning("Stop recording failed - no recording in progress")
        return jsonify({'error': 'No recording in progress'}), 400

    report_path = generate_pdf_report()

    if report_path:
        logger.info(f"Recording stopped and report generated: {report_path}")
        return jsonify({'status': 'completed', 'report': Path(report_path).name}), 200
    else:
        logger.error("Failed to generate report after stop recording")
        return jsonify({'error': 'Failed to generate report'}), 500


@app.route('/api/reports')
def list_reports() -> tuple:
    """생성된 리포트 목록"""
    try:
        reports_dir = Path(__file__).parent / 'reports'
        reports: List[Dict[str, str]] = []

        if reports_dir.exists():
            for filepath in reports_dir.glob('*.html'):
                try:
                    reports.append({
                        'filename': filepath.name,
                        'created': datetime.fromtimestamp(filepath.stat().st_ctime).strftime('%Y-%m-%d %H:%M:%S')
                    })
                except Exception as e:
                    logger.warning(f"Error reading file {filepath}: {e}")
                    continue

        return jsonify(sorted(reports, key=lambda x: x['created'], reverse=True)), 200

    except Exception as e:
        logger.error(f"Error listing reports: {e}", exc_info=True)
        return jsonify({'error': 'Failed to list reports'}), 500


@app.route('/api/download/<filename>')
def download_report(filename: str) -> tuple:
    """리포트 다운로드 - 경로 취약점 방지"""
    try:
        # 파일명 검증 - 경로 구분자 포함 불가
        if '/' in filename or '\\' in filename or '..' in filename:
            logger.warning(f"Invalid filename attempted: {filename}")
            return jsonify({'error': 'Invalid filename'}), 400

        reports_dir = Path(__file__).parent / 'reports'
        filepath = reports_dir / filename

        # 실제 경로가 reports 디렉토리 내에 있는지 확인 (경로 조회 취약점 방지)
        try:
            filepath.resolve().relative_to(reports_dir.resolve())
        except ValueError:
            logger.warning(f"Path traversal attempt detected: {filename}")
            return jsonify({'error': 'Invalid filename'}), 400

        # 파일이 존재하고 파일인지 확인
        if filepath.exists() and filepath.is_file():
            logger.info(f"Report downloaded: {filename}")
            return send_file(filepath, as_attachment=True), 200
        else:
            logger.warning(f"Report not found: {filename}")
            return jsonify({'error': 'Report not found'}), 404

    except Exception as e:
        logger.error(f"Error downloading report {filename}: {e}", exc_info=True)
        return jsonify({'error': 'Failed to download report'}), 500


@socketio.on('connect')
def handle_connect() -> None:
    """클라이언트 연결 처리"""
    logger.info("Client connected")
    emit('connected', {'status': 'connected'})


@socketio.on('disconnect')
def handle_disconnect() -> None:
    """클라이언트 연결 해제 처리"""
    logger.info("Client disconnected")


if __name__ == '__main__':
    try:
        # 백그라운드 모니터링 스레드 시작
        monitor_thread = threading.Thread(target=background_monitor, daemon=True)
        monitor_thread.start()
        logger.info("Monitor thread started")

        host = os.getenv('HOST', '0.0.0.0')
        port = int(os.getenv('PORT', 5000))

        logger.info("=" * 60)
        logger.info("  System Resource Monitor")
        logger.info(f"  Open http://localhost:{port} in your browser")
        logger.info("=" * 60)

        socketio.run(app, host=host, port=port, debug=False, allow_unsafe_werkzeug=True)

    except Exception as e:
        logger.error(f"Error starting server: {e}", exc_info=True)
        raise
