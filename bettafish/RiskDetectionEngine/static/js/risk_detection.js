/* ============================================================
   智舆哨兵 - 前端交互核心
   ============================================================ */

// ── 全局状态 ──
const state = {
    taskId: null,
    topic: '',
    polling: null,
    charts: {},
    currentText: '',
    currentDetection: null,
    currentEventReport: null,
    currentGovernance: null
};

// ── 平台配置 ──
const PLATFORMS = [
    { id: 'weibo', name: '微博', icon: '微', color: '#FF5252', keys: ['SUB', 'SSOLoginState'] },
    { id: 'douyin', name: '抖音', icon: '抖', color: '#00E5FF', keys: ['LOGIN_STATUS', 'sessionid'] },
    { id: 'bilibili', name: 'B站', icon: 'B', color: '#B388FF', keys: ['SESSDATA', 'DedeUserID'] },
    { id: 'xiaohongshu', name: '小红书', icon: '书', color: '#FF9100', keys: ['web_session'] },
    { id: 'kuaishou', name: '快手', icon: '快', color: '#FFD600', keys: ['passToken', 'userId'] },
    { id: 'zhihu', name: '知乎', icon: '知', color: '#00E676', keys: ['z_c0'] },
    { id: 'tieba', name: '贴吧', icon: '贴', color: '#607080', keys: ['BDUSS', 'STOKEN'] },
];
let _cookiePlatform = null;
let _crawlPolling = null;
const _loggedPlatforms = new Set();
const _loggedCrawlWarnings = new Set();

// ── Tab 切换 ──
document.querySelectorAll('.nav-tab').forEach(tab => {
    tab.addEventListener('click', () => {
        activateTab(tab.dataset.tab);
    });
});

function activateTab(tabName) {
    document.querySelectorAll('.nav-tab').forEach(t => {
        t.classList.toggle('active', t.dataset.tab === tabName);
    });
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
    document.getElementById(`panel-${tabName}`)?.classList.add('active');
    setTimeout(() => Object.values(state.charts).forEach(c => c?.resize()), 100);
}

// ── Toast ──
function toast(msg, type = 'info') {
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = msg;
    document.getElementById('toast-container').appendChild(el);
    setTimeout(() => el.remove(), 4000);
}

// ── API 调用封装 ──
async function api(path, opts = {}) {
    const resp = await fetch(`/api/risk${path}`, {
        headers: { 'Content-Type': 'application/json' },
        ...opts
    });
    const text = await resp.text();
    let payload;
    try {
        payload = text ? JSON.parse(text) : {};
    } catch (_) {
        payload = { code: resp.status, message: text || `HTTP ${resp.status}` };
    }
    if (!resp.ok && payload.code == null) payload.code = resp.status;
    return payload;
}

// ── 流水线步骤控制 ──
function updatePipeline(activeStep, statusText) {
    document.querySelectorAll('.pipeline-step').forEach(el => {
        const step = parseInt(el.dataset.step);
        el.classList.remove('done', 'active');
        if (step < activeStep) el.classList.add('done');
        else if (step === activeStep) el.classList.add('active');
    });
    document.getElementById('analysis-status').textContent = statusText || '';
}

// ── 启动分析 ──
async function startAnalysis() {
    const topic = document.getElementById('topic-input').value.trim();
    if (!topic) { toast('请输入舆情关键词', 'error'); return; }

    const btn = document.getElementById('btn-start');
    btn.disabled = true;
    btn.textContent = '正在初始化引擎...';
    updatePipeline(1, '正在初始化风险检测引擎...');

    try {
        // 1. 初始化引擎
        const initRes = await api('/init', { method: 'POST' });
        if (initRes.code !== 200) { toast(initRes.message, 'error'); btn.disabled = false; btn.innerHTML = '<span>启动风险分析</span><span class="btn-pulse"></span>'; updatePipeline(0, ''); return; }

        // 2. 提交分析
        const maxItems = parseInt(document.getElementById('max-items').value) || 50;
        const includeComments = document.getElementById('include-comments').value === 'true';

        const res = await api('/analyze', {
            method: 'POST',
            body: JSON.stringify({ topic, max_items: maxItems, include_comments: includeComments })
        });

        if (res.code === 200) {
            state.topic = topic;
            toast('分析任务已启动', 'success');
            updatePipeline(1, `正在检索关键词「${topic}」相关数据...`);
            setTimeout(() => {
                fetchLatestTask();
                startPolling();
            }, 1500);
        } else {
            toast(res.message, 'error');
        }
    } catch (e) {
        toast('请求失败: ' + e.message, 'error');
    }
    btn.disabled = false;
    btn.innerHTML = '<span>启动风险分析</span><span class="btn-pulse"></span>';
}

// ── 单条样本快速检测 ──
async function startDemoAnalysis() {
    const text = document.getElementById('demo-text-input').value.trim();
    if (!text) { toast('请输入待检测样本文本', 'error'); return; }

    const btn = document.getElementById('btn-demo');
    btn.disabled = true;
    btn.textContent = '正在运行本地检测...';
    updatePipeline(2, '正在执行单条样本四维检测...');

    try {
        const res = await api('/demo-analyze', {
            method: 'POST',
            body: JSON.stringify({ text, platform: 'manual' })
        });
        if (res.code !== 200) {
            toast(res.message || '样本检测失败', 'error');
            return;
        }

        const task = res.data.task || {};
        const results = (res.data.results || []).map(normalizeRiskResult);
        const decision = normalizeDecision(res.data.decision || {});
        state.taskId = 'demo';
        state.topic = '单条样本快速检测';
        state.currentText = text;
        state.currentDetection = res.data;
        const eventInput = document.getElementById('event-report-input');
        if (eventInput) eventInput.value = text;

        const first = results[0] || {};
        updateDetectTab({
            total: results.length,
            avg_rumor: first.rumor_confidence || 0,
            avg_cyberbullying: first.cyberbullying_confidence || 0,
            avg_improper: first.improper_confidence || 0,
            avg_privacy_leak: first.privacy_leak_confidence || 0,
            avg_harmfulness: first.overall_harmfulness || 0
        }, task);
        renderDetectResults(results);
        updateTagChart(results);
        updateDecisionTab(decision, results);
        updateReportTab(decision, task);

        updatePipeline(5, '样本检测完成');
        activateTab('detect');
        toast('样本检测完成', 'success');
    } catch (e) {
        toast('请求失败: ' + e.message, 'error');
    } finally {
        btn.disabled = false;
        btn.textContent = '运行样本检测';
    }
}

// ── 事件研判报告流式生成 ──
async function startEventReport() {
    const inputEl = document.getElementById('event-report-input');
    const topicEl = document.getElementById('event-topic-input');
    const text = (inputEl?.value || document.getElementById('demo-text-input')?.value || '').trim();
    const topic = (topicEl?.value || state.topic || '复合型网络舆情事件').trim();
    if (!text) { toast('请输入事件样本或先运行样本检测', 'error'); return; }

    const btn = document.getElementById('btn-event-report');
    const badge = document.getElementById('event-report-badge');
    btn.disabled = true;
    btn.innerHTML = '<span>正在生成...</span>';
    badge.textContent = 'STREAMING';
    state.currentText = text;
    state.currentEventReport = null;
    state.currentGovernance = null;
    resetEventReportView();
    appendAgentLog('SYSTEM', '事件研判任务已创建，开始流式生成报告。');

    try {
        const resp = await fetch('/api/risk/event-report/stream', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text, topic })
        });
        if (!resp.ok || !resp.body) {
            throw new Error(`流式接口异常: HTTP ${resp.status}`);
        }

        const reader = resp.body.getReader();
        const decoder = new TextDecoder('utf-8');
        let buffer = '';
        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const events = buffer.split('\n\n');
            buffer = events.pop() || '';
            events.forEach(handleSseBlock);
        }
        if (buffer.trim()) handleSseBlock(buffer);
        badge.textContent = 'DONE';
        toast('事件研判报告生成完成', 'success');
    } catch (e) {
        badge.textContent = 'ERROR';
        appendAgentLog('ERROR', e.message);
        toast('报告生成失败: ' + e.message, 'error');
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<span>生成事件研判报告</span><span class="btn-pulse"></span>';
    }
}

