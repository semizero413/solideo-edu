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
from datetime import datetime
from collections import deque

from monitor.cpu_monitor import get_cpu_info
from monitor.memory_monitor import get_memory_info
from monitor.disk_monitor import get_disk_info
from monitor.network_monitor import get_network_info
from monitor.gpu_monitor import get_gpu_info

app = Flask(__name__)
app.config['SECRET_KEY'] = 'system-monitor-secret-2024'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# 데이터 기록 관련 변수
recording = False
recorded_data = []
recording_start_time = None
RECORDING_DURATION = 300  # 5분 = 300초

# 최근 60초 데이터 저장 (실시간 차트용)
history_length = 60
cpu_history = deque(maxlen=history_length)
memory_history = deque(maxlen=history_length)
disk_read_history = deque(maxlen=history_length)
disk_write_history = deque(maxlen=history_length)
net_upload_history = deque(maxlen=history_length)
net_download_history = deque(maxlen=history_length)
gpu_load_history = deque(maxlen=history_length)
gpu_temp_history = deque(maxlen=history_length)
timestamps = deque(maxlen=history_length)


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


def background_monitor():
    """백그라운드에서 시스템 정보를 수집하고 전송"""
    global recording, recorded_data, recording_start_time
    
    while True:
        try:
            data = get_all_system_info()
            
            # 히스토리에 데이터 추가
            timestamps.append(datetime.now().strftime('%H:%M:%S'))
            cpu_history.append(data['cpu'].get('percent', 0))
            memory_history.append(data['memory'].get('virtual', {}).get('percent', 0))
            disk_read_history.append(data['disk'].get('io', {}).get('read_speed_mb', 0))
            disk_write_history.append(data['disk'].get('io', {}).get('write_speed_mb', 0))
            net_upload_history.append(data['network'].get('total', {}).get('upload_speed_kb', 0))
            net_download_history.append(data['network'].get('total', {}).get('download_speed_kb', 0))
            
            # GPU 데이터
            gpus = data['gpu'].get('gpus', [])
            if gpus:
                gpu_load_history.append(gpus[0].get('load', 0))
                gpu_temp_history.append(gpus[0].get('temperature', 0) or 0)
            else:
                gpu_load_history.append(0)
                gpu_temp_history.append(0)
            
            # 히스토리 데이터 추가
            data['history'] = {
                'timestamps': list(timestamps),
                'cpu': list(cpu_history),
                'memory': list(memory_history),
                'disk_read': list(disk_read_history),
                'disk_write': list(disk_write_history),
                'net_upload': list(net_upload_history),
                'net_download': list(net_download_history),
                'gpu_load': list(gpu_load_history),
                'gpu_temp': list(gpu_temp_history)
            }
            
            # 기록 중인 경우 데이터 저장
            if recording:
                recorded_data.append(data)
                elapsed = time.time() - recording_start_time
                data['recording'] = {
                    'active': True,
                    'elapsed': int(elapsed),
                    'remaining': max(0, RECORDING_DURATION - int(elapsed))
                }
                
                # 5분 경과 시 자동 중지
                if elapsed >= RECORDING_DURATION:
                    recording = False
                    generate_pdf_report()
                    data['recording']['completed'] = True
            else:
                data['recording'] = {'active': False}
            
            # WebSocket으로 데이터 전송
            socketio.emit('system_data', data)
            
        except Exception as e:
            print(f"Error in background monitor: {e}")
        
        time.sleep(1)  # 1초마다 업데이트


def generate_pdf_report():
    """PDF 리포트 생성"""
    global recorded_data
    
    if not recorded_data:
        return None
    
    try:
        report_time = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_filename = f'system_report_{report_time}.html'
        report_path = os.path.join(os.path.dirname(__file__), 'reports', report_filename)
        
        # HTML 리포트 생성
        html_content = generate_html_report(recorded_data)
        
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        print(f"Report generated: {report_path}")
        return report_path
        
    except Exception as e:
        print(f"Error generating report: {e}")
        return None


