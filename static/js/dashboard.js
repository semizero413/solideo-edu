/**
 * System Resource Monitor - Dashboard JavaScript
 * 실시간 데이터 수신 및 차트 업데이트
 */

// Socket.IO 연결
const socket = io();

// 차트 객체 저장
let cpuChart, memoryDonut, diskChart, networkChart, gpuChart;

// DOM 요소
const elements = {
    connectionStatus: document.getElementById('connectionStatus'),
    startRecordBtn: document.getElementById('startRecordBtn'),
    stopRecordBtn: document.getElementById('stopRecordBtn'),
    recordingTimer: document.getElementById('recordingTimer'),
    timerText: document.getElementById('timerText'),
    lastUpdate: document.getElementById('lastUpdate'),

    // CPU
    cpuPercent: document.getElementById('cpuPercent'),
    cpuGauge: document.getElementById('cpuGauge'),
    cpuGaugeValue: document.getElementById('cpuGaugeValue'),
    cpuFreq: document.getElementById('cpuFreq'),
    cpuCores: document.getElementById('cpuCores'),
    cpuTemp: document.getElementById('cpuTemp'),

    // Memory
    memPercent: document.getElementById('memPercent'),
    memUsed: document.getElementById('memUsed'),
    ramInfo: document.getElementById('ramInfo'),
    ramBar: document.getElementById('ramBar'),
    swapInfo: document.getElementById('swapInfo'),
    swapBar: document.getElementById('swapBar'),

    // Disk
    diskRead: document.getElementById('diskRead'),
    diskWrite: document.getElementById('diskWrite'),
    diskPartitions: document.getElementById('diskPartitions'),

    // Network
    netUpload: document.getElementById('netUpload'),
    netDownload: document.getElementById('netDownload'),
    totalSent: document.getElementById('totalSent'),
    totalRecv: document.getElementById('totalRecv'),

    // GPU
    gpuName: document.getElementById('gpuName'),
    gpuLoad: document.getElementById('gpuLoad'),
    gpuMem: document.getElementById('gpuMem'),
    gpuTemp: document.getElementById('gpuTemp'),
    gpuLoadBar: document.getElementById('gpuLoadBar'),
    gpuMemBar: document.getElementById('gpuMemBar'),
    gpuTempIndicator: document.getElementById('gpuTempIndicator'),

    // Reports
    reportsList: document.getElementById('reportsList'),
    refreshReports: document.getElementById('refreshReports')
};

// Chart.js 기본 설정
Chart.defaults.color = '#a1a1aa';
Chart.defaults.borderColor = 'rgba(255, 255, 255, 0.08)';
Chart.defaults.font.family = "'Inter', sans-serif";

// 차트 초기화
function initCharts() {
    // CPU Line Chart
    const cpuCtx = document.getElementById('cpuChart').getContext('2d');
    cpuChart = new Chart(cpuCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [{
                label: 'CPU %',
                data: [],
                borderColor: '#60a5fa',
                backgroundColor: 'rgba(96, 165, 250, 0.1)',
                fill: true,
                tension: 0.4,
                borderWidth: 2,
                pointRadius: 0
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { display: false },
                y: { min: 0, max: 100, ticks: { stepSize: 25 } }
            },
            animation: { duration: 0 }
        }
    });

    // Memory Donut Chart
    const memCtx = document.getElementById('memoryDonut').getContext('2d');
    memoryDonut = new Chart(memCtx, {
        type: 'doughnut',
        data: {
            labels: ['사용 중', '여유'],
            datasets: [{
                data: [0, 100],
                backgroundColor: ['#a78bfa', 'rgba(255, 255, 255, 0.1)'],
                borderWidth: 0,
                cutout: '75%'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            animation: { duration: 300 }
        }
    });

    // Disk I/O Chart
    const diskCtx = document.getElementById('diskChart').getContext('2d');
    diskChart = new Chart(diskCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                {
                    label: '읽기 MB/s',
                    data: [],
                    borderColor: '#34d399',
                    backgroundColor: 'rgba(52, 211, 153, 0.1)',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2,
                    pointRadius: 0
                },
                {
                    label: '쓰기 MB/s',
                    data: [],
                    borderColor: '#fbbf24',
                    backgroundColor: 'rgba(251, 191, 36, 0.1)',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2,
                    pointRadius: 0
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    display: true,
                    position: 'top',
                    labels: { boxWidth: 12, padding: 8 }
                }
            },
            scales: {
                x: { display: false },
                y: { min: 0 }
            },
            animation: { duration: 0 }
        }
    });

    // Network Chart
    const netCtx = document.getElementById('networkChart').getContext('2d');
    networkChart = new Chart(netCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                {
                    label: '업로드 KB/s',
                    data: [],
                    borderColor: '#22d3ee',
                    backgroundColor: 'rgba(34, 211, 238, 0.1)',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2,
                    pointRadius: 0
                },
                {
                    label: '다운로드 KB/s',
                    data: [],
                    borderColor: '#f472b6',
                    backgroundColor: 'rgba(244, 114, 182, 0.1)',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2,
                    pointRadius: 0
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    display: true,
                    position: 'top',
                    labels: { boxWidth: 12, padding: 8 }
                }
            },
            scales: {
                x: { display: false },
                y: { min: 0 }
            },
            animation: { duration: 0 }
        }
    });

    // GPU Chart
    const gpuCtx = document.getElementById('gpuChart').getContext('2d');
    gpuChart = new Chart(gpuCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                {
                    label: 'GPU %',
                    data: [],
                    borderColor: '#f472b6',
                    backgroundColor: 'rgba(244, 114, 182, 0.1)',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2,
                    pointRadius: 0
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { display: false },
                y: { min: 0, max: 100 }
            },
            animation: { duration: 0 }
        }
    });
}