// ── 基于当前分析任务生成完整 LLM 报告（联动真实检测结果）──
async function generateDeepReport() {
    const taskId = state.taskId;
    const btn = document.getElementById('btn-full-report');
    const hint = document.getElementById('full-report-hint');
    const body = document.getElementById('full-report-body');
    if (!taskId) { toast('请先完成一次检测分析（输入关键词并运行）', 'error'); return; }
    btn.disabled = true;
    btn.innerHTML = '<span>正在生成...</span>';
    hint.textContent = '正在组装素材并调用 ReportEngine（约 3-8 分钟）...';
    body.innerHTML = '<div class="empty-state"><span class="empty-text">深度研判报告生成中（万字级，请勿关闭页面）...</span></div>';
    state.currentDeepHtml = null;
    state.currentDeepMd = null;

    try {
        const resp = await fetch('/api/risk/deep-report/stream', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ task_id: taskId })
        });
        if (!resp.ok || !resp.body) throw new Error(`接口异常: HTTP ${resp.status}`);

        const reader = resp.body.getReader();
        const decoder = new TextDecoder('utf-8');
        let buffer = '';
        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const events = buffer.split('\n\n');
            buffer = events.pop() || '';
            events.forEach(block => {
                const line = block.split('\n').find(l => l.startsWith('data:'));
                if (!line) return;
                const raw = line.slice(5).trim();
                if (!raw) return;
                let payload;
                try { payload = JSON.parse(raw); } catch (_) { return; }
                if (payload.type === 'stage') {
                    hint.textContent = payload.data?.message || '处理中...';
                } else if (payload.type === 'report_engine') {
                    const msg = payload.data?.message || payload.data?.stage || '';
                    if (msg) hint.textContent = `[ReportEngine] ${msg}`;
                } else if (payload.type === 'html_ready') {
                    state.currentDeepHtml = payload.data?.html || '';
                    state.currentDeepMd = payload.data?.md || '';
                    renderDeepReport(state.currentDeepHtml);
                    hint.textContent = '深度研判报告生成完成';
                } else if (payload.type === 'error') {
                    hint.textContent = payload.data?.message || '生成失败';
                }
            });
        }
        if (state.currentDeepHtml) toast('深度研判报告生成完成', 'success');
        else { hint.textContent = '报告未返回内容'; toast('报告未返回内容，请查看日志', 'error'); }
    } catch (e) {
        hint.textContent = '生成失败';
        toast('报告生成失败: ' + e.message, 'error');
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<span>生成深度研判报告</span><span class="btn-pulse"></span>';
    }
}