def generate_html_report(data):
    """HTML 형식의 리포트 생성"""
    if not data:
        return "<html><body><h1>No data available</h1></body></html>"
    
    start_time = data[0]['timestamp']
    end_time = data[-1]['timestamp']
    
    # 평균 계산
    avg_cpu = sum(d['cpu'].get('percent', 0) for d in data) / len(data)
    max_cpu = max(d['cpu'].get('percent', 0) for d in data)
    min_cpu = min(d['cpu'].get('percent', 0) for d in data)
    
    avg_memory = sum(d['memory'].get('virtual', {}).get('percent', 0) for d in data) / len(data)
    max_memory = max(d['memory'].get('virtual', {}).get('percent', 0) for d in data)
    
    avg_net_up = sum(d['network'].get('total', {}).get('upload_speed_kb', 0) for d in data) / len(data)
    avg_net_down = sum(d['network'].get('total', {}).get('download_speed_kb', 0) for d in data) / len(data)
    
    # GPU 데이터
    gpu_data = [d['gpu'].get('gpus', [{}])[0] for d in data if d['gpu'].get('gpus')]
    avg_gpu_load = sum(g.get('load', 0) for g in gpu_data) / len(gpu_data) if gpu_data else 0
    avg_gpu_temp = sum(g.get('temperature', 0) or 0 for g in gpu_data) / len(gpu_data) if gpu_data else 0
    
    # 차트 데이터 준비 (매 10초마다 샘플링하여 30개 데이터 포인트)
    sample_interval = max(1, len(data) // 30)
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
def start_recording():
    """5분 기록 시작"""
    global recording, recorded_data, recording_start_time
    
    if recording:
        return jsonify({'error': 'Recording already in progress'}), 400
    
    recording = True
    recorded_data = []
    recording_start_time = time.time()
    
    return jsonify({'status': 'recording_started', 'duration': RECORDING_DURATION})


@app.route('/api/stop-recording', methods=['POST'])
def stop_recording():
    """기록 중지 및 리포트 생성"""
    global recording
    
    if not recording:
        return jsonify({'error': 'No recording in progress'}), 400
    
    recording = False
    report_path = generate_pdf_report()
    
    if report_path:
        return jsonify({'status': 'completed', 'report': os.path.basename(report_path)})
    else:
        return jsonify({'error': 'Failed to generate report'}), 500


@app.route('/api/reports')
def list_reports():
    """생성된 리포트 목록"""
    reports_dir = os.path.join(os.path.dirname(__file__), 'reports')
    reports = []
    
    if os.path.exists(reports_dir):
        for filename in os.listdir(reports_dir):
            if filename.endswith('.html'):
                filepath = os.path.join(reports_dir, filename)
                reports.append({
                    'filename': filename,
                    'created': datetime.fromtimestamp(os.path.getctime(filepath)).strftime('%Y-%m-%d %H:%M:%S')
                })
    
    return jsonify(sorted(reports, key=lambda x: x['created'], reverse=True))


@app.route('/api/download/<filename>')
def download_report(filename):
    """리포트 다운로드"""
    reports_dir = os.path.join(os.path.dirname(__file__), 'reports')
    filepath = os.path.join(reports_dir, filename)
    
    if os.path.exists(filepath):
        return send_file(filepath, as_attachment=True)
    else:
        return jsonify({'error': 'Report not found'}), 404


@socketio.on('connect')
def handle_connect():
    """클라이언트 연결 처리"""
    print('Client connected')
    emit('connected', {'status': 'connected'})


@socketio.on('disconnect')
def handle_disconnect():
    """클라이언트 연결 해제 처리"""
    print('Client disconnected')


if __name__ == '__main__':
    # 백그라운드 모니터링 스레드 시작
    monitor_thread = threading.Thread(target=background_monitor, daemon=True)
    monitor_thread.start()
    
    print("=" * 50)
    print("  System Resource Monitor")
    print("  Open http://localhost:5000 in your browser")
    print("=" * 50)
    
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
