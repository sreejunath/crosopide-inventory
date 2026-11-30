/**
 * Crosop Detective - Mobile Surveillance App Logic
 * Designed for College Chairman & Management Authorities
 */

let currentTab = 'dashboard';
let storeKeeperPhone = '+91 9876543210';
let storeKeeperName = 'Store Keeper';
let refreshInterval = null;
let mobileRecentSales = [];
let mobileFeedFilter = 'ALL';
let mobileStaffData = [];
let mobileStaffTimer = null;
let currentMobileInstitutionId = localStorage.getItem('crosop_mobile_inst') || 'all';
let mobileProfitPreset = 'month';
let lastInstitutionsSig = '';
// Chairman web session stays ONLY in RAM (never persisted), so login is required on every visit/refresh
let chairmanAuthToken = null;
let chairmanUser = null;

async function chairmanFetch(url, options = {}) {
    const opts = { ...options };
    const headers = { ...(options.headers || {}) };
    if (chairmanAuthToken) {
        headers['X-Auth-Token'] = chairmanAuthToken;
    }
    opts.headers = headers;
    const res = await fetch(url, opts);
    if ((res.status === 401 || res.status === 403) && chairmanAuthToken) {
        forceShowChairmanLogin('Session expired or unauthorized. Please sign in again.');
    }
    return res;
}

function forceShowChairmanLogin(errorMsg = '') {
    chairmanAuthToken = null;
    chairmanUser = null;
    if (refreshInterval) {
        clearInterval(refreshInterval);
        refreshInterval = null;
    }
    const shell = document.getElementById('chairman-app-shell');
    const auth = document.getElementById('chairman-auth-screen');
    if (shell) shell.style.display = 'none';
    if (auth) auth.style.display = 'flex';
    const errEl = document.getElementById('chairman-login-error');
    if (errEl) {
        errEl.style.display = errorMsg ? 'block' : 'none';
        errEl.textContent = errorMsg || '';
    }
    const uEl = document.getElementById('chairman-login-user');
    const pEl = document.getElementById('chairman-login-pass');
    if (pEl) pEl.value = '';
    if (uEl) uEl.focus();
}

function startChairmanPolling() {
    if (refreshInterval) clearInterval(refreshInterval);
    refreshInterval = setInterval(() => {
        if (!chairmanAuthToken) return;
        if (currentTab === 'dashboard') loadDashboard();
        else if (currentTab === 'staffhistory') loadMobileDedicatedStaffHistory();
        else if (currentTab === 'cashupi') loadMobileCashUpi();
        else if (currentTab === 'transactions') loadTransactions();
        else if (currentTab === 'paper') loadPaperAudit();
        else if (currentTab === 'stock') loadStock();
        else if (currentTab === 'requests') loadRequests();
    }, 1000);
}

async function handleChairmanLogin(e) {
    e.preventDefault();
    const u = document.getElementById('chairman-login-user').value.trim();
    const p = document.getElementById('chairman-login-pass').value.trim();
    const errEl = document.getElementById('chairman-login-error');
    const btn = document.getElementById('chairman-login-btn');
    if (errEl) errEl.style.display = 'none';
    if (btn) btn.disabled = true;

    try {
        const res = await fetch('/api/auth/chairman-login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username: u, password: p, client_type: 'chairman_web' })
        });
        const data = await res.json();
        if (!data.success || !data.token) {
            if (errEl) {
                errEl.style.display = 'block';
                errEl.textContent = data.error || 'Invalid Chairman credentials';
            }
            return;
        }
        chairmanAuthToken = data.token;
        chairmanUser = data.user;
        document.getElementById('chairman-login-pass').value = '';

        const lbl = document.getElementById('chairman-session-label');
        if (lbl && chairmanUser) {
            lbl.textContent = `${chairmanUser.full_name || chairmanUser.username} (${(chairmanUser.role || '').toUpperCase()})`;
        }

        document.getElementById('chairman-auth-screen').style.display = 'none';
        document.getElementById('chairman-app-shell').style.display = 'block';

        loadAllData();
        loadAppVersionInfo();
        startChairmanPolling();
    } catch (err) {
        if (errEl) {
            errEl.style.display = 'block';
            errEl.textContent = 'Connection error: ' + err.message;
        }
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function handleChairmanLogout() {
    if (chairmanAuthToken) {
        try {
            await fetch('/api/auth/chairman-logout', {
                method: 'POST',
                headers: { 'X-Auth-Token': chairmanAuthToken }
            });
        } catch (_) {}
    }
    forceShowChairmanLogin('');
}

function populateMobileInstituteSwitcher(institutions) {
    const sel = document.getElementById('mob-institute-select');
    if (!sel) return;
    const sig = (institutions || []).map(i => `${i.id}:${i.code}:${i.name}:${i.organization_name || ''}`).join('|');
    if (sig !== lastInstitutionsSig) {
        lastInstitutionsSig = sig;
        let html = `<option value="all" style="color: #0F172A;">🌐 All Institutes (Total Consolidated)</option>`;
        if (institutions && institutions.length > 0) {
            const byOrg = {};
            institutions.forEach(inst => {
                const orgLabel = inst.organization_name || 'Organization';
                if (!byOrg[orgLabel]) byOrg[orgLabel] = [];
                byOrg[orgLabel].push(inst);
            });
            Object.keys(byOrg).forEach(orgLabel => {
                html += `<optgroup label="🏢 ${orgLabel}" style="color: #1E3A8A;">`;
                byOrg[orgLabel].forEach(inst => {
                    html += `<option value="${inst.id}" style="color: #0F172A;">🏛️ ${inst.code}: ${inst.name}</option>`;
                });
                html += `</optgroup>`;
            });
        }
        sel.innerHTML = html;
    }
    if (currentMobileInstitutionId && sel.querySelector(`option[value="${currentMobileInstitutionId}"]`)) {
        if (sel.value !== currentMobileInstitutionId) sel.value = currentMobileInstitutionId;
    } else {
        sel.value = 'all';
        currentMobileInstitutionId = 'all';
    }
}

function handleMobileInstituteChange(val) {
    currentMobileInstitutionId = val;
    localStorage.setItem('crosop_mobile_inst', val);
    loadAllData();
    if (currentTab === 'stock') loadStock();
    else if (currentTab === 'staffhistory') loadMobileDedicatedStaffHistory();
    else if (currentTab === 'cashupi') loadMobileCashUpi();
    else if (currentTab === 'transactions') loadTransactions();
    else if (currentTab === 'paper') loadPaperAudit();
    else if (currentTab === 'requests') loadRequests();
}

function runMobileSplashScreen(onDone) {
    const splash = document.getElementById('splash-screen');
    const bar = document.getElementById('splash-bar-fill');
    const statusText = document.getElementById('splash-status-text');
    if (!splash) {
        if (onDone) onDone();
        return;
    }
    setTimeout(() => {
        if (bar) bar.style.width = '40%';
        if (statusText) statusText.textContent = 'Connecting Multi-Institute Databases...';
    }, 350);
    setTimeout(() => {
        if (bar) bar.style.width = '78%';
        if (statusText) statusText.textContent = 'Syncing Sales, Net Profit & Paper Audits...';
    }, 800);
    setTimeout(() => {
        if (bar) bar.style.width = '100%';
        if (statusText) statusText.textContent = 'Ready • Launching Crosop Detective...';
    }, 1250);
    setTimeout(() => {
        splash.classList.add('splash-fade-out');
        setTimeout(() => {
            splash.style.display = 'none';
            if (onDone) onDone();
        }, 450);
    }, 1650);
}

document.addEventListener('DOMContentLoaded', () => {
    initSettings();
    bindEvents();
    runMobileSplashScreen(() => {
        forceShowChairmanLogin('');
    });
});

async function loadAppVersionInfo() {
    try {
        const res = await fetch('/api/app/version');
        const d = await res.json();
        const verEl = document.getElementById('mob-apk-version-text');
        const updEl = document.getElementById('mob-apk-updated-text');
        if (verEl) verEl.textContent = `v${d.latest_version} (${d.apk_size_mb} MB)`;
        if (updEl) updEl.textContent = d.last_updated || 'Available';
    } catch (_) {}
}

function initSettings() {
    const savedFont = localStorage.getItem('crosop_font_size') || 'font-large';
    setFontSize(savedFont);
}

function setFontSize(sizeClass) {
    document.body.classList.remove('font-standard', 'font-large', 'font-xlarge');
    document.body.classList.add(sizeClass);
    localStorage.setItem('crosop_font_size', sizeClass);

    document.querySelectorAll('.font-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.size === sizeClass);
    });
}