function renderDeepReport(html) {
    const body = document.getElementById('full-report-body');
    if (!html) return;
    // 用 Blob URL 渲染 ReportEngine 完整带样式 HTML（最干净，无需转义）
    if (state.currentDeepReportUrl) { URL.revokeObjectURL(state.currentDeepReportUrl); }
    const blob = new Blob([html], { type: 'text/html;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    state.currentDeepReportUrl = url;
    body.innerHTML = `
        <div class="full-report-toolbar">
            <button class="btn btn-secondary" onclick="downloadDeepHtml()">下载 HTML</button>
            <button class="btn btn-secondary" onclick="downloadDeepMd()">下载 Markdown</button>
        </div>
        <iframe src="${url}" style="width:100%;height:85vh;border:1px solid var(--border-color);border-radius:6px;background:#fff"></iframe>
    `;
}

function downloadDeepHtml() {
    const html = state.currentDeepHtml;
    if (!html) { toast('请先生成报告', 'error'); return; }
    const stamp = new Date().toISOString().slice(0, 10);
    const blob = new Blob(['﻿' + html], { type: 'text/html;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `深度研判报告_${stamp}.html`;
    document.body.appendChild(a); a.click();
    document.body.removeChild(a); URL.revokeObjectURL(url);
    toast('已下载 HTML 报告', 'success');
}

function downloadDeepMd() {
    const html = state.currentDeepHtml;
    if (!html) { toast('请先生成报告', 'error'); return; }
    // 优先用服务端从 Document IR 渲染的高质量 Markdown（保留表格/加粗/列表结构）；
    // 无则降级 HTML 反向 strip。
    let md = state.currentDeepMd || '';
    if (!md) {
        md = html
            .replace(/<style[\s\S]*?<\/style>/gi, '')
            .replace(/<script[\s\S]*?<\/script>/gi, '')
            .replace(/<h1[^>]*>/gi, '\n# ').replace(/<\/h1>/gi, '\n')
            .replace(/<h2[^>]*>/gi, '\n## ').replace(/<\/h2>/gi, '\n')
            .replace(/<h3[^>]*>/gi, '\n### ').replace(/<\/h3>/gi, '\n')
            .replace(/<li[^>]*>/gi, '\n- ')
            .replace(/<p[^>]*>/gi, '\n').replace(/<\/p>/gi, '\n')
            .replace(/<br\s*\/?>/gi, '\n')
            .replace(/<[^>]+>/g, '')
            .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
            .replace(/\n{3,}/g, '\n\n').trim();
    }
    const stamp = new Date().toISOString().slice(0, 10);
    const blob = new Blob(['﻿' + md], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `深度研判报告_${stamp}.md`;
    document.body.appendChild(a); a.click();
    document.body.removeChild(a); URL.revokeObjectURL(url);
    toast('已下载 Markdown 报告', 'success');
}

function handleSseBlock(block) {
    const lines = block.split('\n').filter(line => line.startsWith('data:'));
    lines.forEach(line => {
        const raw = line.slice(5).trim();
        if (!raw) return;
        let payload;
        try {
            payload = JSON.parse(raw);
        } catch (_) {
            appendAgentLog('PARSE', raw);
            return;
        }
        handleReportPayload(payload);
    });
}

function handleReportPayload(payload) {
    if (payload.type === 'agent_step') {
        renderAgentStep(payload.data);
        appendAgentLog(payload.data.agent, `第 ${payload.data.round} 轮 · ${payload.data.stage} · ${payload.data.message}`);
    } else if (payload.type === 'detection') {
        state.currentDetection = payload.data;
        const result = payload.data?.results?.[0];
        appendAgentLog('RiskDetectionAgent', `基础风险检测完成：${(result?.risk_tags || []).join('、') || '无风险标签'}`);
    } else if (payload.type === 'report') {
        state.currentEventReport = payload.data;
        renderEventReport(payload.data);
        appendAgentLog('ReportWriterAgent', '报告主体已生成，时间线、人物报告和子Agent计划已写入界面。');
        startGovernancePackage(payload.data);
    } else if (payload.type === 'governance') {
        state.currentGovernance = payload.data;
        renderGovernancePackage(payload.data);
        appendAgentLog('GovernanceOrchestrator', '治理增强包已生成：传播图谱、协同检测、知识图谱、复核台和处置闭环已写入界面。');
    } else if (payload.type === 'done') {
        appendAgentLog('SYSTEM', payload.data?.message || '生成完成');
    } else if (payload.type === 'error') {
        appendAgentLog('ERROR', payload.message || '未知错误');
    }
}

function resetEventReportView() {
    document.getElementById('agent-console').innerHTML = '';
    document.getElementById('agent-chain').innerHTML = '';
    document.getElementById('event-timeline').innerHTML = '';
    document.getElementById('people-report-list').innerHTML = '';
    document.getElementById('subagent-list').innerHTML = '';
    document.getElementById('propagation-path').innerHTML = '';
    document.getElementById('coordination-panel').innerHTML = '';
    document.getElementById('review-desk').innerHTML = '';
    document.getElementById('disposal-list').innerHTML = '';
    document.getElementById('agent-round-badge').textContent = '0 ROUNDS';
    document.getElementById('review-badge').textContent = '0 ITEMS';
    document.getElementById('disposal-badge').textContent = '0 RECORDS';
    document.getElementById('propagation-badge').textContent = 'GRAPH';
    document.getElementById('coordination-badge').textContent = 'COORDINATION';
    clearGovernanceCharts();
}

function appendAgentLog(agent, message) {
    const el = document.getElementById('agent-console');
    if (!el) return;
    const row = document.createElement('div');
    row.className = 'agent-log-line';
    row.innerHTML = `<span class="agent-log-meta">${escHtml(agent)}</span><span class="agent-log-text">${escHtml(message)}</span>`;
    el.appendChild(row);
    el.scrollTop = el.scrollHeight;
}

function renderAgentStep(step) {
    const container = document.getElementById('agent-chain');
    const item = document.createElement('div');
    item.className = 'agent-chain-item';
    item.innerHTML = `
        <div class="agent-chain-round">${escHtml(String(step.round))}</div>
        <div>
            <div class="agent-chain-name">${escHtml(step.agent)}</div>
            <div class="agent-chain-stage">${escHtml(step.stage)}</div>
            <div class="agent-chain-message">${escHtml(step.message)}</div>
        </div>`;
    container.appendChild(item);
    document.getElementById('agent-round-badge').textContent = `${container.children.length} ROUNDS`;
}

function renderEventReport(report) {
    renderEventTimeline(report.timeline || []);
    renderPeopleReports(report.people || []);
    renderSubagentPlan(report.subagent_plan || []);
    updateReportSummaryFromEventReport(report);
}

async function startGovernancePackage(eventReport) {
    const text = state.currentText || document.getElementById('event-report-input')?.value.trim();
    const topic = document.getElementById('event-topic-input')?.value.trim() || state.topic || '复合型网络舆情事件';
    if (!text) return;
    appendAgentLog('GovernanceOrchestrator', '进入治理增强阶段，开始构建传播图谱、协同检测和闭环处置记录。');
    try {
        const resp = await fetch('/api/risk/governance-package/stream', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                text,
                topic,
                detection: state.currentDetection || {},
                event_report: eventReport || state.currentEventReport || {}
            })
        });
        if (!resp.ok || !resp.body) throw new Error(`治理增强接口异常: HTTP ${resp.status}`);
        const reader = resp.body.getReader();
        const decoder = new TextDecoder('utf-8');
        let buffer = '';
        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const events = buffer.split('\n\n');
            buffer = events.pop() || '';
            events.forEach(handleSseBlock);
        }
        if (buffer.trim()) handleSseBlock(buffer);
    } catch (e) {
        appendAgentLog('ERROR', e.message);
        toast('治理增强包生成失败: ' + e.message, 'error');
    }
}

function renderGovernancePackage(pkg) {
    renderPropagationGraph(pkg.propagation_graph || {});
    renderPropagationPath(pkg.propagation_path || []);
    renderCoordination(pkg.coordination_detection || {});
    renderKnowledgeGraph(pkg.knowledge_graph || {});
    renderReviewDesk(pkg.review_queue || []);
    renderDisposalRecords(pkg.disposal_records || []);
}

function clearGovernanceCharts() {
    ['propagation', 'knowledge'].forEach(key => {
        if (state.charts[key]) {
            state.charts[key].clear();
        }
    });
}

function renderPropagationGraph(graph) {
    const el = document.getElementById('chart-propagation');
    if (!el || typeof echarts === 'undefined') return;
    let chart = state.charts.propagation;
    if (!chart) {
        chart = echarts.init(el);
        state.charts.propagation = chart;
    }
    const categories = (graph.categories || []).map(name => ({ name }));
    const nodes = (graph.nodes || []).map(node => ({
        ...node,
        value: node.risk,
        label: { show: true, color: '#E0E0E0', fontSize: 11 }
    }));
    const links = (graph.edges || []).map(edge => ({
        source: edge.source,
        target: edge.target,
        value: edge.value || 1,
        label: { show: true, formatter: edge.label || '', color: '#9E9E9E', fontSize: 10 }
    }));
    document.getElementById('propagation-badge').textContent = `${nodes.length} NODES`;
    chart.setOption({
        tooltip: {
            backgroundColor: 'rgba(17,24,39,0.95)',
            borderColor: '#1E3A5F',
            textStyle: { color: '#E0E0E0', fontSize: 12 },
            formatter: p => {
                const d = p.data || {};
                return `${escHtml(d.name || '')}<br>${escHtml(d.risk || d.label?.formatter || '')}<br>${escHtml(d.evidence || '')}`;
            }
        },
        legend: [{ data: graph.categories || [], textStyle: { color: '#9E9E9E' }, top: 0 }],
        series: [{
            type: 'graph',
            layout: 'force',
            categories,
            data: nodes,
            links,
            roam: true,
            top: 24,
            force: { repulsion: 260, edgeLength: [70, 140] },
            lineStyle: { color: 'source', opacity: 0.55, width: 1.5 },
            emphasis: { focus: 'adjacency' }
        }]
    });
}

function renderPropagationPath(path) {
    const container = document.getElementById('propagation-path');
    container.innerHTML = path.length ? path.map((item, idx) => `
        <div class="path-step">
            <div class="path-index">${idx + 1}</div>
            <div class="path-body">
                <div class="path-stage">${escHtml(item.stage || '')} · ${escHtml(item.phase || '')}</div>
                <div class="path-node">${escHtml(item.node || '')}</div>
                <div class="path-detail">${escHtml(item.detail || '')}</div>
                <span class="report-chip">${escHtml(item.risk || '观察')}</span>
            </div>
        </div>`).join('') : '<div class="empty-state"><span class="empty-text">暂无传播路径</span></div>';
}

function renderCoordination(coordination) {
    const signals = coordination.signals || [];
    const clusters = coordination.suspected_clusters || [];
    const level = coordination.risk_level || '待定';
    document.getElementById('coordination-badge').textContent = `${level} RISK`;
    document.getElementById('coordination-panel').innerHTML = `
        <div class="coordination-score">
            <span class="coordination-level">${escHtml(level)}</span>
            <span class="coordination-conf">置信度 ${Number(coordination.confidence || 0).toFixed(2)}</span>
        </div>
        <div class="coordination-signals">
            ${signals.length ? signals.map(s => `
                <div class="coordination-signal ${escHtml(s.severity || 'low')}">
                    <div class="coordination-name">${escHtml(s.name || '')}</div>
                    <div class="coordination-evidence">${escHtml(s.evidence || '')}</div>
                </div>`).join('') : '<div class="empty-state"><span class="empty-text">未发现明显协同信号</span></div>'}
        </div>
        <div class="cluster-list">
            ${clusters.map(c => `
                <div class="cluster-card">
                    <div class="cluster-title">${escHtml(c.name || c.cluster_id || '')}</div>
                    <div class="cluster-desc">${escHtml(c.reason || '')}</div>
                    <div class="report-chip-row">${(c.accounts || []).map(a => `<span class="report-chip">${escHtml(a)}</span>`).join('')}</div>
                    <div class="cluster-action">${escHtml(c.action || '')}</div>
                </div>`).join('')}
        </div>`;
}

function renderKnowledgeGraph(kg) {
    const el = document.getElementById('chart-knowledge');
    if (!el || typeof echarts === 'undefined') return;
    let chart = state.charts.knowledge;
    if (!chart) {
        chart = echarts.init(el);
        state.charts.knowledge = chart;
    }
    const typeSet = Array.from(new Set((kg.entities || []).map(e => e.type || '实体')));
    chart.setOption({
        tooltip: {
            backgroundColor: 'rgba(17,24,39,0.95)',
            borderColor: '#1E3A5F',
            textStyle: { color: '#E0E0E0', fontSize: 12 },
            formatter: p => {
                const d = p.data || {};
                return `${escHtml(d.name || '')}<br>${escHtml(d.type || d.relation || '')}<br>${escHtml(d.risk || '')}`;
            }
        },
        legend: [{ data: typeSet, textStyle: { color: '#9E9E9E' }, top: 0 }],
        series: [{
            type: 'graph',
            layout: 'force',
            top: 24,
            roam: true,
            categories: typeSet.map(name => ({ name })),
            data: (kg.entities || []).map(item => ({
                id: item.id,
                name: item.name,
                category: typeSet.indexOf(item.type || '实体'),
                symbolSize: item.type === '事件' ? 58 : item.type === '人物' ? 42 : 34,
                risk: item.risk,
                type: item.type,
                label: { show: true, color: '#E0E0E0', fontSize: 11 }
            })),
            links: (kg.relations || []).map(rel => ({
                source: rel.source,
                target: rel.target,
                relation: rel.relation,
                label: { show: true, formatter: rel.relation || '', color: '#9E9E9E', fontSize: 10 }
            })),
            force: { repulsion: 220, edgeLength: [70, 135] },
            lineStyle: { color: 'source', opacity: 0.55 }
        }]
    });
}

function renderReviewDesk(queue) {
    const container = document.getElementById('review-desk');
    document.getElementById('review-badge').textContent = `${queue.length} ITEMS`;
    container.innerHTML = queue.length ? queue.map(item => `
        <div class="review-item" data-review-id="${escHtml(item.id || '')}">
            <div class="review-head">
                <span class="review-priority">${escHtml(item.priority || 'P3')}</span>
                <span class="review-type">${escHtml(item.type || '')}</span>
                <span class="review-status">${escHtml(item.status || '待复核')}</span>
            </div>
            <div class="review-target">${escHtml(item.target || '')}</div>
            <div class="review-evidence">${escHtml(item.evidence || '')}</div>
            <div class="review-action">${escHtml(item.suggested_action || '')}</div>
            <div class="review-buttons">
                <button class="btn btn-mini" onclick="updateReviewStatus('${escAttr(item.id)}','人工确认')">人工确认</button>
                <button class="btn btn-mini" onclick="updateReviewStatus('${escAttr(item.id)}','误报')">误报</button>
                <button class="btn btn-mini" onclick="updateReviewStatus('${escAttr(item.id)}','转处置')">转处置</button>
            </div>
        </div>`).join('') : '<div class="empty-state"><span class="empty-text">暂无复核任务</span></div>';
}

function renderDisposalRecords(records) {
    const container = document.getElementById('disposal-list');
    document.getElementById('disposal-badge').textContent = `${records.length} RECORDS`;
    container.innerHTML = records.length ? records.map(item => `
        <div class="disposal-item" data-disposal-id="${escHtml(item.id || '')}">
            <div class="disposal-head">
                <span class="disposal-action">${escHtml(item.action || '')}</span>
                <span class="disposal-status">${escHtml(item.status || '')}</span>
            </div>
            <div class="disposal-target">${escHtml(item.target || '')}</div>
            <div class="disposal-next">${escHtml(item.next_step || '')}</div>
            <div class="review-buttons">
                <button class="btn btn-mini" onclick="updateDisposalStatus('${escAttr(item.id)}','已执行')">已执行</button>
                <button class="btn btn-mini" onclick="updateDisposalStatus('${escAttr(item.id)}','待平台反馈')">待平台反馈</button>
                <button class="btn btn-mini" onclick="updateDisposalStatus('${escAttr(item.id)}','闭环完成')">闭环完成</button>
            </div>
        </div>`).join('') : '<div class="empty-state"><span class="empty-text">暂无处置记录</span></div>';
}

async function updateReviewStatus(id, status) {
    const res = await api('/review/update', {
        method: 'POST',
        body: JSON.stringify({ id, status })
    });
    if (res.code === 200) {
        const item = document.querySelector(`[data-review-id="${CSS.escape(id)}"] .review-status`);
        if (item) item.textContent = status;
        appendAgentLog('HumanReviewAgent', `复核项 ${id} 状态更新为：${status}`);
    } else {
        toast(res.message || '复核状态更新失败', 'error');
    }
}

async function updateDisposalStatus(id, status) {
    const res = await api('/disposal/update', {
        method: 'POST',
        body: JSON.stringify({ id, status })
    });
    if (res.code === 200) {
        const item = document.querySelector(`[data-disposal-id="${CSS.escape(id)}"] .disposal-status`);
        if (item) item.textContent = status;
        appendAgentLog('DisposalAgent', `处置记录 ${id} 状态更新为：${status}`);
    } else {
        toast(res.message || '处置状态更新失败', 'error');
    }
}

async function exportGovernanceReport(format) {
    const text = state.currentText || document.getElementById('event-report-input')?.value.trim();
    const topic = document.getElementById('event-topic-input')?.value.trim() || state.topic || '舆情风险治理报告';
    if (!text && !state.currentEventReport && !state.currentGovernance) {
        toast('请先生成事件研判报告', 'error');
        return;
    }
    try {
        appendAgentLog('ReportExportAgent', `开始导出 ${format.toUpperCase()} 报告。`);
        const res = await api('/export-report', {
            method: 'POST',
            body: JSON.stringify({
                format,
                text,
                topic,
                detection: state.currentDetection || {},
                event_report: state.currentEventReport || {},
                governance_package: state.currentGovernance || {}
            })
        });
        if (res.code !== 200) {
            toast(res.message || '导出失败', 'error');
            return;
        }
        appendAgentLog('ReportExportAgent', `报告已生成：${res.data.filename}`);
        window.location.href = res.data.download_url;
    } catch (e) {
        toast('导出失败: ' + e.message, 'error');
    }
}

function renderEventTimeline(timeline) {
    const container = document.getElementById('event-timeline');
    container.innerHTML = timeline.length ? timeline.map(item => `
        <div class="event-timeline-item">
            <div class="event-timeline-phase">${escHtml(item.phase || '')}</div>
            <div class="event-timeline-signal">${escHtml(item.signal || '')}</div>
            <div class="event-timeline-detail">${escHtml(item.detail || '')}</div>
            <div class="report-chip-row"><span class="report-chip">${escHtml(item.risk || '观察')}</span></div>
        </div>`).join('') : '<div class="empty-state"><span class="empty-text">暂无时间线</span></div>';
}

function renderPeopleReports(people) {
    const container = document.getElementById('people-report-list');
    container.innerHTML = people.length ? people.map(person => `
        <div class="person-report-card">
            <div class="person-report-header">
                <span class="person-name">${escHtml(person.name || '')}</span>
                <span class="person-role">${escHtml(person.role || '')}</span>
            </div>
            <div class="person-section">${escHtml(person.evidence || '')}</div>
            <div class="report-chip-row">${(person.risk_focus || []).map(x => `<span class="report-chip">${escHtml(x)}</span>`).join('')}</div>
            <div class="person-section"><strong>下一步：</strong>${escHtml((person.next_actions || []).join('；'))}</div>
        </div>`).join('') : '<div class="empty-state"><span class="empty-text">暂无人物报告</span></div>';
}

function renderSubagentPlan(plan) {
    const container = document.getElementById('subagent-list');
    container.innerHTML = plan.length ? plan.map(item => `
        <div class="subagent-card">
            <div class="subagent-header">
                <span class="subagent-name">${escHtml(item.subagent_name || '')}</span>
                <span class="subagent-target">${escHtml(item.target || '')}</span>
            </div>
            <div class="subagent-section">${escHtml(item.mission || '')}</div>
            <div class="subagent-section"><strong>输入：</strong>${escHtml((item.inputs || []).join('、'))}</div>
            <div class="subagent-section"><strong>输出：</strong>${escHtml((item.outputs || []).join('、'))}</div>
        </div>`).join('') : '<div class="empty-state"><span class="empty-text">暂无子Agent计划</span></div>';
}

function updateReportSummaryFromEventReport(report) {
    const summary = report.summary || {};
    const sources = report.data_sources || [];
    const plan = report.governance_plan || [];
    document.getElementById('report-badge').textContent = 'GENERATED';
    document.getElementById('report-type').textContent = report.title || '事件研判报告';
    document.getElementById('report-desc').textContent = `${summary.judgment || '已完成研判'} · 主导风险：${summary.dominant_tag || '待定'}`;
    document.getElementById('report-conclusion').innerHTML = `
        <div style="margin-bottom:12px"><strong style="color:var(--accent-cyan)">核心判断：</strong>${escHtml(summary.key_risk || '—')}</div>
        <div style="margin-bottom:12px"><strong style="color:var(--accent-cyan)">综合危害：</strong>${Number(summary.overall_harmfulness || 0).toFixed(4)}</div>
        <div style="margin-bottom:12px"><strong style="color:var(--accent-cyan)">使用数据：</strong>${escHtml(sources.map(s => s.name).join('、') || '—')}</div>
        ${plan.length ? `<div><strong style="color:var(--accent-cyan)">治理动作：</strong><ul style="margin:8px 0 0 16px;padding:0;list-style:disc">${plan.map(s => `<li style="margin-bottom:4px">${escHtml(s)}</li>`).join('')}</ul></div>` : ''}
    `;
}

// ── 获取最新任务 ──
async function fetchLatestTask() {
    const res = await api('/status');
    if (res.code === 200 && res.data?.length) {
        state.taskId = res.data[0].task_id;
        renderTaskHistory(res.data);
    }
}

// ── 轮询任务状态 ──
function startPolling() {
    if (state.polling) clearInterval(state.polling);
    state.polling = setInterval(async () => {
        if (!state.taskId) return;
        try {
            const [statusRes, statsRes] = await Promise.all([
                api(`/status/${state.taskId}`),
                api(`/stats/${state.taskId}`)
            ]);
            if (statusRes.code === 200) {
                const task = statusRes.data;
                const stats = statsRes.code === 200 ? statsRes.data : null;
                updateDetectTab(stats, task);

                // 推进流水线步骤
                if (task.status === 'running') {
                    const total = task.total_items || 0;
                    const processed = task.processed_items || 0;
                    if (total > 0) {
                        updatePipeline(2, `正在检测第 ${processed}/${total} 条数据...`);
                    } else {
                        updatePipeline(1, '正在从数据库检索数据...');
                    }
                }

                // 任务完成时加载完整结果
                if (task.status === 'completed') {
                    clearInterval(state.polling);
                    state.polling = null;
                    updatePipeline(3, '风险标签融合完成，正在决策判定...');
                    await loadFullResult();
                    updatePipeline(5, '分析完成');
                    toast('风险分析完成', 'success');
                }
            }
        } catch (e) { /* ignore */ }
    }, 2000);
}

// ── 更新数据采集 Tab ──
function updateCollectTab(task) {
    const total = task.total_items || 0;
    const processed = task.processed_items || 0;
    const pct = total > 0 ? Math.round((processed / total) * 100) : 0;
    document.getElementById('collect-total').textContent = total;
    document.getElementById('collect-processed').textContent = processed;
    document.getElementById('collect-progress').textContent = pct + '%';
    document.getElementById('collect-progress-bar').style.width = pct + '%';
    document.getElementById('collect-status-badge').textContent =
        task.status === 'running' ? 'RUNNING' : task.status === 'completed' ? 'COMPLETED' : 'PENDING';
}

// ── 更新三重检测 Tab ──
function updateDetectTab(stats, task) {
    if (!stats || !stats.total) return;

    const rumor = parseFloat(stats.avg_rumor || 0);
    const cyber = parseFloat(stats.avg_cyberbullying || 0);
    const improper = parseFloat(stats.avg_improper || 0);
    const privacy = parseFloat(stats.avg_privacy_leak || 0);
    const avgHarm = parseFloat(stats.avg_harmfulness || 0);

    document.getElementById('score-rumor').textContent = rumor.toFixed(3);
    document.getElementById('score-cyber').textContent = cyber.toFixed(3);
    document.getElementById('score-improper').textContent = improper.toFixed(3);
    document.getElementById('score-privacy').textContent = privacy.toFixed(3);

    // 引擎等级
    setEngineLevel('level-rumor', rumor);
    setEngineLevel('level-cyber', cyber);
    setEngineLevel('level-improper', improper);
    setEngineLevel('level-privacy', privacy);

    // 四级链路状态
    setChainSteps('rumor', task.status);
    setChainSteps('cyber', task.status);
    setChainSteps('improper', task.status);
    setChainSteps('privacy', task.status);

    // 雷达图
    updateRadarChart(rumor, cyber, improper, privacy);
}

function setEngineLevel(id, score) {
    const el = document.getElementById(id);
    if (score >= 0.7) { el.textContent = 'HIGH RISK'; el.style.color = '#FF5252'; }
    else if (score >= 0.4) { el.textContent = 'MEDIUM'; el.style.color = '#FFD600'; }
    else { el.textContent = 'LOW RISK'; el.style.color = '#00E676'; }
}

function setChainSteps(prefix, status) {
    const steps = ['l1', 'l2', 'l3', 'l4'];
    if (status === 'completed') {
        steps.forEach(s => {
            const el = document.getElementById(`${prefix}-${s}`);
            el.className = 'chain-step done';
        });
    } else if (status === 'running') {
        steps.forEach((s, i) => {
            const el = document.getElementById(`${prefix}-${s}`);
            el.className = i < 2 ? 'chain-step done' : i === 2 ? 'chain-step active' : 'chain-step';
        });
    }
}

// ── 加载完整结果 ──
async function loadFullResult() {
    const res = await api(`/result/${state.taskId}`);
    if (res.code !== 200) return;
    const task = res.data.task || {};
    const results = (res.data.results || []).map(normalizeRiskResult);
    const decision = normalizeDecision(res.data.decision || {});

    // 检测明细
    renderDetectResults(results);

    // 标签分布饼图
    updateTagChart(results);

    // 决策 Tab
    updateDecisionTab(decision, results);

    // 报告 Tab
    updateReportTab(decision, task);
}

// ── 渲染检测明细 ──
function renderDetectResults(results) {
    const container = document.getElementById('detect-results');
    document.getElementById('detect-count-badge').textContent = `${results.length} ITEMS`;
    container.innerHTML = results.map(r => {
        const harmPct = (r.overall_harmfulness * 100).toFixed(1);
        const riskClass = r.overall_harmfulness >= 0.7 ? 'risk-5' : r.overall_harmfulness >= 0.4 ? 'risk-3' : 'risk-1';
        return `<details class="result-detail-card">
            <summary class="result-summary">
                <div class="result-summary-main">
                    <div class="result-summary-title">${escHtml(r.content_text?.slice(0, 100) || '—')}</div>
                    <div class="result-summary-sub">${escHtml(r.platform || '未知平台')} · ${escHtml(r.dominant_tag || '无风险')} · 综合危害 ${harmPct}%</div>
                </div>
                <span class="risk-badge ${riskClass}">${escHtml(r.verdict || '低风险')}</span>
            </summary>
            <div class="result-detail-body">
                <div class="result-detail-content">${escHtml(r.content_text || '—')}</div>
                ${renderWorkflowTrace(r.workflow_trace, r)}
                ${renderEngineEvidence(r)}
            </div>
        </details>`;
    }).join('');
}

const WORKFLOW_STEP_CN = {
    normalize_input: '输入归一化',
    parallel_detection: '四引擎检测',
    tag_fusion: '标签融合',
    decision_ready: '决策准备'
};

const ENGINE_CN = {
    rumor: '谣言',
    cyberbullying: '网暴',
    improper_speech: '不当言论',
    privacy_leak: '隐私泄露'
};

function renderWorkflowTrace(trace, result) {
    const steps = Array.isArray(trace) && trace.length ? trace : [
        { step: 'normalize_input', status: 'completed', platform: result.platform },
        { step: 'parallel_detection', status: 'completed' },
        { step: 'tag_fusion', status: 'completed', risk_tags: result.risk_tags || [] },
        { step: 'decision_ready', status: 'completed', verdict: result.verdict }
    ];
    return `<div class="workflow-strip">${steps.map(step => {
        const title = WORKFLOW_STEP_CN[step.step] || step.step || '流程步骤';
        const text = workflowStepText(step);
        const cls = step.status === 'completed' ? 'completed' : '';
        return `<div class="workflow-node ${cls}">
            <div class="workflow-node-title">${escHtml(title)}</div>
            <div class="workflow-node-text">${escHtml(text)}</div>
        </div>`;
    }).join('')}</div>`;
}

function workflowStepText(step) {
    if (step.step === 'normalize_input') {
        return `${step.platform || '未知平台'} / ${step.source_table || '未知表'}`;
    }
    if (step.step === 'parallel_detection') {
        const engines = step.engines || {};
        const triggered = Object.entries(engines)
            .filter(([_, v]) => !!v)
            .map(([k]) => ENGINE_CN[k] || k);
        return triggered.length ? `触发: ${triggered.join('、')}` : '四类引擎均未触发阈值';
    }
    if (step.step === 'tag_fusion') {
        const tags = step.risk_tags || [];
        const harm = step.overall_harmfulness != null ? Number(step.overall_harmfulness).toFixed(3) : '0.000';
        return `${tags.length ? tags.join('、') : '无风险标签'} / ${harm}`;
    }
    if (step.step === 'decision_ready') {
        return step.verdict || '等待决策';
    }
    return step.status || 'completed';
}

function renderEngineEvidence(result) {
    const scores = result.fusion_detail?.engine_scores || {};
    const order = ['rumor', 'cyberbullying', 'improper_speech', 'privacy_leak'];
    return `<div class="engine-evidence-grid">${order.map(name => {
        const item = scores[name] || fallbackEngineScore(result, name);
        const confidence = Number(item.confidence || 0).toFixed(3);
        const triggered = item.triggered ? 'TRIGGERED' : 'PASS';
        const basis = item.judgment_basis || '无明显风险证据';
        return `<div class="engine-evidence ${name}">
            <div class="engine-evidence-title">
                <span>${escHtml(ENGINE_CN[name] || name)}</span>
                <span>${confidence} · ${triggered}</span>
            </div>
            <div class="engine-evidence-text">${escHtml(basis)}</div>
        </div>`;
    }).join('')}</div>`;
}

function fallbackEngineScore(result, name) {
    const fieldMap = {
        rumor: 'rumor_confidence',
        cyberbullying: 'cyberbullying_confidence',
        improper_speech: 'improper_confidence',
        privacy_leak: 'privacy_leak_confidence'
    };
    const confidence = Number(result[fieldMap[name]] || 0);
    return { confidence, triggered: confidence >= 0.7, judgment_basis: '' };
}

// ── 决策 Tab ──
function updateDecisionTab(decision, results) {
    if (!decision || !decision.risk_level) return;

    // 仪表盘
    const harm = results.length > 0
        ? results.reduce((s, r) => s + r.overall_harmfulness, 0) / results.length
        : 0;
    const arc = document.getElementById('gauge-arc');
    const totalLen = 251;
    const fillLen = totalLen * Math.min(harm, 1);
    const color = harm >= 0.7 ? '#FF5252' : harm >= 0.4 ? '#FFD600' : '#00E676';
    arc.setAttribute('stroke', color);
    arc.setAttribute('stroke-dasharray', `${fillLen} ${totalLen}`);
    document.getElementById('gauge-value').textContent = harm.toFixed(2);
    document.getElementById('gauge-label').textContent =
        harm >= 0.7 ? '高风险' : harm >= 0.4 ? '中风险' : '低风险';

    // 等级徽章
    const levelEl = document.getElementById('decision-level');
    levelEl.textContent = decision.risk_level_cn || decision.risk_level;
    levelEl.className = `risk-badge risk-${decision.risk_level === 'high' ? 5 : decision.risk_level === 'medium' ? 3 : 1}`;

    document.getElementById('decision-rule').textContent = decision.rule_matched || '—';
    document.getElementById('decision-ratio').textContent =
        decision.high_risk_ratio != null ? (decision.high_risk_ratio * 100).toFixed(1) + '%' : '—';
    document.getElementById('decision-report').textContent =
        decision.trigger_report ? `是 — ${decision.report_type || '专项报告'}` : '否';

    // 逐条风险判定
    const perItemEl = document.getElementById('per-item-verdicts');
    document.getElementById('per-item-badge').textContent = `${results.length} ITEMS`;
    // 按危害性降序排列
    const sorted = [...results].sort((a, b) => b.overall_harmfulness - a.overall_harmfulness);
    perItemEl.innerHTML = sorted.map(r => {
        const harmVal = r.overall_harmfulness;
        const riskCls = harmVal >= 0.7 ? 'high-risk' : harmVal >= 0.4 ? 'medium-risk' : 'low-risk';
        const badgeCls = harmVal >= 0.7 ? 'risk-5' : harmVal >= 0.4 ? 'risk-3' : 'risk-1';
        const tags = (r.risk_tags || []).filter(t => t && t !== '无风险');
        const tagHtml = tags.length ? tags.map(t => `<span class="verdict-tag">${escHtml(t)}</span>`).join('') : '';
        return `<div class="verdict-item ${riskCls}">
            <div class="verdict-header">
                <div>
                    <span class="verdict-platform">${escHtml(r.platform || '未知')}</span>
                    ${tagHtml}
                </div>
                <span class="risk-badge ${badgeCls}">${escHtml(r.verdict || '低风险')}</span>
            </div>
            <div class="verdict-content">${escHtml(r.content_text || '—')}</div>
            <div class="verdict-scores">
                <span class="verdict-score-item rumor">谣言 <span>${(r.rumor_confidence || 0).toFixed(3)}</span></span>
                <span class="verdict-score-item cyber">网暴 <span>${(r.cyberbullying_confidence || 0).toFixed(3)}</span></span>
                <span class="verdict-score-item improper">不当 <span>${(r.improper_confidence || 0).toFixed(3)}</span></span>
                <span class="verdict-score-item privacy">隐私 <span>${(r.privacy_leak_confidence || 0).toFixed(3)}</span></span>
                <span class="verdict-score-item overall">综合 <span>${harmVal.toFixed(3)}</span></span>
            </div>
        </div>`;
    }).join('');

    // 建议
    const sugEl = document.getElementById('suggestions-list');
    const suggestions = decision.suggestions || [];
    sugEl.innerHTML = suggestions.length
        ? suggestions.map(s => `<div class="suggestion-item">${escHtml(s)}</div>`).join('')
        : '<div class="empty-state"><span class="empty-text">无特别建议</span></div>';

    // 统计图
    updateStatsChart(decision, results);
}

// ── 报告 Tab ──
function updateReportTab(decision, task) {
    if (!decision) return;
    const typeMap = {
        full: { tpl: 'tpl-full', name: '舆情风险专项管控报告', desc: '高风险自动触发，含完整风险分析、传播链路、处置建议' },
        brief: { tpl: 'tpl-brief', name: '舆情风险提示简报', desc: '中风险场景，重点展示风险统计与预警提示' },
        summary: { tpl: 'tpl-normal', name: '常规舆情分析简报', desc: '低风险场景，仅展示基础传播态势' },
        normal: { tpl: 'tpl-normal', name: '常规舆情分析简报', desc: '低风险场景，仅展示基础传播态势' }
    };
    const t = typeMap[decision.report_type] || typeMap.summary;
    document.querySelectorAll('.template-card').forEach(c => c.classList.remove('active'));
    document.getElementById(t.tpl)?.classList.add('active');
    document.getElementById('report-type').textContent = t.name;
    document.getElementById('report-desc').textContent = t.desc;
    document.getElementById('report-badge').textContent = decision.trigger_report ? 'TRIGGERED' : 'SKIPPED';

    // 结论
    const el = document.getElementById('report-conclusion');
    if (decision.risk_level) {
        const riskBadgeCls = decision.risk_level === 'high' ? 5 : decision.risk_level === 'medium' ? 3 : 1;
        const catSum = decision.category_summary || {};
        const catItems = Object.entries(catSum).map(([k, v]) => {
            const nameMap = { rumor: '谣言', cyberbullying: '网络暴力', improper_speech: '不当言论', privacy_leak: '隐私泄露' };
            return `${nameMap[k] || k}: ${v}条`;
        }).join('、');
        const topPlat = decision.top_platforms || {};
        const platItems = Object.entries(topPlat).map(([k, v]) => `${_PLATFORM_CN[k] || k}: ${v}条`).join('、');
        const suggestions = decision.suggestions || [];

        el.innerHTML = `
            <div style="margin-bottom:12px"><strong style="color:var(--accent-cyan)">监测主题：</strong>${escHtml(task?.topic || state.topic)}</div>
            <div style="margin-bottom:12px"><strong style="color:var(--accent-cyan)">风险等级：</strong><span class="risk-badge risk-${riskBadgeCls}">${decision.risk_level_cn || decision.risk_level}</span></div>
            <div style="margin-bottom:12px"><strong style="color:var(--accent-cyan)">判定规则：</strong>${escHtml(decision.rule_matched || '—')}</div>
            <div style="margin-bottom:12px"><strong style="color:var(--accent-cyan)">高风险占比：</strong>${decision.high_risk_ratio != null ? (decision.high_risk_ratio * 100).toFixed(1) + '%' : '—'}</div>
            ${catItems ? `<div style="margin-bottom:12px"><strong style="color:var(--accent-cyan)">风险类别分布：</strong>${escHtml(catItems)}</div>` : ''}
            ${platItems ? `<div style="margin-bottom:12px"><strong style="color:var(--accent-cyan)">高风险平台：</strong>${escHtml(platItems)}</div>` : ''}
            ${suggestions.length ? `<div><strong style="color:var(--accent-cyan)">处置建议：</strong><ul style="margin:8px 0 0 16px;padding:0;list-style:disc">${suggestions.map(s => `<li style="margin-bottom:4px">${escHtml(s)}</li>`).join('')}</ul></div>` : ''}
        `;
    }
}

// ── 渲染任务历史 ──
function renderTaskHistory(tasks) {
    const container = document.getElementById('task-history');
    if (!tasks.length) {
        container.innerHTML = '<div class="empty-state"><span class="empty-icon">&#9776;</span><span class="empty-text">暂无任务记录</span></div>';
        return;
    }
    container.innerHTML = tasks.map(t => {
        const statusMap = {
            pending: { badge: 'badge-pending', text: 'PENDING' },
            running: { badge: 'badge-running', text: 'RUNNING' },
            completed: { badge: 'badge-completed', text: 'DONE' },
            error: { badge: 'badge-failed', text: 'ERROR' }
        };
        const s = statusMap[t.status] || statusMap.pending;
        const riskColor = t.risk_level === 'high' ? 'var(--accent-red)' : t.risk_level === 'medium' ? 'var(--accent-yellow)' : 'var(--accent-green)';
        return `<div class="list-item" onclick="viewTask('${t.task_id}')">
            <div style="flex:1;min-width:0">
                <div class="list-item-title">${escHtml(t.topic)}</div>
                <div class="list-item-sub">${t.task_id} · ${t.created_at || ''} · ${t.total_items || 0}条</div>
            </div>
            <span style="font-size:11px;font-family:var(--font-mono);color:${riskColor}">${t.risk_level_cn || t.status}</span>
        </div>`;
    }).join('');
}

// ── 点击历史任务 ──
async function viewTask(taskId) {
    state.taskId = taskId;
    await loadFullResult();
    toast('已加载任务结果', 'info');
}

// ── ECharts: 雷达图 ──
function updateRadarChart(rumor, cyber, improper, privacy) {
    let chart = state.charts.radar;
    if (!chart) {
        chart = echarts.init(document.getElementById('chart-radar'));
        state.charts.radar = chart;
    }
    chart.setOption({
        radar: {
            indicator: [
                { name: '谣言风险', max: 1 },
                { name: '网暴风险', max: 1 },
                { name: '不当言论', max: 1 },
                { name: '隐私泄露', max: 1 }
            ],
            radius: '70%',
            grid: { color: 'rgba(30,58,95,0.5)' },
            axisLine: { lineStyle: { color: 'rgba(30,58,95,0.5)' } },
            splitLine: { lineStyle: { color: 'rgba(30,58,95,0.3)' } },
            splitArea: { areaStyle: { color: ['rgba(0,229,255,0.02)', 'rgba(0,229,255,0.05)'] } },
            axisName: { color: '#9E9E9E', fontSize: 12, fontFamily: 'Rajdhani, sans-serif' }
        },
        series: [{
            type: 'radar',
            data: [{
                value: [rumor, cyber, improper, privacy],
                areaStyle: { color: 'rgba(0,229,255,0.15)' },
                lineStyle: { color: '#00E5FF', width: 2 },
                itemStyle: { color: '#00E5FF' }
            }]
        }],
        tooltip: {
            backgroundColor: 'rgba(17,24,39,0.95)',
            borderColor: '#1E3A5F', borderWidth: 1,
            textStyle: { color: '#E0E0E0', fontSize: 12, fontFamily: 'Rajdhani, sans-serif' }
        }
    });
}

// ── ECharts: 标签分布饼图 ──
function updateTagChart(results) {
    let chart = state.charts.tags;
    if (!chart) {
        chart = echarts.init(document.getElementById('chart-tags'));
        state.charts.tags = chart;
    }
    const tagCount = {};
    results.forEach(r => {
        if (r.dominant_tag) tagCount[r.dominant_tag] = (tagCount[r.dominant_tag] || 0) + 1;
    });
    const noTag = results.length - Object.values(tagCount).reduce((a, b) => a + b, 0);
    if (noTag > 0) tagCount['无风险'] = noTag;

    const colorMap = {
        '网络暴力': '#FF5252', '谣言': '#FF9100', '妄评妄议': '#B388FF',
        '不当言论': '#B388FF', '隐私泄露': '#00E676',
        '无风险': '#1E293B'
    };
    chart.setOption({
        tooltip: {
            backgroundColor: 'rgba(17,24,39,0.95)',
            borderColor: '#1E3A5F', borderWidth: 1,
            textStyle: { color: '#E0E0E0', fontSize: 12 }
        },
        series: [{
            type: 'pie', radius: ['40%', '70%'],
            itemStyle: { borderRadius: 6, borderColor: '#111827', borderWidth: 2 },
            label: { color: '#9E9E9E', fontSize: 12, fontFamily: 'Rajdhani, sans-serif' },
            data: Object.entries(tagCount).map(([name, value]) => ({
                name, value,
                itemStyle: { color: colorMap[name] || '#00E5FF' }
            }))
        }]
    });
}

// ── ECharts: 统计柱状图 ──
function updateStatsChart(decision, results) {
    let chart = state.charts.stats;
    if (!chart) {
        chart = echarts.init(document.getElementById('chart-stats'));
        state.charts.stats = chart;
    }
    const highRisk = results.filter(r => r.overall_harmfulness >= 0.7).length;
    const medRisk = results.filter(r => r.overall_harmfulness >= 0.4 && r.overall_harmfulness < 0.7).length;
    const lowRisk = results.length - highRisk - medRisk;

    chart.setOption({
        tooltip: {
            backgroundColor: 'rgba(17,24,39,0.95)',
            borderColor: '#1E3A5F', borderWidth: 1,
            textStyle: { color: '#E0E0E0', fontSize: 12 }
        },
        grid: { left: 50, right: 20, top: 20, bottom: 40 },
        xAxis: {
            type: 'category',
            data: ['高风险', '中风险', '低风险'],
            axisLine: { lineStyle: { color: '#1E3A5F' } },
            axisLabel: { color: '#9E9E9E', fontFamily: 'Rajdhani, sans-serif' }
        },
        yAxis: {
            type: 'value',
            axisLine: { lineStyle: { color: '#1E3A5F' } },
            axisLabel: { color: '#9E9E9E', fontFamily: 'JetBrains Mono, monospace' },
            splitLine: { lineStyle: { color: 'rgba(30,58,95,0.3)' } }
        },
        series: [{
            type: 'bar', barWidth: 40,
            data: [
                { value: highRisk, itemStyle: { color: '#FF5252' } },
                { value: medRisk, itemStyle: { color: '#FFD600' } },
                { value: lowRisk, itemStyle: { color: '#00E676' } }
            ],
            itemStyle: { borderRadius: [4, 4, 0, 0] }
        }]
    });
}

// ── ECharts: 平台分布 ──
const _PLATFORM_COLORS = {
    weibo: '#FF5252', douyin: '#00E5FF', bilibili: '#B388FF',
    xiaohongshu: '#FF9100', kuaishou: '#FFD600', zhihu: '#00E676', tieba: '#607080'
};
const _PLATFORM_CN = {
    weibo: '微博', douyin: '抖音', bilibili: 'B站',
    xiaohongshu: '小红书', kuaishou: '快手', zhihu: '知乎', tieba: '贴吧'
};

function initPlatformChart() {
    const chart = echarts.init(document.getElementById('chart-platform'));
    state.charts.platform = chart;
    chart.setOption({
        tooltip: {
            backgroundColor: 'rgba(17,24,39,0.95)',
            borderColor: '#1E3A5F', borderWidth: 1,
            textStyle: { color: '#E0E0E0', fontSize: 12 }
        },
        series: [{
            type: 'pie', radius: ['35%', '65%'],
            itemStyle: { borderRadius: 6, borderColor: '#111827', borderWidth: 2 },
            label: { color: '#9E9E9E', fontSize: 11 },
            data: [{ name: '暂无数据', value: 1, itemStyle: { color: '#1E293B' } }]
        }]
    });
}

async function loadDataCounts() {
    const res = await api('/data-counts');
    if (res.code !== 200) return;
    const chart = state.charts.platform;
    if (!chart) return;
    const data = Object.entries(res.data)
        .filter(([_, v]) => v > 0)
        .map(([k, v]) => ({ name: _PLATFORM_CN[k] || k, value: v, itemStyle: { color: _PLATFORM_COLORS[k] || '#00E5FF' } }));
    chart.setOption({ series: [{ data: data.length ? data : [{ name: '暂无数据', value: 1, itemStyle: { color: '#1E293B' } }] }] });
}

// ── 粒子背景 ──
function initParticles() {
    const canvas = document.getElementById('particle-canvas');
    const ctx = canvas.getContext('2d');
    let particles = [];

    function resize() {
        canvas.width = window.innerWidth;
        canvas.height = window.innerHeight;
    }
    resize();
    window.addEventListener('resize', resize);

    for (let i = 0; i < 55; i++) {
        particles.push({
            x: Math.random() * canvas.width,
            y: Math.random() * canvas.height,
            vx: (Math.random() - 0.5) * 0.6,
            vy: (Math.random() - 0.5) * 0.6,
            r: 0.5 + Math.random() * 1.5,
            o: 0.1 + Math.random() * 0.3
        });
    }

    function draw() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        for (let i = 0; i < particles.length; i++) {
            const p = particles[i];
            p.x += p.vx; p.y += p.vy;
            if (p.x < 0 || p.x > canvas.width) p.vx *= -1;
            if (p.y < 0 || p.y > canvas.height) p.vy *= -1;
            ctx.beginPath();
            ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
            ctx.fillStyle = `rgba(0,229,255,${p.o})`;
            ctx.fill();

            for (let j = i + 1; j < particles.length; j++) {
                const q = particles[j];
                const dx = p.x - q.x, dy = p.y - q.y;
                const dist = Math.sqrt(dx * dx + dy * dy);
                if (dist < 150) {
                    ctx.beginPath();
                    ctx.moveTo(p.x, p.y);
                    ctx.lineTo(q.x, q.y);
                    ctx.strokeStyle = `rgba(0,229,255,${0.06 * (1 - dist / 150)})`;
                    ctx.lineWidth = 0.5;
                    ctx.stroke();
                }
            }
        }
        requestAnimationFrame(draw);
    }
    draw();
}

