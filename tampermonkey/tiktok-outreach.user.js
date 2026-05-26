// ==UserScript==
// @name         TikTok Shop Creator Outreach
// @namespace    https://daren-project.local
// @version      0.2.0
// @description  TikTok Shop 达人筛选建联自动化 - 全功能版
// @author       Coin
// @match        https://seller.tiktok.com/*
// @match        https://*.tiktokshop.com/*
// @match        https://affiliate.tiktok.com/*
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_addStyle
// @connect      127.0.0.1
// ==/UserScript==

(function () {
    'use strict';

    const API = 'http://127.0.0.1:8741';
    const CHANNEL = 'tk-outreach-channel';
    const PANEL_ID = 'tk-outreach-panel';
    const SCAN_KEY = 'tk_scan_state';

    // ── Page detection ─────────────────────────────────────────
    const PAGE = {
        isSquare: /creator.*square|square.*creator|creator.*search|creator.*discover|creator\b|creators\b/i.test(location.href),
        isDetail: /creator\/\d+|creator\/detail|creator-detail/i.test(location.href),
        isMessages: /message|im|chat|inbox/i.test(location.href),
    };

    // ── API ────────────────────────────────────────────────────
    function api(method, path, body) {
        return new Promise((resolve, reject) => {
            GM_xmlhttpRequest({
                method, url: API + path,
                headers: { 'Content-Type': 'application/json' },
                data: body ? JSON.stringify(body) : undefined,
                timeout: 30000,
                onload: r => { try { resolve(JSON.parse(r.responseText)); } catch (e) { reject(e); } },
                onerror: reject,
            });
        });
    }

    // ── Selector loading ───────────────────────────────────────
    let SELECTORS = null;
    async function loadSelectors() {
        if (SELECTORS) return SELECTORS;
        try {
            // Fetch from backend
            const resp = await new Promise((resolve) => {
                GM_xmlhttpRequest({
                    method: 'GET', url: API + '/api/config',
                    onload: r => resolve(JSON.parse(r.responseText)),
                    onerror: () => resolve(null),
                });
            });
            // Hardcoded fallbacks for now - can be overridden via API
            SELECTORS = {
                square: {
                    creatorCard: '[class*="creator-card"], [class*="creatorCard"], [class*="creator-item"], [class*="creatorItem"], a[href*="/creator/"]',
                    creatorLink: 'a[href*="/creator/"]',
                    creatorName: '[class*="creator-name"], [class*="creatorName"], [class*="name"]',
                },
                detail: {
                    atUsername: '[class*="handle"], [class*="username"], [class*="creator-name"]',
                    monthlyGmv: '[class*="monthly-gmv"], [class*="gmv"], [class*="revenue"]',
                    gmvChart: '[class*="chart"] [class*="value"], [class*="data-point"], [class*="gmv"] [class*="value"]',
                    followerChart: '[class*="follower"] [class*="value"], [class*="chart-follower"] [class*="value"]',
                    playChart: '[class*="play"] [class*="value"], [class*="chart-play"] [class*="value"]',
                },
                messages: {
                    messageList: '[class*="message-list"], [class*="chat-list"], [class*="conversation"]',
                    messageText: '[class*="message-text"], [class*="msg-content"], [class*="text"]',
                    input: 'textarea, [contenteditable="true"], [class*="input"] [contenteditable]',
                    sendBtn: 'button[class*="send"], button[class*="submit"], [class*="send-btn"]',
                },
            };
        } catch (e) {
            console.error('[TK] Failed to load selectors:', e);
        }
        return SELECTORS;
    }

    // ── Scraper ────────────────────────────────────────────────
    async function scrapeDetailPage() {
        const s = (await loadSelectors()).detail;

        // Find @username - try multiple strategies
        let username = '';
        const selectors = [s.atUsername, '[class*="handle"]', '[class*="@"]', 'a[href*="tiktok.com/@"]'];
        for (const sel of selectors) {
            try {
                const el = document.querySelector(sel);
                if (el) {
                    let t = el.textContent.trim();
                    t = t.startsWith('@') ? t.slice(1) : t;
                    if (t && t.length < 30 && /^[a-zA-Z0-9_.-]+$/.test(t)) {
                        username = t;
                        break;
                    }
                }
            } catch (e) {}
        }
        if (!username) {
            // Last resort: find @mention in page text
            const match = document.body.innerText.match(/@([a-zA-Z0-9_.]{2,30})/);
            if (match) username = match[1];
        }

        // Extract chart data points
        function extractNumbers(sel) {
            try {
                const els = document.querySelectorAll(sel);
                if (els.length >= 10) {
                    return Array.from(els).map(el => {
                        const n = parseFloat(el.textContent.replace(/[^0-9.]/g, ''));
                        return isNaN(n) ? 0 : n;
                    });
                }
            } catch (e) {}
            return [];
        }

        const gmvData = extractNumbers(s.gmvChart);
        const followerData = extractNumbers(s.followerChart);
        const playData = extractNumbers(s.playChart);

        // Monthly GMV
        let monthlyGmv = 0;
        try {
            const el = document.querySelector(s.monthlyGmv);
            if (el) monthlyGmv = parseFloat(el.textContent.replace(/[^0-9.]/g, '')) || 0;
        } catch (e) {}
        if (!monthlyGmv && gmvData.length > 0) {
            monthlyGmv = gmvData.reduce((a, b) => a + b, 0);
        }

        return {
            username,
            profile_url: location.href,
            monthly_gmv: monthlyGmv,
            daily_gmv: gmvData,
            follower_trend: followerData,
            daily_plays: playData,
            raw_shop_data: { url: location.href, timestamp: Date.now() },
        };
    }

    // ── Detail Page: Auto-scrape card ──────────────────────────
    async function showDetailResult() {
        // Check if we're part of an active scan
        const scanState = JSON.parse(GM_getValue(SCAN_KEY, '{}'));
        if (!scanState.active) return;

        const data = await scrapeDetailPage();
        if (!data.username || !data.daily_gmv.length) {
            updateScanStatus('SKIP: data extraction failed');
            return;
        }

        // Show floating result card
        let card = document.getElementById('tk-result-card');
        if (!card) {
            card = document.createElement('div');
            card.id = 'tk-result-card';
            card.style.cssText = 'position:fixed;top:20px;right:20px;z-index:99999;background:#fff;border-radius:12px;box-shadow:0 8px 40px rgba(0,0,0,.18);padding:16px;width:320px;font-family:-apple-system,sans-serif;font-size:13px;';
            document.body.appendChild(card);
        }

        card.innerHTML = '<div style="text-align:center;color:#888">Analyzing...</div>';

        try {
            const result = await api('POST', '/api/evaluate-round1', data);
            const color = result.passed ? '#52c41a' : '#ff4d4f';
            card.innerHTML = `
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                    <strong>@${data.username}</strong>
                    <span style="cursor:pointer;font-size:18px" onclick="this.parentElement.parentElement.remove()">x</span>
                </div>
                <div style="font-size:24px;font-weight:700;color:${color};margin-bottom:4px">
                    ${result.passed ? 'PASS' + (result.level ? ' (' + result.level + ')' : '') : 'FAIL'}
                </div>
                <div style="color:#888;font-size:12px">${result.reason || ''}</div>
                <div style="color:#aaa;font-size:11px;margin-top:4px">GMV: £${data.monthly_gmv}</div>
            `;

            // Notify parent scan window via BroadcastChannel
            const bc = new BroadcastChannel(CHANNEL);
            bc.postMessage({ type: 'scraped', username: data.username, result });
            bc.close();
        } catch (e) {
            card.innerHTML = `<div style="color:#ff4d4f">Backend error: ${e.message}</div>`;
        }

        // Auto-close after delay
        setTimeout(() => {
            const c = document.getElementById('tk-result-card');
            if (c) c.remove();
            // If opened by scanner, close tab
            if (scanState.active && window.opener) {
                window.close();
            }
        }, 3000);
    }

    // ── Square Page: Scan button + traversal ────────────────────
    function injectScanUI() {
        let scanBar = document.getElementById('tk-scan-bar');
        if (scanBar) return;

        scanBar = document.createElement('div');
        scanBar.id = 'tk-scan-bar';
        scanBar.style.cssText = 'position:fixed;bottom:80px;right:20px;z-index:99998;background:#fff;border-radius:12px;box-shadow:0 4px 24px rgba(0,0,0,.15);padding:12px 16px;font-family:-apple-system,sans-serif;font-size:13px;display:flex;align-items:center;gap:10px;';
        scanBar.innerHTML = `
            <button id="tk-start-scan" style="background:#fe2c55;color:#fff;border:none;padding:8px 16px;border-radius:8px;cursor:pointer;font-weight:600;font-size:13px">开始地毯式扫描</button>
            <button id="tk-stop-scan" style="background:#f0f0f0;color:#333;border:none;padding:8px 16px;border-radius:8px;cursor:pointer;font-size:13px;display:none">停止</button>
            <span id="tk-scan-status" style="color:#888;font-size:12px"></span>
        `;
        document.body.appendChild(scanBar);

        document.getElementById('tk-start-scan').addEventListener('click', startScan);
        document.getElementById('tk-stop-scan').addEventListener('click', stopScan);
    }

    let scanActive = false;
    let scanStopRequested = false;
    let scanChannel = null;

    async function startScan() {
        scanActive = true;
        scanStopRequested = false;

        GM_setValue(SCAN_KEY, JSON.stringify({ active: true, startedAt: Date.now() }));

        document.getElementById('tk-start-scan').style.display = 'none';
        document.getElementById('tk-stop-scan').style.display = '';
        updateScanStatus('Collecting creator list...');

        const s = (await loadSelectors()).square;

        // Collect all creator links from current page
        const links = [];
        document.querySelectorAll(s.creatorCard).forEach(card => {
            const a = card.querySelector('a[href*="/creator/"]') || card.closest('a[href*="/creator/"]');
            if (a && a.href && !links.includes(a.href)) links.push(a.href);
        });

        if (!links.length) {
            updateScanStatus('No creators found on this page! Check selectors.');
            stopScan();
            return;
        }

        updateScanStatus(`Found ${links.length} creators. Starting traversal...`);

        // Set up channel
        scanChannel = new BroadcastChannel(CHANNEL);
        let completedIdx = -1;

        scanChannel.onmessage = (e) => {
            if (e.data.type === 'scraped') {
                completedIdx++;
                updateScanStatus(`[${completedIdx + 1}/${links.length}] @${e.data.username}: ${e.data.result.passed ? 'PASS' : 'FAIL'}`);
            }
        };

        for (let i = 0; i < links.length; i++) {
            if (scanStopRequested) break;

            const url = links[i];
            updateScanStatus(`[${i + 1}/${links.length}] Opening...`);

            // Open detail page
            const tab = window.open(url, 'tk_scan_tab');

            // Wait for scraping to complete (page auto-scrapes via showDetailResult)
            await sleep(5000 + Math.random() * 4000);

            // Close tab if still open
            if (tab && !tab.closed) {
                tab.close();
            }

            // Batch break
            if ((i + 1) % 25 === 0) {
                updateScanStatus(`Break 5 min (${i + 1}/${links.length} done)`);
                await sleep(300000); // 5 min
            }
        }

        scanChannel.close();
        scanChannel = null;
        GM_setValue(SCAN_KEY, JSON.stringify({ active: false }));
        updateScanStatus(`Done! ${links.length} creators processed.`);
        document.getElementById('tk-start-scan').style.display = '';
        document.getElementById('tk-stop-scan').style.display = 'none';
        scanActive = false;
    }

    function stopScan() {
        scanStopRequested = true;
        GM_setValue(SCAN_KEY, JSON.stringify({ active: false }));
        updateScanStatus('Stopped.');
        document.getElementById('tk-start-scan').style.display = '';
        document.getElementById('tk-stop-scan').style.display = 'none';
        scanActive = false;
    }

    function updateScanStatus(msg) {
        const el = document.getElementById('tk-scan-status');
        if (el) el.textContent = msg;
        console.log('[TK Scan]', msg);
    }

    function sleep(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }

    // ── Messages Page: Auto-reply ──────────────────────────────
    let lastProcessedMessages = new Set();

    async function checkNewMessages() {
        const s = (await loadSelectors()).messages;
        const container = document.querySelector(s.messageList);
        if (!container) return;

        const items = container.querySelectorAll('[class*="message-item"], [class*="msg"], [class*="bubble"]');
        for (const item of items) {
            const text = (item.querySelector(s.messageText) || item).textContent.trim();
            if (!text || text.length < 3 || lastProcessedMessages.has(text)) continue;
            lastProcessedMessages.add(text);

            try {
                const result = await api('POST', '/api/messages/received', { creator_id: 0, content: text });
                if (result.match && result.match.scene !== 'none') {
                    // Auto-fill reply
                    const input = document.querySelector(s.input);
                    if (input) {
                        input.focus();
                        if (input.isContentEditable) {
                            input.textContent = result.match.suggested_reply;
                        } else {
                            input.value = result.match.suggested_reply;
                        }
                        // Trigger input event
                        input.dispatchEvent(new Event('input', { bubbles: true }));

                        // Auto-send if intent is positive
                        if (result.intent?.intent === 'positive') {
                            setTimeout(() => {
                                const sendBtn = document.querySelector(s.sendBtn);
                                if (sendBtn) sendBtn.click();
                            }, 500);
                        }
                    }
                }
            } catch (e) {
                console.error('[TK] Auto-reply error:', e);
            }
        }
    }

    // ── Panel ──────────────────────────────────────────────────
    function createPanel() {
        if (document.getElementById(PANEL_ID)) return;
        const panel = document.createElement('div');
        panel.id = PANEL_ID;
        panel.innerHTML = `
            <style>
                #tk-outreach-panel { position:fixed; bottom:20px; right:20px; z-index:99999; font-family:-apple-system,sans-serif; font-size:13px; }
                #tk-outreach-panel .panel-main { display:none; width:420px; max-height:580px; background:#fff; border-radius:12px; box-shadow:0 8px 40px rgba(0,0,0,.18); overflow:hidden; }
                #tk-outreach-panel.open .panel-main { display:flex; flex-direction:column; }
                #tk-outreach-panel .panel-header { background:#fe2c55; color:#fff; padding:12px 16px; display:flex; justify-content:space-between; align-items:center; flex-shrink:0; }
                #tk-outreach-panel .panel-header h3 { margin:0; font-size:15px; }
                #tk-outreach-panel .panel-tabs { display:flex; background:#f8f8f8; border-bottom:1px solid #eee; flex-shrink:0; }
                #tk-outreach-panel .panel-tabs button { flex:1; padding:8px 4px; border:none; background:none; cursor:pointer; font-size:11px; color:#666; }
                #tk-outreach-panel .panel-tabs button.active { color:#fe2c55; border-bottom:2px solid #fe2c55; font-weight:600; }
                #tk-outreach-panel .panel-body { padding:12px; overflow-y:auto; flex:1; }
                #tk-outreach-panel .toggle-btn { width:44px; height:44px; border-radius:50%; background:#fe2c55; color:#fff; border:none; cursor:pointer; font-size:20px; box-shadow:0 4px 12px rgba(254,44,85,.4); }
                #tk-outreach-panel.open .toggle-btn { display:none; }
                #tk-outreach-panel .card { background:#f9f9f9; border-radius:8px; padding:10px; margin-bottom:8px; border-left:3px solid #fe2c55; }
                #tk-outreach-panel .card .title { font-weight:600; margin-bottom:4px; display:flex; align-items:center; gap:6px; }
                #tk-outreach-panel .card .meta { color:#888; font-size:11px; }
                #tk-outreach-panel .badge { display:inline-block; padding:2px 6px; border-radius:4px; font-size:10px; font-weight:600; }
                #tk-outreach-panel .badge-a { background:#ffd700;color:#333; }
                #tk-outreach-panel .badge-b { background:#c0c0c0;color:#333; }
                #tk-outreach-panel .badge-c { background:#cd7f32;color:#fff; }
                #tk-outreach-panel .badge-d { background:#666;color:#fff; }
                #tk-outreach-panel .btn { padding:5px 10px; border:none; border-radius:5px; cursor:pointer; font-size:11px; font-weight:500; margin:2px; }
                #tk-outreach-panel .btn-primary { background:#fe2c55; color:#fff; }
                #tk-outreach-panel .btn-danger { background:#ff4d4f; color:#fff; }
                #tk-outreach-panel .btn-success { background:#52c41a; color:#fff; }
                #tk-outreach-panel .btn-default { background:#f0f0f0; color:#333; }
                #tk-outreach-panel input { box-sizing:border-box; }
            </style>
            <div class="panel-main">
                <div class="panel-header">
                    <h3>TikTok Outreach</h3>
                    <span id="tk-panel-close" style="cursor:pointer;font-size:18px">&times;</span>
                </div>
                <div class="panel-tabs">
                    <button data-tab="dashboard" class="active">概览</button>
                    <button data-tab="pending">待审核</button>
                    <button data-tab="approved">已审核</button>
                    <button data-tab="samples">样品</button>
                    <button data-tab="templates">话术</button>
                    <button data-tab="settings">设置</button>
                </div>
                <div class="panel-body" id="tk-panel-content">Loading...</div>
            </div>
            <button class="toggle-btn" id="tk-toggle-btn">T</button>
        `;
        document.body.appendChild(panel);

        document.getElementById('tk-toggle-btn').addEventListener('click', () => {
            document.getElementById(PANEL_ID).classList.add('open');
            renderTab('dashboard');
        });
        document.getElementById('tk-panel-close').addEventListener('click', () => {
            document.getElementById(PANEL_ID).classList.remove('open');
        });

        panel.querySelectorAll('.panel-tabs button').forEach(btn => {
            btn.addEventListener('click', () => {
                panel.querySelectorAll('.panel-tabs button').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                renderTab(btn.dataset.tab);
            });
        });
    }

    async function renderTab(tab) {
        const content = document.getElementById('tk-panel-content');
        if (!content) return;
        try {
            switch (tab) {
                case 'dashboard': content.innerHTML = await renderDashboard(); break;
                case 'pending': content.innerHTML = await renderPending(); break;
                case 'approved': content.innerHTML = await renderApproved(); break;
                case 'samples': content.innerHTML = await renderSamples(); break;
                case 'templates': content.innerHTML = await renderTemplates(); break;
                case 'settings': content.innerHTML = await renderSettings(); break;
            }
        } catch (e) {
            content.innerHTML = '<p style="color:#ff4d4f">Cannot connect to backend. Run: python3 -m uvicorn app.main:app --port 8741</p>';
        }
    }

    async function renderDashboard() {
        const pending = await api('GET', '/api/creators/pending-review');
        const approved = await api('GET', '/api/creators/approved');
        const bl = await api('GET', '/api/blacklist');
        return `
            <div style="text-align:center;padding:16px 0">
                <div style="font-size:36px;font-weight:700;color:#fe2c55">${Array.isArray(pending) ? pending.length : 0}</div>
                <div style="color:#888">待审核达人</div>
            </div>
            <div class="card" style="border-left-color:#52c41a">
                <div class="title">已审核通过: ${Array.isArray(approved) ? approved.length : 0}</div>
            </div>
            <div class="card" style="border-left-color:#666">
                <div class="title">淘汰库: ${Array.isArray(bl) ? bl.length : 0}</div>
            </div>
            <p style="color:#888;font-size:11px;text-align:center;margin-top:12px">
                ${PAGE.isSquare ? '在达人广场页面，点击右下角"开始地毯式扫描"' : '前往达人广场开始筛选'}
            </p>`;
    }

    async function renderPending() {
        const creators = await api('GET', '/api/creators/pending-review');
        if (!Array.isArray(creators) || !creators.length) return '<p style="color:#888;text-align:center">暂无待审核达人</p>';
        return creators.map(c => `
            <div class="card">
                <div class="title">@${c.username} <span class="badge badge-${(c.level || 'd').toLowerCase()}">${c.level || '?'}</span></div>
                <div class="meta">GMV: £${c.monthly_gmv || 0} | 播放均: ${c.video_avg_play ? c.video_avg_play.toFixed(0) : '-'}</div>
                <div style="margin-top:6px">
                    <button class="btn btn-success" onclick="window._tkApprove(${c.id})">通过</button>
                    <button class="btn btn-danger" onclick="window._tkReject(${c.id})">淘汰</button>
                </div>
            </div>`).join('');
    }

    async function renderApproved() {
        const creators = await api('GET', '/api/creators/approved');
        if (!Array.isArray(creators) || !creators.length) return '<p style="color:#888;text-align:center">暂无已审核达人</p>';
        return `
            <button class="btn btn-primary" style="width:100%;margin-bottom:8px;padding:8px" onclick="window._tkBatchContact()">一键批量发私信 (${creators.length})</button>
            ${creators.map(c => `
            <div class="card" style="border-left-color:#52c41a">
                <div class="title">@${c.username} <span class="badge badge-${(c.level || 'd').toLowerCase()}">${c.level || '?'}</span></div>
                <div class="meta">审核于: ${c.reviewed_at || '-'}</div>
            </div>`).join('')}`;
    }

    async function renderSamples() {
        const samples = await api('GET', '/api/samples/pending-check');
        if (!Array.isArray(samples) || !samples.length) return '<p style="color:#888;text-align:center">暂无待检查样品</p>';
        return samples.map(s => `
            <div class="card">
                <div class="title">@${s.username}</div>
                <div class="meta">产品: ${s.product_name || '-'} | 寄出: ${s.created_at || '-'}</div>
                <div style="margin-top:6px">
                    <button class="btn btn-success" onclick="window._tkMarkDelivered(${s.id})">已签收</button>
                    <button class="btn btn-default" onclick="window._tkMarkShipping(${s.id})">运送中</button>
                </div>
            </div>`).join('');
    }

    async function renderTemplates() {
        const temps = await api('GET', '/api/templates');
        if (!Array.isArray(temps)) return '<p style="color:#888">加载失败</p>';
        return temps.map(t => `
            <div class="card">
                <div class="title">${t.scene}</div>
                <div class="meta" style="margin-bottom:4px">${t.content}</div>
                <button class="btn btn-default" onclick="window._tkEditTemplate('${t.scene}', '${t.content.replace(/'/g, "\\'")}')">编辑</button>
            </div>`).join('');
    }

    async function renderSettings() {
        const config = await api('GET', '/api/config');
        return `
            <label style="font-size:12px;color:#666">每日最低播放量</label>
            <input id="cfg-play-min" value="${config.daily_play_min || 3000}" style="width:100%;padding:6px;margin:4px 0 12px;border:1px solid #ddd;border-radius:4px">
            <label style="font-size:12px;color:#666">20视频平均播放量阈值</label>
            <input id="cfg-video-avg" value="${config.video_avg_play_min || 5000}" style="width:100%;padding:6px;margin:4px 0 12px;border:1px solid #ddd;border-radius:4px">
            <label style="font-size:12px;color:#666">每日最低GMV</label>
            <input id="cfg-gmv-min" value="${config.daily_gmv_min || 0}" style="width:100%;padding:6px;margin:4px 0 12px;border:1px solid #ddd;border-radius:4px">
            <label style="font-size:12px;color:#666">粉丝下跌容忍天数</label>
            <input id="cfg-fan-tolerance" value="${config.fan_drop_tolerance || 0}" style="width:100%;padding:6px;margin:4px 0 12px;border:1px solid #ddd;border-radius:4px">
            <button class="btn btn-primary" style="width:100%;padding:8px" onclick="window._tkSaveSettings()">保存设置</button>`;
    }

    // ── Global actions ─────────────────────────────────────────
    window._tkApprove = async function (id) {
        await api('POST', `/api/creators/${id}/approve`);
        renderTab('pending');
    };
    window._tkReject = async function (id) {
        const reason = prompt('淘汰原因（可选）:');
        await api('POST', `/api/creators/${id}/reject`, { reason: reason || '' });
        renderTab('pending');
    };
    window._tkBatchContact = async function () {
        const approved = await api('GET', '/api/creators/approved');
        if (!approved.length) return alert('没有已审核的达人');
        if (!confirm(`对 ${approved.length} 个达人批量标记已联系？`)) return;
        for (const c of approved) {
            await api('POST', `/api/creators/${c.id}/mark-contacted`);
        }
        alert(`已标记 ${approved.length} 个达人`);
        renderTab('approved');
    };
    window._tkMarkDelivered = async function (sampleId) {
        await api('POST', `/api/samples/${sampleId}/check-result`, { status: 'delivered', problem: '' });
        renderTab('samples');
    };
    window._tkMarkShipping = async function (sampleId) {
        const problem = prompt('物流备注:');
        await api('POST', `/api/samples/${sampleId}/check-result`, { status: 'still_shipping', problem: problem || '' });
        renderTab('samples');
    };
    window._tkEditTemplate = async function (scene, oldContent) {
        const content = prompt('编辑话术:', oldContent);
        if (!content) return;
        await api('POST', '/api/templates', { scene, content, tone: 'casual_friendly' });
        renderTab('templates');
    };
    window._tkSaveSettings = async function () {
        const items = [
            ['cfg-play-min', 'daily_play_min'],
            ['cfg-video-avg', 'video_avg_play_min'],
            ['cfg-gmv-min', 'daily_gmv_min'],
            ['cfg-fan-tolerance', 'fan_drop_tolerance'],
        ];
        for (const [elId, key] of items) {
            const val = document.getElementById(elId)?.value;
            if (val !== undefined) await api('POST', '/api/config', { key, value: val });
        }
        alert('Settings saved');
    };

    // ── Init ───────────────────────────────────────────────────
    async function init() {
        createPanel();

        // Keyboard shortcut
        document.addEventListener('keydown', (e) => {
            if (e.ctrlKey && e.shiftKey && e.key === 'T') {
                const panel = document.getElementById(PANEL_ID);
                panel.classList.toggle('open');
                if (panel.classList.contains('open')) renderTab('dashboard');
            }
        });

        // Page-specific behavior
        if (PAGE.isSquare) {
            injectScanUI();
        }

        if (PAGE.isDetail) {
            setTimeout(showDetailResult, 2000); // Wait for page to render
        }

        if (PAGE.isMessages) {
            setInterval(checkNewMessages, 10000); // Poll every 10s
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