function bindEvents() {
    // Bottom nav tabs
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', (e) => {
            const tab = item.dataset.tab;
            switchTab(tab);
        });
    });

    // Font buttons
    document.querySelectorAll('.font-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            setFontSize(btn.dataset.size);
        });
    });

    // Date filters
    const transDate = document.getElementById('trans-date-filter');
    if (transDate) {
        transDate.valueAsDate = new Date();
        transDate.addEventListener('change', () => loadTransactions());
    }

    const paperDate = document.getElementById('paper-date-filter');
    if (paperDate) {
        paperDate.valueAsDate = new Date();
        paperDate.addEventListener('change', () => loadPaperAudit());
    }

    const stockFilter = document.getElementById('stock-filter');
    if (stockFilter) {
        stockFilter.addEventListener('change', () => loadStock());
    }
}

function switchTab(tabId) {
    currentTab = tabId;
    document.querySelectorAll('.nav-item').forEach(item => {
        item.classList.toggle('active', item.dataset.tab === tabId);
    });
    document.querySelectorAll('.nav-pill').forEach(pill => {
        pill.classList.toggle('active', pill.dataset.tab === tabId);
    });
    document.querySelectorAll('.chairman-top-nav .nav-pill').forEach(pill => {
        pill.classList.toggle('active', pill.dataset.tab === tabId);
    });

    document.querySelectorAll('.tab-pane').forEach(pane => {
        pane.classList.remove('active');
    });

    const activePane = document.getElementById(`tab-${tabId}`);
    if (activePane) {
        activePane.classList.add('active');
    }

    // Refresh data when entering tab
    if (tabId === 'dashboard') loadDashboard();
    else if (tabId === 'staffhistory') loadMobileDedicatedStaffHistory();
    else if (tabId === 'cashupi') loadMobileCashUpi();
    else if (tabId === 'transactions') loadTransactions();
    else if (tabId === 'paper') loadPaperAudit();
    else if (tabId === 'stock') loadStock();
    else if (tabId === 'requests') loadRequests();
}

function openStockFilter(filter) {
    switchTab('stock');
    const select = document.getElementById('stock-filter');
    if (select) {
        select.value = filter;
    }
    loadStock();
}

function updateKeeperCallButtons(name, phone) {
    const cleanPhone = (phone || '').trim();
    const cleanName = (name || '').trim();
    const isIndividual = currentMobileInstitutionId !== 'all';
    const hasKeeper = isIndividual && cleanName.length > 0;
    const hasPhone = isIndividual && cleanPhone.length > 0;

    storeKeeperName = cleanName;
    storeKeeperPhone = cleanPhone;

    const topCallBtn = document.getElementById('top-call-btn');
    if (topCallBtn) {
        topCallBtn.style.display = hasPhone ? 'inline-flex' : 'none';
        topCallBtn.href = hasPhone ? `tel:${cleanPhone}` : '#';
    }

    const callCard = document.getElementById('mob-keeper-call-card');
    if (callCard) {
        callCard.style.display = hasKeeper ? 'flex' : 'none';
    }

    const bigCallBtn = document.getElementById('big-call-btn');
    if (bigCallBtn) {
        if (hasPhone) {
            bigCallBtn.style.display = 'inline-block';
            bigCallBtn.href = `tel:${cleanPhone}`;
            bigCallBtn.innerHTML = `📞 Call ${cleanPhone}`;
        } else {
            bigCallBtn.style.display = 'none';
        }
    }

    const keeperNameEl = document.getElementById('store-keeper-display-name');
    if (keeperNameEl) {
        keeperNameEl.textContent = hasPhone ? `${cleanName} • ${cleanPhone}` : `${cleanName || 'Store Keeper'} (No phone assigned)`;
    }

    const settingsCard = document.getElementById('settings-keeper-card');
    if (settingsCard) {
        settingsCard.style.display = hasKeeper ? 'block' : 'none';
    }
    const settingsPhoneEl = document.getElementById('settings-keeper-phone');
    if (settingsPhoneEl) {
        settingsPhoneEl.textContent = hasPhone ? `${cleanName}: ${cleanPhone}` : `${cleanName}: No phone assigned`;
    }
    const settingsCallBtn = document.getElementById('settings-call-btn');
    if (settingsCallBtn) {
        settingsCallBtn.style.display = hasPhone ? 'inline-block' : 'none';
        settingsCallBtn.href = hasPhone ? `tel:${cleanPhone}` : '#';
    }
}

async function loadAllData() {
    await loadStatus();
    await loadDashboard();
}

async function loadStatus() {
    try {
        const url = `/api/status${currentMobileInstitutionId !== 'all' ? `?institution_id=${currentMobileInstitutionId}` : ''}`;
        const res = await chairmanFetch(url);
        const data = await res.json();
        updateKeeperCallButtons(data.store_keeper_name, data.store_keeper_phone);

        const collegeEl = document.getElementById('college-name-display');
        if (collegeEl) collegeEl.textContent = data.college_name;

        const timeStatusEl = document.getElementById('time-sync-status');
        if (timeStatusEl) {
            timeStatusEl.textContent = data.time_info.synced ? "Google Time Synced" : "Clock Offline";
        }
    } catch (err) {
        console.error("Status load failed", err);
    }
}