// ── 工具函数 ──
function parseJsonField(value, fallback) {
    if (value == null || value === '') return fallback;
    if (typeof value !== 'string') return value;
    try {
        return JSON.parse(value);
    } catch (_) {
        return fallback;
    }
}

function normalizeRiskResult(result) {
    const normalized = { ...result };
    [
        'risk_tags', 'risk_tags_en', 'violation_segments', 'workflow_trace',
        'rumor_detail', 'cyberbullying_detail', 'improper_detail',
        'privacy_leak_detail', 'fusion_detail'
    ].forEach(key => {
        const fallback = ['risk_tags', 'risk_tags_en', 'violation_segments', 'workflow_trace'].includes(key) ? [] : {};
        normalized[key] = parseJsonField(normalized[key], fallback);
    });
    [
        'rumor_confidence', 'cyberbullying_confidence', 'improper_confidence',
        'privacy_leak_confidence', 'overall_harmfulness'
    ].forEach(key => {
        normalized[key] = Number(normalized[key] || 0);
    });
    normalized.multi_label = normalized.multi_label === true || normalized.multi_label === 'true';
    return normalized;
}

function normalizeDecision(decision) {
    const normalized = { ...decision };
    normalized.category_summary = parseJsonField(normalized.category_summary, {});
    normalized.top_platforms = parseJsonField(normalized.top_platforms, {});
    normalized.suggestions = parseJsonField(normalized.suggestions, []);
    normalized.high_risk_ratio = Number(normalized.high_risk_ratio || 0);
    normalized.trigger_report = normalized.trigger_report === true || normalized.trigger_report === 'true';
    return normalized;
}