// 데이터 업데이트
function updateDashboard(data) {
    // 타임스탬프 업데이트
    elements.lastUpdate.textContent = `마지막 업데이트: ${data.timestamp}`;

    // CPU 업데이트
    if (data.cpu) {
        const cpuPercent = data.cpu.percent || 0;
        elements.cpuPercent.textContent = `${cpuPercent.toFixed(1)}%`;
        elements.cpuGaugeValue.textContent = `${cpuPercent.toFixed(0)}%`;
        elements.cpuGauge.style.background = `conic-gradient(#60a5fa ${cpuPercent * 3.6}deg, rgba(255,255,255,0.1) ${cpuPercent * 3.6}deg)`;
        elements.cpuFreq.textContent = `${data.cpu.frequency_current || 0} MHz`;
        elements.cpuCores.textContent = `${data.cpu.cores_physical || 0}C / ${data.cpu.cores_logical || 0}T`;
        elements.cpuTemp.textContent = data.cpu.temperature ? `${data.cpu.temperature}°C` : 'N/A';
    }

    // Memory 업데이트
    if (data.memory && data.memory.virtual) {
        const vm = data.memory.virtual;
        const swap = data.memory.swap || {};

        elements.memPercent.textContent = `${vm.percent}%`;
        elements.memUsed.textContent = `${vm.used} GB`;
        elements.ramInfo.textContent = `${vm.used} / ${vm.total} GB`;
        elements.ramBar.style.width = `${vm.percent}%`;

        elements.swapInfo.textContent = `${swap.used || 0} / ${swap.total || 0} GB`;
        elements.swapBar.style.width = `${swap.percent || 0}%`;

        // Donut 차트 업데이트
        memoryDonut.data.datasets[0].data = [vm.percent, 100 - vm.percent];
        memoryDonut.update('none');
    }

    // Disk 업데이트
    if (data.disk) {
        const io = data.disk.io || {};
        elements.diskRead.textContent = `${(io.read_speed_mb || 0).toFixed(2)} MB/s`;
        elements.diskWrite.textContent = `${(io.write_speed_mb || 0).toFixed(2)} MB/s`;

        // 파티션 업데이트
        if (data.disk.partitions) {
            let partitionsHtml = '';
            data.disk.partitions.forEach(p => {
                partitionsHtml += `
                    <div class="partition-item">
                        <div class="partition-header">
                            <span class="partition-name">${p.mountpoint}</span>
                            <span class="partition-size">${p.used} / ${p.total} GB</span>
                        </div>
                        <div class="partition-bar">
                            <div class="partition-bar-fill" style="width: ${p.percent}%"></div>
                        </div>
                    </div>
                `;
            });
            elements.diskPartitions.innerHTML = partitionsHtml;
        }
    }

    // Network 업데이트
    if (data.network && data.network.total) {
        const net = data.network.total;
        elements.netUpload.textContent = `${(net.upload_speed_kb || 0).toFixed(1)} KB/s`;
        elements.netDownload.textContent = `${(net.download_speed_kb || 0).toFixed(1)} KB/s`;
        elements.totalSent.textContent = `${net.bytes_sent || 0} MB`;
        elements.totalRecv.textContent = `${net.bytes_recv || 0} MB`;
    }

    // GPU 업데이트
    if (data.gpu && data.gpu.gpus && data.gpu.gpus.length > 0) {
        const gpu = data.gpu.gpus[0];
        elements.gpuName.textContent = gpu.name ? gpu.name.substring(0, 25) : 'N/A';
        elements.gpuLoad.textContent = `${gpu.load || 0}%`;
        elements.gpuMem.textContent = `${gpu.memory_percent || 0}%`;
        elements.gpuLoadBar.style.width = `${gpu.load || 0}%`;
        elements.gpuMemBar.style.width = `${gpu.memory_percent || 0}%`;

        if (gpu.temperature !== null && gpu.temperature !== undefined) {
            elements.gpuTemp.textContent = `${gpu.temperature}°C`;
            elements.gpuTempIndicator.className = 'temp-indicator';
            if (gpu.temperature > 80) {
                elements.gpuTempIndicator.classList.add('hot');
            } else if (gpu.temperature > 60) {
                elements.gpuTempIndicator.classList.add('warm');
            }
        } else {
            elements.gpuTemp.textContent = 'N/A';
        }
    }

    // 차트 히스토리 업데이트
    if (data.history) {
        const h = data.history;

        // CPU Chart
        cpuChart.data.labels = h.timestamps;
        cpuChart.data.datasets[0].data = h.cpu;
        cpuChart.update('none');

        // Disk Chart
        diskChart.data.labels = h.timestamps;
        diskChart.data.datasets[0].data = h.disk_read;
        diskChart.data.datasets[1].data = h.disk_write;
        diskChart.update('none');

        // Network Chart
        networkChart.data.labels = h.timestamps;
        networkChart.data.datasets[0].data = h.net_upload;
        networkChart.data.datasets[1].data = h.net_download;
        networkChart.update('none');

        // GPU Chart
        gpuChart.data.labels = h.timestamps;
        gpuChart.data.datasets[0].data = h.gpu_load;
        gpuChart.update('none');
    }

    // 기록 상태 업데이트
    if (data.recording) {
        if (data.recording.active) {
            elements.startRecordBtn.classList.add('hidden');
            elements.stopRecordBtn.classList.remove('hidden');
            elements.recordingTimer.classList.remove('hidden');

            const remaining = data.recording.remaining || 0;
            const minutes = Math.floor(remaining / 60);
            const seconds = remaining % 60;
            elements.timerText.textContent = `${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
        } else {
            elements.startRecordBtn.classList.remove('hidden');
            elements.stopRecordBtn.classList.add('hidden');
            elements.recordingTimer.classList.add('hidden');
        }

        if (data.recording.completed) {
            loadReports();
            alert('✅ 5분 기록이 완료되었습니다! 리포트가 생성되었습니다.');
        }
    }
}

// 리포트 목록 로드
async function loadReports() {
    try {
        const response = await fetch('/api/reports');
        const reports = await response.json();

        if (reports.length === 0) {
            elements.reportsList.innerHTML = `
                <div class="empty-state">
                    <span class="empty-icon">📋</span>
                    <p>생성된 리포트가 없습니다</p>
                    <p class="empty-hint">5분 기록을 시작하여 리포트를 생성하세요</p>
                </div>
            `;
        } else {
            let html = '';
            reports.forEach(report => {
                html += `
                    <div class="report-item">
                        <div class="report-info">
                            <span class="report-name">${report.filename}</span>
                            <span class="report-date">${report.created}</span>
                        </div>
                        <div class="report-actions">
                            <a href="/api/download/${report.filename}" class="report-btn" target="_blank">📥 다운로드</a>
                        </div>
                    </div>
                `;
            });
            elements.reportsList.innerHTML = html;
        }
    } catch (error) {
        console.error('Failed to load reports:', error);
    }
}

// 기록 시작
async function startRecording() {
    try {
        const response = await fetch('/api/start-recording', { method: 'POST' });
        const result = await response.json();

        if (result.status === 'recording_started') {
            console.log('Recording started');
        } else {
            alert('기록 시작 실패: ' + (result.error || 'Unknown error'));
        }
    } catch (error) {
        console.error('Failed to start recording:', error);
        alert('기록 시작 중 오류가 발생했습니다.');
    }
}

// 기록 중지
async function stopRecording() {
    try {
        const response = await fetch('/api/stop-recording', { method: 'POST' });
        const result = await response.json();

        if (result.status === 'completed') {
            alert('✅ 기록이 완료되었습니다! 리포트: ' + result.report);
            loadReports();
        } else {
            alert('기록 중지 실패: ' + (result.error || 'Unknown error'));
        }
    } catch (error) {
        console.error('Failed to stop recording:', error);
        alert('기록 중지 중 오류가 발생했습니다.');
    }
}

// Socket 이벤트 핸들러
socket.on('connect', () => {
    console.log('Connected to server');
    elements.connectionStatus.classList.remove('disconnected');
    elements.connectionStatus.innerHTML = '<span class="status-dot"></span>연결됨';
});

socket.on('disconnect', () => {
    console.log('Disconnected from server');
    elements.connectionStatus.classList.add('disconnected');
    elements.connectionStatus.innerHTML = '<span class="status-dot"></span>연결 끊김';
});

socket.on('system_data', (data) => {
    updateDashboard(data);
});

// 이벤트 리스너 등록
elements.startRecordBtn.addEventListener('click', startRecording);
elements.stopRecordBtn.addEventListener('click', stopRecording);
elements.refreshReports.addEventListener('click', loadReports);

// 초기화
document.addEventListener('DOMContentLoaded', () => {
    initCharts();
    loadReports();
});