async function loadDashboard() {
    try {
        const url = `/api/dashboard${currentMobileInstitutionId !== 'all' ? `?institution_id=${currentMobileInstitutionId}` : ''}`;
        const res = await chairmanFetch(url);
        const data = await res.json();

        document.getElementById('dash-revenue').textContent = `₹${data.today_revenue.toLocaleString('en-IN')}`;
        document.getElementById('dash-trans').textContent = data.today_transactions;
        document.getElementById('dash-paper').textContent = `${data.total_paper_sheets_today} Sheets`;
        document.getElementById('dash-paper-sub').textContent = `Paid: ${data.copies_paid_count} | Official: ${data.copies_official_count}`;

        const profitEl = document.getElementById('dash-profit');
        if (profitEl) profitEl.textContent = `₹${(data.today_profit || 0).toLocaleString('en-IN')}`;
        const costEl = document.getElementById('dash-cost');
        if (costEl) costEl.textContent = `COGS & Paper: ₹${(data.today_cost || 0).toLocaleString('en-IN')}`;

        const staffValEl = document.getElementById('dash-staff-val');
        if (staffValEl) staffValEl.textContent = `₹${(data.today_staff_issues_value || 0).toLocaleString('en-IN')}`;
        const staffCntEl = document.getElementById('dash-staff-count');
        if (staffCntEl) staffCntEl.textContent = `${data.today_staff_issues_count || 0} Requisitions Today`;

        if (data.institutions) {
            populateMobileInstituteSwitcher(data.institutions);
        }
        updateKeeperCallButtons(data.store_keeper_name, data.store_keeper_phone);

        // Render Institute-Wise Sales & Profit Breakdown when All Institutes (Total) is selected
        const bdCard = document.getElementById('mob-inst-breakdown-card');
        const bdList = document.getElementById('mob-inst-breakdown-list');
        if (bdCard && bdList) {
            const showBreakdown = currentMobileInstitutionId === 'all' && data.institute_breakdown && data.institute_breakdown.length > 0;
            bdCard.style.display = showBreakdown ? 'block' : 'none';
            if (showBreakdown) {
                let bHtml = '';
                data.institute_breakdown.forEach(inst => {
                    const kPhone = (inst.store_keeper_phone || '').trim();
                    const kName = (inst.store_keeper_name || 'Store Keeper').trim();
                    bHtml += `
                        <div onclick="handleMobileInstituteChange('${inst.institution_id}')" style="background:#FFFFFF; border:1px solid #CBD5E1; border-radius:10px; padding:10px 12px; cursor:pointer;">
                            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                                <div>
                                    <span style="background:#FFF7ED; color:#C2410C; font-family:monospace; font-size:10px; font-weight:800; padding:1px 6px; border-radius:4px;">${inst.code}</span>
                                    <b style="font-size:13px; color:#0F172A; margin-left:4px;">${inst.name}</b>
                                </div>
                                <span style="font-size:10px; background:#DCFCE7; color:#15803D; padding:2px 6px; border-radius:999px; font-weight:800;">${inst.margin_pct || 0}%</span>
                            </div>
                            <div style="display:flex; justify-content:space-between; font-size:12px; font-weight:700;">
                                <span style="color:#9A3412;">Sales: ₹${(inst.revenue || 0).toLocaleString('en-IN')}</span>
                                <span style="color:#059669;">Profit: ₹${(inst.profit || 0).toLocaleString('en-IN')}</span>
                                <span style="color:#64748B;">${inst.transactions || 0} txns ➔</span>
                            </div>
                            <div style="display:flex; justify-content:space-between; align-items:center; margin-top:6px; padding-top:5px; border-top:1px dashed #E2E8F0; font-size:11px; color:#475569;">
                                <span>👤 Keeper: <b>${kName}</b></span>
                                ${kPhone ? `<a href="tel:${kPhone}" onclick="event.stopPropagation();" style="color:#16A34A; font-weight:800; text-decoration:none;">📞 ${kPhone}</a>` : `<span style="color:#94A3B8;">No phone</span>`}
                            </div>
                        </div>
                    `;
                });
                bHtml += `
                    <div style="background:#9A3412; color:#FFFFFF; border-radius:10px; padding:10px 12px; display:flex; justify-content:space-between; align-items:center; font-weight:900; font-size:12.5px;">
                        <span>TOTAL (${data.institute_breakdown.length} Institutes)</span>
                        <span>Sales: ₹${(data.today_revenue || 0).toLocaleString('en-IN')} • Profit: ₹${(data.today_profit || 0).toLocaleString('en-IN')}</span>
                    </div>
                `;
                bdList.innerHTML = bHtml;
            }
        }

        // Urgent alerts section
        const alertsContainer = document.getElementById('dash-alerts');
        let alertHtml = '';
        if (data.out_of_stock_count > 0) {
            alertHtml += `
                <div class="alert-banner danger" style="cursor: pointer;" onclick="openStockFilter('OUT')">
                    <span>⚠️ CRITICAL: ${data.out_of_stock_count} Items OUT OF STOCK</span>
                    <button class="btn-refresh" onclick="event.stopPropagation(); openStockFilter('OUT')">View Items ➔</button>
                </div>
            `;
        }
        if (data.low_stock_count > 0) {
            alertHtml += `
                <div class="alert-banner warning" style="cursor: pointer;" onclick="openStockFilter('LOW')">
                    <span>⚡ WARNING: ${data.low_stock_count} Items Running LOW</span>
                    <button class="btn-refresh" onclick="event.stopPropagation(); openStockFilter('LOW')">View Items ➔</button>
                </div>
            `;
        }
        alertsContainer.innerHTML = alertHtml;

        // Cache and render recent feed
        mobileRecentSales = data.recent_sales || [];
        renderMobileFeed();

        // Load Staff Usage Tracker
        loadMobileStaffUsage();

        // Load Loss Intelligence & Profit Analytics
        loadMobileLossIntelligence();
        loadMobileProfit();

    } catch (err) {
        console.error("Dashboard load failed", err);
    }
}

async function loadMobileLossIntelligence() {
    try {
        const url = `/api/audit/loss-intelligence${currentMobileInstitutionId !== 'all' ? `?institution_id=${currentMobileInstitutionId}` : ''}`;
        const res = await chairmanFetch(url);
        const data = await res.json();
        if (!data.success) return;

        const badge = document.getElementById('mob-loss-status-badge');
        if (badge) {
            badge.textContent = data.iq_status;
            badge.style.color = data.iq_color;
            badge.style.background = data.iq_risk_score > 50 ? '#FEE2E2' : (data.iq_risk_score > 20 ? '#FEF3C7' : '#D1FAE5');
        }

        const paperEl = document.getElementById('mob-loss-paper');
        if (paperEl) paperEl.textContent = `${data.paper_shrinkage_sheets.toLocaleString()} Sheets`;

        const rupeesEl = document.getElementById('mob-loss-paper-rupees');
        if (rupeesEl) rupeesEl.textContent = `₹${data.estimated_paper_loss_rupees.toFixed(2)} Leakage`;

        const freeValEl = document.getElementById('mob-loss-free-val');
        if (freeValEl) freeValEl.textContent = `₹${data.free_requisitions_total_value.toLocaleString('en-IN')}`;

        const freeCntEl = document.getElementById('mob-loss-free-count');
        if (freeCntEl) freeCntEl.textContent = `${data.free_requisitions_count} Requisitions`;

        const recContainer = document.getElementById('mob-loss-recommendations');
        if (recContainer && data.actionable_recommendations) {
            recContainer.innerHTML = '';
            data.actionable_recommendations.slice(0, 3).forEach(rec => {
                const isWarn = rec.includes('Bleed') || rec.includes('Leakage') || rec.includes('Concentration');
                recContainer.innerHTML += `
                    <div style="font-size: 11px; padding: 6px 8px; border-radius: 6px; background: ${isWarn ? '#FFFBEB' : '#F0FDF4'}; border: 1px solid ${isWarn ? '#FDE68A' : '#BBF7D0'}; color: ${isWarn ? '#92400E' : '#166534'}; display: flex; align-items: center; gap: 6px;">
                        <span>${isWarn ? '⚠️' : '✅'}</span>
                        <span>${rec}</span>
                    </div>
                `;
            });
        }
    } catch (_) {}
}

function setMobileProfitPreset(preset) {
    mobileProfitPreset = preset;
    ['today', '7days', 'month', 'all'].forEach(p => {
        const chip = document.getElementById(`mob-prof-chip-${p}`);
        if (chip) {
            chip.style.backgroundColor = (p === preset) ? '#065F46' : '#FFFFFF';
            chip.style.color = (p === preset) ? '#FFFFFF' : '#334155';
        }
    });
    loadMobileProfit();
}