function escHtml(s) {
    const d = document.createElement('div');
    d.textContent = s;
    return d.innerHTML;
}

function escAttr(s) {
    return String(s || '').replace(/\\/g, '\\\\').replace(/'/g, "\\'");
}

// ── 平台状态加载 ──
async function loadPlatforms() {
    const res = await api('/platforms');
    if (res.code !== 200) return;
    const platforms = res.data;
    // 平台卡片
    const grid = document.getElementById('platform-grid');
    grid.innerHTML = platforms.map(p => {
        const meta = PLATFORMS.find(m => m.id === p.id);
        return `<div class="platform-card ${p.active ? 'active' : ''}" onclick="openCookieDialog('${p.id}')">
            <div class="platform-status-dot"></div>
            <div class="platform-icon" style="color:${meta?.color || '#00E5FF'}">${meta?.icon || '?'}</div>
            <div class="platform-name">${p.name}</div>
            <div class="platform-key">${(p.key_cookies || []).join(', ')}</div>
            <div class="platform-hint">${p.active ? '已登录' : '点击配置'}</div>
        </div>`;
    }).join('');
    // 复选框
    const checkboxes = document.getElementById('platform-checkboxes');
    checkboxes.innerHTML = platforms.map(p =>
        `<label class="checkbox-label">
            <input type="checkbox" value="${p.id}" ${p.active ? 'checked' : ''}>
            ${p.name}${p.active ? '' : ' · 演示'}
        </label>`
    ).join('');
}

// ── Cookie 弹窗 ──
function openCookieDialog(platform) {
    _cookiePlatform = platform;
    const meta = PLATFORMS.find(m => m.id === platform);
    document.getElementById('cookie-modal-title').textContent = `配置 ${meta?.name || platform} Cookie`;
    document.getElementById('cookie-key-hint').textContent = (meta?.keys || []).join(', ');
    document.getElementById('cookie-input').value = '';
    document.getElementById('cookie-modal').classList.add('visible');
}
function closeCookieDialog() {
    document.getElementById('cookie-modal').classList.remove('visible');
    _cookiePlatform = null;
}
async function saveCookie() {
    if (!_cookiePlatform) return;
    const cookie = document.getElementById('cookie-input').value.trim();
    // 不再前端拦截空串：后端已支持空串=清除。此处仅提示"未输入=清除"。
    if (!cookie) {
        if (!confirm('Cookie为空，将清除该平台配置，是否继续？')) return;
    }
    const res = await api(`/cookie/${_cookiePlatform}`, {
        method: 'POST',
        body: JSON.stringify({ cookie })
    });
    if (res.code === 200) {
        // 后端可能返回"已保存但字段无效"，此时 active=false，用 warning 色提示。
        const active = res.data && res.data.active;
        toast(res.message, active === false ? 'warning' : 'success');
        closeCookieDialog();
        await loadPlatforms();
    } else {
        toast(res.message, 'error');
    }
}

async function clearCookie() {
    if (!_cookiePlatform) return;
    if (!confirm(`确认清除 ${_cookiePlatform} 的 Cookie 配置？`)) return;
    const res = await api(`/cookie/${_cookiePlatform}`, {
        method: 'POST',
        body: JSON.stringify({ cookie: '' })
    });
    if (res.code === 200) {
        toast(res.message, 'success');
        closeCookieDialog();
        await loadPlatforms();
    } else {
        toast(res.message, 'error');
    }
}

// ── 爬取 ──
async function startCrawl() {
    const kwStr = document.getElementById('crawl-keywords').value.trim();
    if (!kwStr) { toast('请输入爬取关键词', 'error'); return; }
    const keywords = kwStr.split(/[,，]/).map(k => k.trim()).filter(Boolean);
    const checked = document.querySelectorAll('#platform-checkboxes input:checked');
    let platforms = Array.from(checked).map(cb => cb.value);
    const useAllPlatforms = !platforms.length;
    if (!platforms.length) {
        platforms = PLATFORMS.map(p => p.id);
    }
    const maxNotes = parseInt(document.getElementById('crawl-max-items').value) || 50;

    const btn = document.getElementById('btn-crawl');
    btn.disabled = true;
    btn.innerHTML = '<span>正在启动...</span>';
    try {
        const res = await api('/crawl', {
            method: 'POST',
            body: JSON.stringify({ keywords, platforms, max_notes: maxNotes })
        });
        if (res.code === 200) {
            toast('爬取任务已启动', 'success');
            document.getElementById('crawl-status-badge').textContent = 'RUNNING';
            document.getElementById('crawl-log').innerHTML = '';
            _loggedPlatforms.clear();
            _loggedCrawlWarnings.clear();
            addCrawlLog('爬取任务启动，关键词: ' + keywords.join(', '), 'info');
            if (useAllPlatforms) addCrawlLog('未选择具体平台，默认启用全平台采集投影。', 'info');
            pollCrawlStatus();
        } else {
            toast(res.message, 'error');
        }
    } catch (e) {
        toast('请求失败: ' + e.message, 'error');
    }
    btn.disabled = false;
    btn.innerHTML = '<span>开始爬取</span><span class="btn-pulse"></span>';
}

function pollCrawlStatus() {
    if (_crawlPolling) clearInterval(_crawlPolling);
    _crawlPolling = setInterval(async () => {
        try {
            const res = await api('/crawl/status');
            if (res.code !== 200) return;
            const d = res.data;
            document.getElementById('crawl-done').textContent = `${d.completed_platforms || 0}/${d.total_platforms || 0}`;
            document.getElementById('crawl-notes').textContent = d.total_notes || 0;
            document.getElementById('crawl-comments').textContent = d.total_comments || 0;
            document.getElementById('crawl-current').textContent = d.current_platform || '—';
            const pct = d.total_platforms > 0 ? Math.round((d.completed_platforms / d.total_platforms) * 100) : 0;
            document.getElementById('crawl-progress-bar').style.width = pct + '%';
            document.getElementById('crawl-status-badge').textContent =
                d.status === 'running' ? 'RUNNING' : d.status === 'completed' ? 'COMPLETED' : 'ERROR';
            (d.warnings || []).forEach(warning => {
                if (!_loggedCrawlWarnings.has(warning)) {
                    _loggedCrawlWarnings.add(warning);
                    addCrawlLog(warning, 'info');
                }
            });
            // 已完成平台日志
            if (d.platform_results) {
                for (const [pid, result] of Object.entries(d.platform_results)) {
                    if (!_loggedPlatforms.has(pid)) {
                        _loggedPlatforms.add(pid);
                        const meta = PLATFORMS.find(m => m.id === pid);
                        if (result.success) {
                            const modeText = result.demo_mode ? '演示投影' : '真实采集';
                            addCrawlLog(`✓ ${meta?.name || pid} 完成(${modeText}): ${result.notes_count}条内容, ${result.comments_count}条评论`, 'success');
                        } else {
                            addCrawlLog(`✗ ${meta?.name || pid} 失败: ${result.error || '未知错误'}`, 'error');
                        }
                    }
                }
            }
            if (d.status === 'completed' || d.status === 'error') {
                clearInterval(_crawlPolling);
                _crawlPolling = null;
                toast(d.status === 'completed' ? '爬取任务完成' : '爬取任务出错', d.status === 'completed' ? 'success' : 'error');
                loadDataCounts();
            }
        } catch (e) { /* ignore */ }
    }, 2000);
}

function addCrawlLog(msg, type = 'info') {
    const el = document.createElement('div');
    el.className = `crawl-log-entry ${type}`;
    el.textContent = `[${new Date().toLocaleTimeString()}] ${msg}`;
    document.getElementById('crawl-log').appendChild(el);
    el.scrollIntoView({ behavior: 'smooth' });
}

// ── 页面初始化 ──
document.addEventListener('DOMContentLoaded', () => {
    initParticles();
    initPlatformChart();
    updateRadarChart(0, 0, 0, 0);
    loadPlatforms();
    loadDataCounts();
    fetchLatestTask();

    window.addEventListener('resize', () => {
        Object.values(state.charts).forEach(c => c?.resize());
    });
});