function _getProfitDateRange() {
    const now = new Date();
    const pad = n => String(n).padStart(2, '0');
    const fmt = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const todayStr = fmt(now);
    if (mobileProfitPreset === 'today') return { start: todayStr, end: todayStr };
    if (mobileProfitPreset === '7days') {
        const d = new Date(now);
        d.setDate(d.getDate() - 7);
        return { start: fmt(d), end: todayStr };
    }
    if (mobileProfitPreset === 'all') return { start: '2025-01-01', end: '2030-12-31' };
    const first = new Date(now.getFullYear(), now.getMonth(), 1);
    return { start: fmt(first), end: todayStr };
}

async function loadMobileProfit() {
    try {
        const { start, end } = _getProfitDateRange();
        let url = `/api/financial/profit?start_date=${start}&end_date=${end}`;
        if (currentMobileInstitutionId !== 'all') url += `&institution_id=${currentMobileInstitutionId}`;
        const res = await chairmanFetch(url);
        const data = await res.json();
        if (!data.success) return;

        const badge = document.getElementById('mob-profit-margin-badge');
        if (badge) badge.textContent = `Margin: ${data.overall_margin_pct}%`;

        const revEl = document.getElementById('mob-profit-rev');
        if (revEl) revEl.textContent = `₹${data.total_revenue.toLocaleString('en-IN')}`;

        const netEl = document.getElementById('mob-profit-net');
        if (netEl) netEl.textContent = `₹${data.total_net_profit.toLocaleString('en-IN')}`;

        const cogsEl = document.getElementById('mob-profit-cogs');
        if (cogsEl) cogsEl.textContent = `₹${data.total_cogs.toLocaleString('en-IN')}`;
    } catch (_) {}
}

function filterMobileFeed(type) {
    mobileFeedFilter = type;
    ['all', 'paid', 'staff', 'copy'].forEach(t => {
        const btn = document.getElementById(`mob-feed-${t}`);
        if (btn) {
            if (t === type.toLowerCase()) {
                btn.style.backgroundColor = '#9A3412';
                btn.style.color = 'white';
            } else {
                btn.style.backgroundColor = '#FFFFFF';
                btn.style.color = '#334155';
            }
        }
    });
    renderMobileFeed();
}

function renderMobileFeed() {
    const recentBox = document.getElementById('dash-recent-mobile-list');
    if (!recentBox) return;

    let list = mobileRecentSales || [];
    if (mobileFeedFilter === 'PAID') {
        list = list.filter(s => s.sale_type === 'ITEM_SALE' && s.payment_mode !== 'Free_Staff_College');
    } else if (mobileFeedFilter === 'STAFF') {
        list = list.filter(s => s.sale_type === 'STAFF_COLLEGE_ISSUE' || s.payment_mode === 'Free_Staff_College');
    } else if (mobileFeedFilter === 'COPY') {
        list = list.filter(s => s.sale_type === 'COPY_PAID' || s.sale_type === 'COPY_OFFICIAL');
    }

    if (list.length > 0) {
        let recHtml = '';
        list.forEach(s => {
            const isStaffIssue = s.sale_type === 'STAFF_COLLEGE_ISSUE' || s.payment_mode === 'Free_Staff_College';
            const isOfficialCopy = s.sale_type === 'COPY_OFFICIAL' || s.payment_mode === 'Free_Official';
            const isPaidCopy = s.sale_type === 'COPY_PAID';

            let icon = '🛒';
            let amtText = `<b>₹${s.total_amount.toFixed(2)}</b>`;
            let badgeText = s.payment_mode;
            let borderColor = '#E2E8F0';
            let titleHtml = '';

            if (isStaffIssue) {
                icon = '🏛️';
                const val = s.total_item_value || 0;
                amtText = `<span style="color:#16A34A; font-weight:900;">FREE</span> <div style="font-size:10px; color:#64748B;">Val: ₹${val.toFixed(2)}</div>`;
                badgeText = 'Staff Free';
                borderColor = '#FED7AA';
                titleHtml = `
                    <div style="margin-bottom: 4px;">
                        <div>
                            <span style="background:#FFF7ED; color:#C2410C; font-family:monospace; font-weight:800; font-size:10.5px; padding:1px 5px; border-radius:4px;">${s.customer_staff_id || 'STF'}</span>
                            <b style="color:#9A3412; font-size:13px; margin-left:4px;">${s.customer_staff_name || 'Staff Member'}</b>
                            <span style="font-size:11px; color:#64748B;">(${s.department || 'General'})</span>
                        </div>
                        <div style="font-size:11.5px; color:#334155; font-weight:600; margin-top:2px;">${s.items || 'Supplies'}</div>
                        <div style="font-size:10.5px; color:#64748B;">Purpose: <i>${s.purpose || 'College Use'}</i></div>
                    </div>
                `;
            } else if (isOfficialCopy) {
                icon = '📄';
                amtText = `<span style="color:#16A34A; font-weight:900;">FREE</span> <div style="font-size:10px; color:#D97706;">${s.num_copies || ''} sheets</div>`;
                badgeText = 'Official Free';
                borderColor = '#FDE68A';
                titleHtml = `
                    <div style="margin-bottom: 4px;">
                        <div>
                            <span style="background:#FEF3C7; color:#B45309; font-weight:700; font-size:10.5px; padding:1px 5px; border-radius:4px;">${s.customer_staff_id || 'AUD'}</span>
                            <b style="color:#92400E; font-size:13px; margin-left:4px;">${s.official_staff_name || s.customer_staff_name || 'Staff Member'}</b>
                            <span style="font-size:11px; color:#64748B;">(${s.department || 'General'})</span>
                        </div>
                        <div style="font-size:11px; color:#64748B; margin-top:2px;">Reason: <i>${s.reason || s.purpose || 'Institutional copy'}</i></div>
                    </div>
                `;
            } else if (isPaidCopy) {
                icon = '📄';
                badgeText = s.payment_mode;
                borderColor = '#E9D5FF';
                titleHtml = `<div style="font-weight:700; font-size:13px; color:#1E293B; margin-bottom:4px;">Paid Photocopies (${s.items || ''})</div>`;
            } else {
                icon = '🛒';
                titleHtml = `<div style="font-weight:700; font-size:13px; color:#1E293B; margin-bottom:4px;">${s.items || 'Store Item'}</div>`;
            }

            recHtml += `
                <div style="background:#FFFFFF; border:1px solid ${borderColor}; border-radius:10px; padding:12px; margin-bottom:8px; box-shadow:0 1px 2px rgba(0,0,0,0.02);">
                    <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:4px;">
                        <div style="display:flex; align-items:center; gap:8px;">
                            <span style="font-size:18px;">${icon}</span>
                            <span style="font-weight:800; font-size:12.5px; font-family:monospace; color:#0F172A;">${s.receipt_no}</span>
                        </div>
                        <div style="text-align:right;">${amtText}</div>
                    </div>
                    ${titleHtml}
                    <div style="font-size:10.5px; color:#64748B; display:flex; justify-content:space-between; align-items:center; border-top:1px dashed #F1F5F9; padding-top:4px;">
                        <span>${s.timestamp} • Op: ${s.staff_name}</span>
                        <span style="background:#F1F5F9; color:#475569; padding:1px 6px; border-radius:4px; font-weight:700;">${badgeText}</span>
                    </div>
                </div>
            `;
        });
        recentBox.innerHTML = recHtml;
    } else {
        recentBox.innerHTML = '<div style="text-align:center; padding:16px; color:#94A3B8; font-weight:700;">No transactions match filter.</div>';
    }
}

// ================= MOBILE STAFF USAGE TRACKER =================

function setMobileStaffPreset(preset) {
    ['today', '7days', 'month', 'all'].forEach(p => {
        const chip = document.getElementById(`mob-chip-${p}`);
        if (chip) {
            if (p === preset) {
                chip.style.backgroundColor = '#9A3412';
                chip.style.color = 'white';
            } else {
                chip.style.backgroundColor = '#FFFFFF';
                chip.style.color = '#334155';
            }
        }
    });

    const now = new Date();
    const pad = n => String(n).padStart(2, '0');
    const fmt = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const todayStr = fmt(now);
    let start = todayStr, end = todayStr;

    if (preset === '7days') {
        const d = new Date(now);
        d.setDate(d.getDate() - 7);
        start = fmt(d);
    } else if (preset === 'month') {
        const d = new Date(now.getFullYear(), now.getMonth(), 1);
        start = fmt(d);
    } else if (preset === 'all') {
        start = '2025-01-01';
        end = '2030-12-31';
    }

    const startInput = document.getElementById('mob-staff-start');
    const endInput = document.getElementById('mob-staff-end');
    if (startInput) startInput.value = start;
    if (endInput) endInput.value = end;
    loadMobileStaffUsage();
}

function debounceMobileStaffSearch() {
    clearTimeout(mobileStaffTimer);
    mobileStaffTimer = setTimeout(() => {
        loadMobileStaffUsage();
    }, 300);
}

async function loadMobileStaffUsage() {
    const startInput = document.getElementById('mob-staff-start');
    const endInput = document.getElementById('mob-staff-end');
    const searchInput = document.getElementById('mob-staff-search');
    const sortSel = document.getElementById('mob-staff-sort');
    const deptSel = document.getElementById('mob-staff-dept');
    const listBox = document.getElementById('mob-staff-tracker-list');

    if (!listBox) return;

    if (startInput && !startInput.value) {
        const now = new Date();
        const pad = n => String(n).padStart(2, '0');
        startInput.value = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-01`;
    }
    if (endInput && !endInput.value) {
        const now = new Date();
        const pad = n => String(n).padStart(2, '0');
        endInput.value = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
    }

    const start = startInput ? startInput.value : '';
    const end = endInput ? endInput.value : '';
    const search = searchInput ? searchInput.value.trim() : '';
    const sortVal = sortSel ? sortSel.value : 'value_desc';
    const deptVal = deptSel ? deptSel.value : '';

    try {
        let url = `/api/staff-usage?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}&sort_by=${encodeURIComponent(sortVal)}`;
        if (search) url += `&search=${encodeURIComponent(search)}`;
        if (deptVal) url += `&department=${encodeURIComponent(deptVal)}`;
        if (currentMobileInstitutionId !== 'all') url += `&institution_id=${currentMobileInstitutionId}`;

        const res = await chairmanFetch(url);
        const data = await res.json();
        mobileStaffData = data.staff_list || [];

        if (deptSel && Array.isArray(data.departments)) {
            const prev = deptSel.value;
            deptSel.innerHTML = `<option value="">All Departments</option>` +
                data.departments.map(d => `<option value="${d}">${d}</option>`).join('');
            if (prev && deptSel.querySelector(`option[value="${prev}"]`)) {
                deptSel.value = prev;
            }
        }

        // Update Summary Badges
        const sum = data.summary || {};
        const countEl = document.getElementById('mob-staff-sum-count');
        const valEl = document.getElementById('mob-staff-sum-val');
        const itemsEl = document.getElementById('mob-staff-sum-items');
        const copiesEl = document.getElementById('mob-staff-sum-copies');

        if (countEl) countEl.textContent = `${sum.total_staff_count || 0} Staff`;
        if (valEl) valEl.textContent = `₹${(sum.grand_total_items_value || 0).toLocaleString('en-IN')}`;
        if (itemsEl) itemsEl.textContent = `${sum.grand_total_items_count || 0} Units`;
        if (copiesEl) copiesEl.textContent = `${sum.grand_total_copies_sheets || 0} Sheets`;

        if (mobileStaffData.length === 0) {
            listBox.innerHTML = '<div style="text-align:center; padding:16px; color:#94A3B8; font-weight:700;">No staff requisitions found for selected dates.</div>';
            return;
        }

        let html = '';
        mobileStaffData.forEach((st, idx) => {
            let breakdownHtml = '';
            if (st.items_breakdown && st.items_breakdown.length > 0) {
                breakdownHtml += '<div style="margin-top:6px; padding:6px 8px; background:#FAF9F7; border-radius:6px; font-size:11px;">';
                breakdownHtml += '<b style="color:#9A3412;">📦 Items Summary (Official Free):</b><ul style="margin:4px 0 0 16px; padding:0;">';
                st.items_breakdown.forEach(it => {
                    breakdownHtml += `<li><b>${it.item_name}</b>: ${it.quantity} pcs (₹${it.total_value.toFixed(2)})</li>`;
                });
                breakdownHtml += '</ul></div>';
            }
            let historyHtml = '';
            if (st.activity && st.activity.length > 0) {
                historyHtml += '<div style="margin-top:6px; padding:6px 8px; background:#FFF7ED; border:1px solid #FED7AA; border-radius:6px; font-size:11px;">';
                historyHtml += '<b style="color:#C2410C;">🕒 Full Official Purchase &amp; Copy History:</b><div style="margin-top:4px; display:flex; flex-direction:column; gap:4px;">';
                st.activity.forEach(a => {
                    const tag = a.type === 'ITEM_ISSUE' ? '🏛️ Items' : '📄 Copies';
                    historyHtml += `<div style="border-bottom:1px dashed #FED7AA; padding-bottom:3px;"><b>${a.timestamp}</b> • <span style="font-family:monospace;">${a.receipt_no}</span> (${tag})<br>${a.summary} — <i>${a.purpose}</i></div>`;
                });
                historyHtml += '</div></div>';
            }
            const phoneLine = st.staff_phone
                ? `<a href="tel:${st.staff_phone}" style="color:#C2410C; font-weight:700; text-decoration:none;">📞 ${st.staff_phone}</a>`
                : `<span style="color:#94A3B8;">No phone</span>`;

            html += `
                <div style="background:#FFFFFF; border:1px solid #CBD5E1; border-radius:10px; padding:10px 12px; margin-bottom:8px;">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <div>
                            <span style="background:#FFF7ED; color:#C2410C; font-family:monospace; font-size:10px; font-weight:800; padding:1px 5px; border-radius:4px;">${st.staff_id}</span>
                            <b style="color:#0F172A; font-size:13px; margin-left:4px;">${st.staff_name}</b>
                        </div>
                        <span style="font-size:11px; font-weight:800; color:#16A34A;">₹${st.total_items_value.toFixed(2)}</span>
                    </div>
                    <div style="font-size:11px; color:#64748B; margin-top:2px; display:flex; justify-content:space-between; flex-wrap:wrap; gap:4px;">
                        <span>Dept: <b>${st.department}</b> • ${phoneLine}</span>
                        <span>${st.total_items_count} items • ${st.total_copies_sheets} sheets</span>
                    </div>
                    <details style="margin-top:4px;">
                        <summary style="font-size:11px; color:#EA580C; font-weight:700; cursor:pointer;">Full Purchase &amp; Copy History (${st.total_issues_count} visits) ▾</summary>
                        ${breakdownHtml}
                        ${historyHtml}
                    </details>
                </div>
            `;
        });
        listBox.innerHTML = html;

    } catch (e) {
        console.error('Failed to load mobile staff usage:', e);
    }
}

async function loadTransactions() {
    const startInput = document.getElementById('trans-start-date');
    const endInput = document.getElementById('trans-end-date');
    const today = new Date().toISOString().split('T')[0];
    if (startInput && !startInput.value) startInput.value = today;
    if (endInput && !endInput.value) endInput.value = today;

    const startStr = startInput ? startInput.value : '';
    const endStr = endInput ? endInput.value : '';

    try {
        let url = `/api/transactions?limit=100`;
        if (startStr && endStr) {
            url += `&start_date=${startStr}&end_date=${endStr}`;
        } else if (startStr) {
            url += `&date=${startStr}`;
        }
        if (currentMobileInstitutionId !== 'all') {
            url += `&institution_id=${currentMobileInstitutionId}`;
        }

        const res = await chairmanFetch(url);
        const data = await res.json();
        const tbody = document.getElementById('trans-table-body');

        if (!data.transactions || data.transactions.length === 0) {
            tbody.innerHTML = `<tr><td colspan="5" style="text-align:center; padding:20px; color:#64748b;">No transactions recorded for this date.</td></tr>`;
            return;
        }

        let html = '';
        data.transactions.forEach(t => {
            const isOfficial = t.sale_type === 'COPY_OFFICIAL' || t.payment_mode === 'Free_Official';
            const isPaidCopy = t.sale_type === 'COPY_PAID';
            const icon = isOfficial ? '🏛️ ' : (isPaidCopy ? '📄 ' : '🛒 ');
            const amtDisplay = isOfficial ? '<span style="color:#16A34A; font-weight:800;">FREE (Audit)</span>' : `<strong>₹${t.total_amount.toFixed(2)}</strong>`;
            const badgeClass = isOfficial ? 'badge-official' : (t.payment_mode === 'UPI' ? 'badge-upi' : 'badge-cash');
            const badgeText = isOfficial ? 'College Free' : t.payment_mode;

            const timeOnly = t.timestamp.split(' ')[1] || t.timestamp;
            let itemContent = `${icon}${t.items_summary || t.notes || t.sale_type}`;
            if (isOfficial || t.official_staff_name) {
                itemContent = `
                    <div style="font-weight:800; color:#92400E;">👤 ${t.official_staff_name || 'Staff Member'}</div>
                    <div style="font-size:11px; color:#64748B;">Dept: ${t.department || 'General'} • ${t.num_copies || ''} sheets • <i>${t.reason || ''}</i></div>
                `;
            }
            html += `
                <tr>
                    <td><strong>${timeOnly}</strong><br><small style="color:#64748b; font-family:monospace;">${t.receipt_no}</small></td>
                    <td>${itemContent}</td>
                    <td>${amtDisplay}</td>
                    <td><span class="badge ${badgeClass}">${badgeText}</span></td>
                    <td>${t.staff_name}</td>
                </tr>
            `;
        });
        tbody.innerHTML = html;
    } catch (err) {
        console.error("Trans load error", err);
    }
}

async function loadPaperAudit() {
    const dateInput = document.getElementById('paper-date-filter');
    const dateStr = dateInput ? dateInput.value : '';

    try {
        let url = `/api/paper-audit`;
        const params = [];
        if (dateStr) params.push(`date=${dateStr}`);
        if (currentMobileInstitutionId !== 'all') params.push(`institution_id=${currentMobileInstitutionId}`);
        if (params.length > 0) url += `?${params.join('&')}`;

        const res = await chairmanFetch(url);
        const data = await res.json();

        document.getElementById('paper-stock-rem').textContent = `${data.current_paper_stock_sheets} Sheets`;
        document.getElementById('audit-paid-copies').textContent = `${data.summary.paid_copies} copies (₹${data.summary.paid_revenue})`;
        document.getElementById('audit-official-copies').textContent = `${data.summary.official_copies} copies`;
        document.getElementById('audit-total-sheets').textContent = `${data.summary.total_copies} sheets`;

        const officialList = document.getElementById('official-copies-list');
        if (!data.official_logs || data.official_logs.length === 0) {
            officialList.innerHTML = `<p style="padding:15px; text-align:center; color:#64748b; font-weight:600;">No official (unpaid) staff copies recorded for this date.</p>`;
        } else {
            let html = '';
            data.official_logs.forEach(log => {
                const timeOnly = log.timestamp.split(' ')[1] || log.timestamp;
                html += `
                    <div class="audit-item official">
                        <div class="audit-row">
                            <span class="audit-staff">👤 ${log.official_staff_name || 'Staff Member'}</span>
                            <span class="badge badge-official">${log.num_copies} COPIES</span>
                        </div>
                        <div class="audit-row">
                            <span class="audit-dept">Dept: ${log.department || 'General'}</span>
                            <small style="color:#64748b;">Time: ${timeOnly}</small>
                        </div>
                        <div class="audit-reason">
                            <strong>Reason:</strong> ${log.reason || 'Institutional purpose'}
                        </div>
                        <div style="font-size:0.75rem; color:#94a3b8; margin-top:4px;">
                            Issued by Operator: ${log.operator_staff_name}
                        </div>
                    </div>
                `;
            });
            officialList.innerHTML = html;
        }
    } catch (err) {
        console.error("Paper audit error", err);
    }
}

async function loadStock() {
    const filterSelect = document.getElementById('stock-filter');
    const filterVal = filterSelect ? filterSelect.value : 'ALL';

    try {
        let url = `/api/inventory?filter=${filterVal}`;
        if (currentMobileInstitutionId !== 'all') url += `&institution_id=${currentMobileInstitutionId}`;
        const res = await chairmanFetch(url);
        const data = await res.json();
        const tbody = document.getElementById('stock-table-body');

        if (!data.items || data.items.length === 0) {
            tbody.innerHTML = `<tr><td colspan="4" style="text-align:center; padding:20px; color:#64748b;">No items match this filter.</td></tr>`;
            return;
        }

        let html = '';
        data.items.forEach(it => {
            let statusBadge = '<span class="badge badge-success">IN STOCK</span>';
            if (it.stock_quantity <= 0) {
                statusBadge = '<span class="badge badge-danger">OUT OF STOCK</span>';
            } else if (it.stock_quantity <= it.min_alert_stock) {
                statusBadge = `<span class="badge badge-warning">LOW (${it.stock_quantity})</span>`;
            }

            html += `
                <tr>
                    <td><strong>${it.name}</strong><br><small style="color:#64748b">${it.item_code} | ${it.category}</small></td>
                    <td><strong>${it.stock_quantity}</strong> ${it.unit}</td>
                    <td>₹${it.unit_price}</td>
                    <td>${statusBadge}</td>
                </tr>
            `;
        });
        tbody.innerHTML = html;
    } catch (err) {
        console.error("Stock load error", err);
    }
}

async function loadRequests() {
    try {
        const url = `/api/requests${currentMobileInstitutionId !== 'all' ? `?institution_id=${currentMobileInstitutionId}` : ''}`;
        const res = await chairmanFetch(url);
        const data = await res.json();
        const container = document.getElementById('requests-list-container');

        if (!data.requests || data.requests.length === 0) {
            container.innerHTML = `<p style="padding:20px; text-align:center; color:#64748b; font-weight:600;">No item requests submitted by staff.</p>`;
            return;
        }

        let html = '';
        data.requests.forEach(r => {
            let urgencyBadge = '<span class="badge badge-upi">NORMAL</span>';
            if (r.urgency === 'Urgent') urgencyBadge = '<span class="badge badge-danger">URGENT</span>';
            else if (r.urgency === 'High') urgencyBadge = '<span class="badge badge-warning">HIGH</span>';

            let statusBadge = `<span class="badge badge-warning">${r.status}</span>`;
            if (r.status === 'Approved') statusBadge = '<span class="badge badge-upi">APPROVED</span>';
            else if (r.status === 'Restocked') statusBadge = '<span class="badge badge-success">RESTOCKED</span>';
            else if (r.status === 'Rejected') statusBadge = '<span class="badge badge-danger">REJECTED</span>';

            html += `
                <div class="card" style="margin-bottom:12px;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                        <h4 style="color:#9A3412; font-size:1.1rem; font-weight:800;">${r.item_name} (Qty: ${r.quantity})</h4>
                        <div>${urgencyBadge} ${statusBadge}</div>
                    </div>
                    <p style="font-size:0.9rem; color:#475569; margin-bottom:4px;"><strong>Category:</strong> ${r.category} | <strong>Requested by:</strong> ${r.requested_by_staff_name}</p>
                    <p style="font-size:0.9rem; color:#1e293b;"><strong>Reason:</strong> ${r.reason}</p>
                    ${r.admin_remarks ? `<p style="font-size:0.85rem; color:#0369a1; margin-top:4px;"><strong>Admin Remark:</strong> ${r.admin_remarks}</p>` : ''}
                    <small style="color:#94a3b8; display:block; margin-top:6px;">Date: ${r.requested_at}</small>
                </div>
            `;
        });
        container.innerHTML = html;
    } catch (err) {
        console.error("Requests load error", err);
    }
}

// ================= DEDICATED CHAIRMAN STAFF OFFICIAL HISTORY TAB =================

let mobileDedStaffTimer = null;
function debounceMobileDedicatedStaff() {
    clearTimeout(mobileDedStaffTimer);
    mobileDedStaffTimer = setTimeout(() => loadMobileDedicatedStaffHistory(), 300);
}

function setMobileDedicatedStaffPreset(preset) {
    ['all', 'today', '7days', 'month'].forEach(p => {
        const chip = document.getElementById(`mob-sh-chip-${p}`);
        if (chip) {
            chip.style.backgroundColor = (p === preset) ? '#9A3412' : '#FFFFFF';
            chip.style.color = (p === preset) ? '#FFFFFF' : '#334155';
        }
    });
    const now = new Date();
    const pad = n => String(n).padStart(2, '0');
    const fmt = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const todayStr = fmt(now);
    let start = '2025-01-01', end = '2030-12-31';
    if (preset === 'today') {
        start = todayStr;
        end = todayStr;
    } else if (preset === '7days') {
        const d = new Date(now);
        d.setDate(d.getDate() - 7);
        start = fmt(d);
        end = todayStr;
    } else if (preset === 'month') {
        start = fmt(new Date(now.getFullYear(), now.getMonth(), 1));
        end = todayStr;
    }
    const sEl = document.getElementById('mob-sh-start');
    const eEl = document.getElementById('mob-sh-end');
    if (sEl) sEl.value = start;
    if (eEl) eEl.value = end;
    loadMobileDedicatedStaffHistory();
}

async function loadMobileDedicatedStaffHistory() {
    const sEl = document.getElementById('mob-sh-start');
    const eEl = document.getElementById('mob-sh-end');
    if (sEl && !sEl.value) sEl.value = '2025-01-01';
    if (eEl && !eEl.value) eEl.value = '2030-12-31';

    const start = sEl ? sEl.value : '2025-01-01';
    const end = eEl ? eEl.value : '2030-12-31';
    const search = (document.getElementById('mob-sh-search')?.value || '').trim();
    const sort = document.getElementById('mob-sh-sort')?.value || 'value_desc';
    const dept = document.getElementById('mob-sh-dept')?.value || '';
    const listBox = document.getElementById('mob-sh-list');
    if (!listBox) return;

    try {
        let url = `/api/staff-usage?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}&sort_by=${encodeURIComponent(sort)}`;
        if (search) url += `&search=${encodeURIComponent(search)}`;
        if (dept) url += `&department=${encodeURIComponent(dept)}`;
        if (currentMobileInstitutionId !== 'all') url += `&institution_id=${currentMobileInstitutionId}`;

        const res = await chairmanFetch(url);
        const data = await res.json();

        const deptSel = document.getElementById('mob-sh-dept');
        if (deptSel && Array.isArray(data.departments)) {
            const prev = deptSel.value;
            deptSel.innerHTML = `<option value="">All Departments</option>` +
                data.departments.map(d => `<option value="${d}">${d}</option>`).join('');
            if (prev && deptSel.querySelector(`option[value="${prev}"]`)) deptSel.value = prev;
        }

        const sum = data.summary || {};
        const sStaff = document.getElementById('mob-sh-sum-staff');
        const sVal = document.getElementById('mob-sh-sum-val');
        if (sStaff) sStaff.textContent = `${sum.total_staff_count || 0} Staff`;
        if (sVal) sVal.textContent = `₹${(sum.grand_total_items_value || 0).toLocaleString('en-IN')}`;

        const list = data.staff_list || [];
        if (list.length === 0) {
            listBox.innerHTML = '<div class="card" style="text-align:center; padding:18px; color:#94A3B8; font-weight:700;">No official staff purchase history found for this filter.</div>';
            return;
        }

        listBox.innerHTML = list.map(st => {
            const itemsList = (st.items_breakdown || []).map(it =>
                `<li><b>${it.item_name}</b>: ${it.quantity} pcs (₹${Number(it.total_value || 0).toFixed(2)})</li>`
            ).join('');
            const actList = (st.activity || []).map(a => `
                <div style="border-bottom:1px dashed #FED7AA; padding:4px 0; font-size:11px;">
                    <b>${a.timestamp}</b> • <span style="font-family:monospace;">${a.receipt_no}</span><br>
                    ${a.summary} — <i>${a.purpose}</i>
                </div>
            `).join('');
            return `
                <div class="card" style="margin-bottom:10px;">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <div>
                            <span style="background:#FFF7ED; color:#C2410C; font-family:monospace; font-size:10px; font-weight:800; padding:2px 6px; border-radius:4px;">${st.staff_id}</span>
                            <b style="color:#0F172A; font-size:14px; margin-left:4px;">${st.staff_name}</b>
                        </div>
                        <b style="color:#16A34A; font-size:13px;">₹${Number(st.total_items_value || 0).toFixed(2)}</b>
                    </div>
                    <div style="font-size:11.5px; color:#64748B; margin-top:4px; display:flex; justify-content:space-between; flex-wrap:wrap;">
                        <span>Dept: <b>${st.department}</b> ${st.staff_phone ? `• <a href="tel:${st.staff_phone}" style="color:#C2410C; font-weight:700;">📞 ${st.staff_phone}</a>` : ''}</span>
                        <span>${st.total_items_count} units • ${st.total_copies_sheets} sheets</span>
                    </div>
                    ${itemsList ? `<div style="margin-top:8px; background:#FAF9F7; padding:6px 8px; border-radius:6px; font-size:11px;"><b style="color:#9A3412;">📦 Items Summary:</b><ul style="margin:4px 0 0 16px; padding:0;">${itemsList}</ul></div>` : ''}
                    <div style="margin-top:8px; background:#FFF7ED; border:1px solid #FED7AA; padding:6px 8px; border-radius:6px;">
                        <div style="font-size:11px; font-weight:800; color:#C2410C; margin-bottom:2px;">🕒 Full Official Purchase &amp; Copy History (${st.total_issues_count} visits)</div>
                        ${actList}
                    </div>
                </div>
            `;
        }).join('');
    } catch (e) {
        console.error('Mobile dedicated staff history error:', e);
    }
}

// ================= DEDICATED CHAIRMAN CASH VS UPI TAB =================

function setMobileCashUpiPreset(preset) {
    ['today', '7days', 'month', 'all'].forEach(p => {
        const chip = document.getElementById(`mob-cu-chip-${p}`);
        if (chip) {
            chip.style.backgroundColor = (p === preset) ? '#9A3412' : '#FFFFFF';
            chip.style.color = (p === preset) ? '#FFFFFF' : '#334155';
        }
    });
    const now = new Date();
    const pad = n => String(n).padStart(2, '0');
    const fmt = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const todayStr = fmt(now);
    let start = todayStr, end = todayStr;
    if (preset === '7days') {
        const d = new Date(now);
        d.setDate(d.getDate() - 7);
        start = fmt(d);
    } else if (preset === 'month') {
        start = fmt(new Date(now.getFullYear(), now.getMonth(), 1));
    } else if (preset === 'all') {
        start = '2025-01-01';
        end = '2030-12-31';
    }
    const sEl = document.getElementById('mob-cu-start');
    const eEl = document.getElementById('mob-cu-end');
    if (sEl) sEl.value = start;
    if (eEl) eEl.value = end;
    loadMobileCashUpi();
}

async function loadMobileCashUpi() {
    const sEl = document.getElementById('mob-cu-start');
    const eEl = document.getElementById('mob-cu-end');
    const todayStr = new Date().toISOString().split('T')[0];
    if (sEl && !sEl.value) sEl.value = todayStr;
    if (eEl && !eEl.value) eEl.value = todayStr;

    try {
        let url = `/api/financial/cash-upi?start_date=${encodeURIComponent(sEl ? sEl.value : todayStr)}&end_date=${encodeURIComponent(eEl ? eEl.value : todayStr)}`;
        if (currentMobileInstitutionId !== 'all') url += `&institution_id=${currentMobileInstitutionId}`;

        const res = await chairmanFetch(url);
        const d = await res.json();

        const cTot = document.getElementById('mob-cu-cash-total');
        const uTot = document.getElementById('mob-cu-upi-total');
        const cPct = document.getElementById('mob-cu-cash-pct');
        const uPct = document.getElementById('mob-cu-upi-pct');
        const cSub = document.getElementById('mob-cu-cash-sub');
        const uSub = document.getElementById('mob-cu-upi-sub');
        if (cTot) cTot.textContent = `₹${(d.cash_total || 0).toLocaleString('en-IN')}`;
        if (uTot) uTot.textContent = `₹${(d.upi_total || 0).toLocaleString('en-IN')}`;
        if (cPct) cPct.textContent = `${d.cash_pct || 0}%`;
        if (uPct) uPct.textContent = `${d.upi_pct || 0}%`;
        if (cSub) cSub.textContent = `${d.cash_count || 0} bills • Items: ₹${(d.cash_items_total || 0).toFixed(0)} | Copies: ₹${(d.cash_copies_total || 0).toFixed(0)}`;
        if (uSub) uSub.textContent = `${d.upi_count || 0} bills • Items: ₹${(d.upi_items_total || 0).toFixed(0)} | Copies: ₹${(d.upi_copies_total || 0).toFixed(0)}`;

        const bc = document.getElementById('mob-cu-bar-cash');
        const bu = document.getElementById('mob-cu-bar-upi');
        if (bc) bc.style.width = `${(d.grand_total > 0) ? d.cash_pct : 50}%`;
        if (bu) bu.style.width = `${(d.grand_total > 0) ? d.upi_pct : 50}%`;

        const renderList = (id, txs, color) => {
            const box = document.getElementById(id);
            if (!box) return;
            if (!txs || txs.length === 0) {
                box.innerHTML = '<div style="text-align:center; padding:12px; color:#94A3B8; font-size:12px;">No transactions recorded.</div>';
                return;
            }
            box.innerHTML = txs.map(t => `
                <div style="border-bottom:1px solid #F1F5F9; padding:7px 0; display:flex; justify-content:space-between; gap:8px;">
                    <div>
                        <div style="font-size:12px; font-weight:700; color:#0F172A;">${t.items_summary || 'Store Sale'}</div>
                        <div style="font-size:10.5px; color:#64748B;">${t.receipt_no} • ${t.timestamp}</div>
                    </div>
                    <b style="color:${color}; font-size:13px; white-space:nowrap;">₹${Number(t.total_amount || 0).toFixed(2)}</b>
                </div>
            `).join('');
        };
        renderList('mob-cu-cash-list', d.cash_transactions, '#15803D');
        renderList('mob-cu-upi-list', d.upi_transactions, '#C2410C');
    } catch (e) {
        console.error('Mobile Cash vs UPI error:', e);
    }
}

function downloadChairmanReport(endpoint, params = {}) {
    if (!chairmanAuthToken) {
        alert('Please sign in first.');
        return;
    }
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && String(v) !== '') qs.set(k, String(v));
    });
    qs.set('auth_token', chairmanAuthToken);
    if (currentMobileInstitutionId && currentMobileInstitutionId !== 'all') {
        qs.set('institution_id', currentMobileInstitutionId);
    }
    window.location.href = `${endpoint}?${qs.toString()}`;
}

function exportChairmanTransactions(fmt) {
    const start = document.getElementById('trans-start-date')?.value || '';
    const end = document.getElementById('trans-end-date')?.value || '';
    const ep = fmt === 'pdf' ? '/api/transactions/export-pdf' : '/api/transactions/export';
    downloadChairmanReport(ep, { start_date: start, end_date: end });
}

function exportChairmanPaperAudit(fmt) {
    const d = document.getElementById('paper-date-filter')?.value || '';
    const ep = fmt === 'pdf' ? '/api/paper-audit/export-pdf' : '/api/paper-audit/export';
    downloadChairmanReport(ep, { date: d });
}

function exportChairmanStock(fmt) {
    const ep = fmt === 'pdf' ? '/api/inventory/export-pdf' : '/api/inventory/export-excel';
    downloadChairmanReport(ep, {});
}

function exportChairmanStaffHistory(fmt) {
    const start = document.getElementById('mob-sh-start')?.value || '2025-01-01';
    const end = document.getElementById('mob-sh-end')?.value || '2030-12-31';
    const ep = fmt === 'pdf' ? '/api/staff-usage/export-pdf' : '/api/staff-usage/export';
    downloadChairmanReport(ep, { start_date: start, end_date: end });
}

function exportChairmanCashUpi(fmt) {
    const start = document.getElementById('mob-cu-start')?.value || '';
    const end = document.getElementById('mob-cu-end')?.value || '';
    const ep = fmt === 'pdf' ? '/api/financial/cash-upi/export-pdf' : '/api/financial/cash-upi/export';
    downloadChairmanReport(ep, { start_date: start, end_date: end });
}


