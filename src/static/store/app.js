/**
 * Crosop Inventory - Enterprise SaaS Frontend Application
 * Brand: Crosopide Technologies (Innovating Beyond Limits)
 */

let currentUser = null;
let currentView = 'dashboard';
let posCatalog = [];
let posCategory = 'ALL';
let cart = []; // [{id, code, name, price, qty, subtotal, max_stock}]
let selectedPaymentMethod = 'Cash';
let storeConfig = { cost_per_copy: 1.50, paper_stock_sheets: 5000 };
let staffBeneficiaryList = [];
let posSaleMode = 'PAID'; // 'PAID' or 'STAFF'
let dashboardRecentFeedFilter = 'ALL';
let cachedDashboardSales = [];
let staffTrackerData = [];
let staffTrackerSearchTimer = null;
let currentSelectedInstitutionId = localStorage.getItem('crosop_selected_institution') || 'all';
let organizationInstitutions = [];
let adminOrganizations = [];
let adminUsersCache = [];
let currentAdminTab = 'orgs';
let currentMustChangePassword = false;
let currentSystemConfigured = true;
let firstTimeModalDismissed = false;

function getEffectiveInstitutionId() {
    if (currentUser && currentUser.role === 'staff') {
        return currentUser.institution_id ? String(currentUser.institution_id) : '';
    }
    return currentSelectedInstitutionId || 'all';
}

function getAuthHeaders(extra = {}) {
    const headers = { ...extra };
    const token = localStorage.getItem('crosop_token') || '';
    if (token) {
        headers['X-Auth-Token'] = token;
    }
    if (currentUser && currentUser.id) {
        headers['X-User-Id'] = String(currentUser.id);
    }
    const instId = getEffectiveInstitutionId();
    if (instId) {
        headers['X-Institution-Id'] = instId;
    }
    return headers;
}

async function apiFetch(url, options = {}) {
    const opts = { ...options };
    opts.headers = getAuthHeaders(options.headers || {});
    const res = await fetch(url, opts);
    if (res.status === 401 && currentUser) {
        localStorage.removeItem('crosop_user');
        localStorage.removeItem('crosop_token');
        currentUser = null;
        showAuthScreen();
    }
    return res;
}

function appendScopeParams(url) {
    const sep = url.includes('?') ? '&' : '?';
    const instId = getEffectiveInstitutionId();
    const token = localStorage.getItem('crosop_token') || '';
    const tokParam = token ? `&auth_token=${encodeURIComponent(token)}` : '';
    const uid = currentUser && currentUser.id ? `&auth_user_id=${encodeURIComponent(currentUser.id)}` : '';
    const instParam = instId && instId !== 'all' ? `institution_id=${encodeURIComponent(instId)}` : 'institution_id=all';
    return `${url}${sep}${instParam}${uid}${tokParam}`;
}

function populateInstituteSwitcher(institutions) {
    organizationInstitutions = institutions || [];
    const sel = document.getElementById('global-institute-select');
    if (!sel) return;
    let html = `<option value="all">🌐 All Institutes (Consolidated Total)</option>`;
    if (institutions && institutions.length > 0) {
        const byOrg = {};
        institutions.forEach(inst => {
            const orgLabel = inst.organization_name || 'Organization';
            if (!byOrg[orgLabel]) byOrg[orgLabel] = [];
            byOrg[orgLabel].push(inst);
        });
        Object.keys(byOrg).forEach(orgLabel => {
            html += `<optgroup label="🏢 ${orgLabel}">`;
            byOrg[orgLabel].forEach(inst => {
                html += `<option value="${inst.id}">${inst.code}: ${inst.name}</option>`;
            });
            html += `</optgroup>`;
        });
    }
    sel.innerHTML = html;
    if (currentSelectedInstitutionId && sel.querySelector(`option[value="${currentSelectedInstitutionId}"]`)) {
        sel.value = currentSelectedInstitutionId;
    } else {
        sel.value = 'all';
        currentSelectedInstitutionId = 'all';
    }
}

function handleInstituteChange(val) {
    if (currentUser && currentUser.role === 'staff') return;
    currentSelectedInstitutionId = val;
    localStorage.setItem('crosop_selected_institution', val);
    refreshCurrentView();
}

async function safeFetchJson(url, options = {}) {
    const res = await apiFetch(url, options);
    const contentType = res.headers.get('content-type') || '';
    if (!contentType.includes('application/json')) {
        const text = await res.text().catch(() => '');
        throw new Error(`Server returned status ${res.status}: ${text.substring(0, 80) || 'Invalid non-JSON response'}`);
    }
    const data = await res.json();
    return data;
}

document.addEventListener('DOMContentLoaded', () => {
    runSplashScreen(() => {
        checkAuthSession();
        startLiveClock();
        setupDatePickers();
    });
});

// ================= 0. ANIMATED SPLASH SCREEN =================

function runSplashScreen(onDone) {
    const splash = document.getElementById('splash-screen');
    const bar = document.getElementById('splash-bar-fill');
    const statusText = document.getElementById('splash-status-text');

    if (!splash) {
        if (onDone) onDone();
        return;
    }

    setTimeout(() => {
        if (bar) bar.style.width = '35%';
        if (statusText) statusText.textContent = 'Google Time Synced • Connecting Database Engine...';
    }, 400);

    setTimeout(() => {
        if (bar) bar.style.width = '70%';
        if (statusText) statusText.textContent = 'Verifying Anti-Paper Loss Ledger & Security Vault...';
    }, 900);

    setTimeout(() => {
        if (bar) bar.style.width = '100%';
        if (statusText) statusText.textContent = 'System Ready • Launching Crosop Inventory...';
    }, 1400);

    setTimeout(() => {
        splash.classList.add('splash-fade-out');
        setTimeout(() => {
            splash.style.display = 'none';
            if (onDone) onDone();
        }, 500);
    }, 1900);
}

// ================= AUTHENTICATION =================

function checkAuthSession() {
    const saved = localStorage.getItem('crosop_user');
    const token = localStorage.getItem('crosop_token');
    if (saved && token) {
        try {
            currentUser = JSON.parse(saved);
            renderAuthenticatedApp();
            return;
        } catch (e) {
            localStorage.removeItem('crosop_user');
            localStorage.removeItem('crosop_token');
        }
    } else {
        localStorage.removeItem('crosop_user');
        localStorage.removeItem('crosop_token');
    }
    showAuthScreen();
}

function showAuthScreen() {
    document.getElementById('auth-container').style.display = 'flex';
    document.getElementById('app-layout').style.display = 'none';
}

async function handleLogin(e) {
    e.preventDefault();
    const u = document.getElementById('login-username').value.trim();
    const p = document.getElementById('login-password').value.trim();

    try {
        const res = await fetch('/api/auth/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username: u, password: p })
        });
        const data = await res.json();
        if (!data.success) {
            alert(data.error || 'Login failed');
            return;
        }

        currentUser = data.user;
        localStorage.setItem('crosop_user', JSON.stringify(currentUser));
        if (data.token) {
            localStorage.setItem('crosop_token', data.token);
        }
        currentMustChangePassword = Boolean(data.must_change_password);
        currentSystemConfigured = (data.is_configured !== false);
        const pwdInput = document.getElementById('login-password');
        if (pwdInput) pwdInput.value = '';

        renderAuthenticatedApp();

        if (currentMustChangePassword) {
            openModal('modal-password');
        } else if (!currentSystemConfigured && currentUser.role === 'admin') {
            switchView('admin');
            switchAdminTab('orgs');
            openFirstTimeSetupModal(true);
        }
    } catch (err) {
        alert('Could not connect to store server: ' + err.message);
    }
}

function openForgotModal() {
    document.getElementById('forgot-recovery-code').value = '';
    document.getElementById('forgot-reset-section').style.display = 'none';
    document.getElementById('forgot-accounts-list').innerHTML = '';
    document.getElementById('forgot-username').value = '';
    document.getElementById('forgot-new-pwd').value = '';
    document.getElementById('forgot-confirm-pwd').value = '';
    openModal('modal-forgot-credentials');
}

async function lookupRecoverAccounts() {
    const code = document.getElementById('forgot-recovery-code').value.trim();
    if (!code) {
        alert('Please enter the 6-digit Host Recovery Key from the Crosop Server Hub window.');
        return;
    }
    try {
        const res = await fetch('/api/auth/recover', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'lookup', recovery_code: code })
        });
        const data = await res.json();
        if (!data.success) {
            alert(data.error || 'Invalid Host Recovery Key');
            return;
        }
        const listEl = document.getElementById('forgot-accounts-list');
        listEl.innerHTML = '';
        (data.accounts || []).forEach(a => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'btn-header-secondary';
            btn.style.cssText = 'padding: 5px 10px; font-size: 11px; border: 1px solid #FED7AA; background: #FFF7ED; color: #9A3412;';
            const scope = a.role === 'admin' ? 'ADMIN' : (a.institution_code || 'STAFF');
            btn.textContent = `${a.username} (${scope})`;
            btn.onclick = () => {
                document.getElementById('forgot-username').value = a.username;
                document.getElementById('login-username').value = a.username;
            };
            listEl.appendChild(btn);
        });
        if (data.accounts && data.accounts.length > 0 && !document.getElementById('forgot-username').value) {
            document.getElementById('forgot-username').value = data.accounts[0].username;
        }
        document.getElementById('forgot-reset-section').style.display = 'block';
    } catch (err) {
        alert('Server communication error: ' + err.message);
    }
}

async function handleRecoverPasswordSubmit(e) {
    e.preventDefault();
    const code = document.getElementById('forgot-recovery-code').value.trim();
    const username = document.getElementById('forgot-username').value.trim();
    const p1 = document.getElementById('forgot-new-pwd').value.trim();
    const p2 = document.getElementById('forgot-confirm-pwd').value.trim();

    if (p1 !== p2) {
        alert('Passwords do not match');
        return;
    }
    if (p1 === 'Admin*26' || p1.toLowerCase() === 'admin') {
        alert('Please choose a secure password other than the default password.');
        return;
    }

    try {
        const res = await fetch('/api/auth/recover', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                action: 'reset',
                recovery_code: code,
                username: username,
                new_password: p1
            })
        });
        const data = await res.json();
        if (!data.success) {
            alert(data.error || 'Failed to reset password');
            return;
        }
        document.getElementById('login-username').value = data.username || username;
        document.getElementById('login-password').value = '';
        closeModal('modal-forgot-credentials');
        alert(`✅ ${data.message}`);
    } catch (err) {
        alert('Server communication error: ' + err.message);
    }
}

function skipFirstTimeModalToAdmin() {
    firstTimeModalDismissed = true;
    closeModal('modal-first-time-setup');
    if (currentUser && currentUser.role === 'admin') {
        switchView('admin');
        switchAdminTab('orgs');
    }
}

function openInstituteStaff(orgId, instId) {
    switchAdminTab('staff');
    const orgSel = document.getElementById('user-new-org');
    if (orgSel && orgId) {
        orgSel.value = String(orgId);
    }
    filterInstSelectByOrg('user-new-org', 'user-new-inst', instId);
    const fnameInput = document.getElementById('user-new-fullname');
    if (fnameInput) fnameInput.focus();
}

function openFirstTimeSetupModal(passwordAlreadyChanged = true) {
    const pwdSection = document.getElementById('setup-admin-pwd-section');
    const p1El = document.getElementById('setup-admin-pwd');
    const p2El = document.getElementById('setup-admin-pwd-confirm');
    if (pwdSection) {
        pwdSection.style.display = passwordAlreadyChanged ? 'none' : 'block';
    }
    if (p1El) p1El.required = !passwordAlreadyChanged;
    if (p2El) p2El.required = !passwordAlreadyChanged;
    openModal('modal-first-time-setup');
}

async function handleMandatoryPasswordChange(e) {
    e.preventDefault();
    const p1 = document.getElementById('pwd-new-val').value.trim();
    const p2 = document.getElementById('pwd-confirm-val').value.trim();

    if (p1 === 'Admin*26' || p1.toLowerCase() === 'admin') {
        alert('Please choose a secure password other than the default password.');
        return;
    }

    if (p1 !== p2) {
        alert('Passwords do not match');
        return;
    }

    try {
        const res = await fetch('/api/auth/change-password', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username: currentUser.username, new_password: p1 })
        });
        const data = await res.json();
        if (data.success) {
            currentMustChangePassword = false;
            document.getElementById('pwd-new-val').value = '';
            document.getElementById('pwd-confirm-val').value = '';
            closeModal('modal-password');
            renderAuthenticatedApp();
            if (currentUser && currentUser.role === 'admin') {
                switchView('admin');
                switchAdminTab('orgs');
                if (!currentSystemConfigured) {
                    openFirstTimeSetupModal(true);
                }
            }
        } else {
            alert(data.error || 'Failed to update password');
        }
    } catch (err) {
        alert('Server communication error: ' + err.message);
    }
}

function handleLogout() {
    if (confirm('Are you sure you want to sign out of the store counter?')) {
        localStorage.removeItem('crosop_user');
        localStorage.removeItem('crosop_token');
        currentUser = null;
        showAuthScreen();
    }
}

function renderAuthenticatedApp() {
    document.getElementById('auth-container').style.display = 'none';
    document.getElementById('app-layout').style.display = 'flex';

    // Update profile in sidebar
    document.getElementById('user-display-name').textContent = currentUser.full_name || currentUser.username;
    const isAdmin = currentUser.role === 'admin';
    document.getElementById('user-display-role').textContent = isAdmin ? 'SUPER ADMIN' : (currentUser.institution_code ? `${currentUser.institution_code} STAFF` : 'STAFF OPERATOR');
    document.getElementById('user-avatar-icon').textContent = isAdmin ? '👑' : '👤';

    // Hide admin navigation for staff
    const adminNav = document.getElementById('nav-admin');
    if (adminNav) {
        adminNav.style.display = isAdmin ? 'flex' : 'none';
    }

    // Header Scope Control:
    // - Staff: Locked strictly to their assigned institute's separate database (NO switcher dropdown!)
    // - Admin: Can switch between All Institutes (Consolidated) or any individual institute
    const staffBadge = document.getElementById('staff-locked-institute-badge');
    const staffBadgeTxt = document.getElementById('staff-locked-institute-text');
    const adminDropdownWrap = document.getElementById('admin-scope-dropdown-wrap');

    if (isAdmin) {
        if (staffBadge) staffBadge.style.display = 'none';
        if (adminDropdownWrap) adminDropdownWrap.style.display = 'flex';
    } else {
        if (adminDropdownWrap) adminDropdownWrap.style.display = 'none';
        if (staffBadge) staffBadge.style.display = 'flex';
        if (staffBadgeTxt) {
            const orgPrefix = currentUser.organization_name ? `${currentUser.organization_name} • ` : '';
            const instLabel = currentUser.institution_name
                ? `${currentUser.institution_code ? currentUser.institution_code + ': ' : ''}${currentUser.institution_name}`
                : 'Unassigned Institute';
            staffBadgeTxt.textContent = `${orgPrefix}${instLabel}`;
        }
        if (currentUser.institution_id) {
            currentSelectedInstitutionId = String(currentUser.institution_id);
        }
    }

    switchView('dashboard');
    fetchSystemStatus();
    loadStaffAutocomplete();
}

// ================= CLOCK & SYSTEM STATUS =================

function startLiveClock() {
    updateClock();
    setInterval(updateClock, 1000);
}

function updateClock() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    const timeStr = `${now.getFullYear()}-${pad(now.getMonth()+1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
    const el = document.getElementById('live-time-display');
    if (el) {
        el.textContent = `${timeStr} • Google Time`;
    }
}

async function fetchSystemStatus() {
    try {
        const effId = getEffectiveInstitutionId();
        const url = `/api/status${effId && effId !== 'all' ? `?institution_id=${effId}` : ''}`;
        const data = await safeFetchJson(url);
        storeConfig.cost_per_copy = data.cost_per_copy || 1.50;
        storeConfig.paper_stock_sheets = data.paper_stock_sheets || 5000;

        const rateEl = document.getElementById('paper-rate-display');
        if (rateEl) rateEl.textContent = `₹${storeConfig.cost_per_copy.toFixed(2)}`;

        const stockEl = document.getElementById('paper-stock-display');
        if (stockEl) stockEl.textContent = `${storeConfig.paper_stock_sheets.toLocaleString()}`;

        const collegeEl = document.getElementById('header-college-title');
        if (collegeEl && data.college_name) collegeEl.textContent = data.college_name;

        const bridgeLink = document.getElementById('mobile-bridge-link');
        if (bridgeLink && data.server_url) {
            bridgeLink.textContent = `📡 Bridge: ${data.server_url}`;
            bridgeLink.href = `${data.server_url}/detective`;
        }

        currentSystemConfigured = (data.is_configured !== false);
        if (!currentMustChangePassword && !firstTimeModalDismissed && data.is_configured === false && currentUser && currentUser.role === 'admin') {
            switchView('admin');
            switchAdminTab('orgs');
            openFirstTimeSetupModal(true);
        }
    } catch (e) {
        console.warn('System status check:', e);
    }
}

// ================= VIEW NAVIGATION =================

function switchView(viewName) {
    if (viewName === 'admin' && currentUser && currentUser.role !== 'admin') {
        alert('Access Denied: Administrator permissions required.');
        return;
    }

    currentView = viewName;

    // Update active nav button
    document.querySelectorAll('.sidebar-nav .nav-item').forEach(item => {
        const oc = (item.getAttribute('onclick') || '').toLowerCase();
        item.classList.toggle('active', oc.includes(`'${viewName.toLowerCase()}'`));
    });

    // Toggle view visibility
    document.querySelectorAll('.view-page').forEach(page => {
        page.classList.remove('active');
    });

    const target = document.getElementById(`view-${viewName}`);
    if (target) {
        target.classList.add('active');
    }

    // Update Top Breadcrumb
    const titles = {
        dashboard: ["Executive Dashboard", "Real-time operational overview and performance indicators"],
        pos: ["POS / Billing Counter", "Rapid point-of-sale checkout (Cash & UPI) and Staff official requisitions"],
        paper: ["Anti-Paper Loss & Photocopy Audit", "Track every sheet: Personal paid (Cash/UPI) vs Audited official free copies"],
        inventory: ["Inventory Catalog & Stock Control", "Monitor stock levels with automatic product code generation"],
        requests: ["Staff Procurement Requests", "Review items and stationery requested by faculty and staff for store procurement"],
        ledger: ["Financial Ledger & Analytics", "Custom date range transaction analysis, payment breakdown, and Excel exports"],
        cashupi: ["Cash vs UPI Reconciliation", "Clearly differentiate physical Cash drawer totals vs UPI/QR settlements"],
        staffhistory: ["Staff Official Purchase History", "All-time and date-based official free items & copy history per staff member"],
        ai: ["Store AI Assistant", "Natural language queries for sales analytics, stock alerts, and anti-paper loss audits"],
        admin: ["System Administration & Control", "Manage organizations, institutes, staff credentials, and mobile bridge"]
    };

    if (titles[viewName]) {
        document.getElementById('page-title').textContent = titles[viewName][0];
        document.getElementById('page-subtitle').textContent = titles[viewName][1];
    }

    // Refresh view data
    refreshCurrentView();
}

function refreshCurrentView() {
    fetchSystemStatus();
    if (currentView === 'dashboard') loadDashboardData();
    else if (currentView === 'pos') loadPosCatalog();
    else if (currentView === 'paper') loadPaperAuditData();
    else if (currentView === 'inventory') loadInventoryData();
    else if (currentView === 'requests') loadRequestsData();
    else if (currentView === 'ledger') loadLedgerData();
    else if (currentView === 'cashupi') loadCashUpiPage();
    else if (currentView === 'staffhistory') loadDedicatedStaffHistory();
    else if (currentView === 'ai') loadAiBriefing();
    else if (currentView === 'admin') loadAdminData();
}

// ================= VIEW 1: DASHBOARD =================

async function loadDashboardData() {
    try {
        const effId = getEffectiveInstitutionId();
        const url = `/api/dashboard${effId && effId !== 'all' ? `?institution_id=${effId}` : ''}`;
        const res = await apiFetch(url);
        const data = await res.json();
        if (!res.ok) {
            console.warn('Dashboard error:', data.error);
            return;
        }

        document.getElementById('dash-revenue').textContent = `₹${data.today_revenue.toFixed(2)}`;
        document.getElementById('dash-trans-count').textContent = `${data.today_transactions} Sales Transactions`;
        document.getElementById('dash-copies-paid').textContent = `${data.copies_paid_count} Sheets`;
        document.getElementById('dash-copies-rev').textContent = `₹${data.copies_paid_revenue.toFixed(2)} Copy Revenue`;
        document.getElementById('dash-copies-official').textContent = `${data.copies_official_count} Sheets`;
        document.getElementById('dash-paper-stock').textContent = data.paper_stock_sheets.toLocaleString();

        const profitEl = document.getElementById('dash-today-profit');
        if (profitEl) profitEl.textContent = `₹${(data.today_profit || 0).toFixed(2)}`;
        const costEl = document.getElementById('dash-today-cost');
        if (costEl) costEl.textContent = `COGS & Paper: ₹${(data.today_cost || 0).toFixed(2)}`;

        const staffValEl = document.getElementById('dash-staff-issues-val');
        if (staffValEl) staffValEl.textContent = `₹${(data.today_staff_issues_value || 0).toFixed(2)}`;
        const staffCntEl = document.getElementById('dash-staff-issues-count');
        if (staffCntEl) staffCntEl.textContent = `${data.today_staff_issues_count || 0} Requisitions Today`;

        if (data.institutions && currentUser && currentUser.role === 'admin') {
            populateInstituteSwitcher(data.institutions);
        }

        // Show Institute-Wise Sales & Profit Breakdown when Admin views All Institutes
        const bdCard = document.getElementById('dash-institute-breakdown-card');
        const bdTbody = document.getElementById('dash-institute-breakdown-tbody');
        if (bdCard && bdTbody) {
            const isConsolidatedAdmin = currentUser && currentUser.role === 'admin' && effId === 'all' && data.institute_breakdown && data.institute_breakdown.length > 0;
            bdCard.style.display = isConsolidatedAdmin ? 'block' : 'none';
            if (isConsolidatedAdmin) {
                bdTbody.innerHTML = '';
                data.institute_breakdown.forEach(b => {
                    const tr = document.createElement('tr');
                    tr.innerHTML = `
                        <td><b style="font-family: monospace; color: #C2410C;">${b.code}</b></td>
                        <td><b>${b.name}</b></td>
                        <td><span style="color: #64748B;">${b.organization_name || '-'}</span></td>
                        <td><b style="color: #0F172A;">₹${(b.revenue || 0).toFixed(2)}</b></td>
                        <td style="color: #B91C1C;">₹${(b.cost || 0).toFixed(2)}</td>
                        <td><b style="color: #059669;">₹${(b.profit || 0).toFixed(2)}</b></td>
                        <td><span style="background: #DCFCE7; color: #15803D; padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 700;">${b.margin_pct || 0}%</span></td>
                        <td>${b.transactions || 0}</td>
                        <td><button type="button" class="btn-header-secondary" style="padding: 3px 10px; font-size: 11px;" onclick="handleInstituteChange('${b.institution_id}')">Inspect ➔</button></td>
                    `;
                    bdTbody.appendChild(tr);
                });
            }
        }

        // Cache and render recent sales feed
        cachedDashboardSales = data.recent_sales || [];
        renderDashboardRecentFeed();

        // Load Staff Usage Tracker for current active date range
        loadStaffUsageData();

        // Restock alerts
        const alertsList = document.getElementById('dash-alerts-list');
        alertsList.innerHTML = '';
        if (data.out_of_stock_count > 0 || data.low_stock_count > 0) {
            if (data.out_of_stock_count > 0) {
                alertsList.innerHTML += `
                    <div class="alert-clickable" onclick="showStockFilterView('OUT')" style="background: #FEE2E2; border: 1.5px solid #EF4444; border-radius: 8px; padding: 12px; margin-bottom: 8px; color: #991B1B; cursor: pointer; transition: transform 0.15s ease;" title="Click to view out of stock items">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <b>⚠️ ${data.out_of_stock_count} Items Out of Stock!</b>
                            <span style="background: #EF4444; color: white; padding: 2px 8px; border-radius: 10px; font-size: 11px; font-weight: 800;">View Items ➔</span>
                        </div>
                        <div style="font-size: 11px; margin-top: 4px;">Click to view all items requiring urgent restocking.</div>
                    </div>
                `;
            }
            if (data.low_stock_count > 0) {
                alertsList.innerHTML += `
                    <div class="alert-clickable" onclick="showStockFilterView('LOW')" style="background: #FEF3C7; border: 1.5px solid #F59E0B; border-radius: 8px; padding: 12px; margin-bottom: 8px; color: #92400E; cursor: pointer; transition: transform 0.15s ease;" title="Click to view low stock items">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <b>⚡ ${data.low_stock_count} Items Low Stock Warning!</b>
                            <span style="background: #F59E0B; color: white; padding: 2px 8px; border-radius: 10px; font-size: 11px; font-weight: 800;">View Items ➔</span>
                        </div>
                        <div style="font-size: 11px; margin-top: 4px;">Click to view items running below alert threshold.</div>
                    </div>
                `;
            }
        } else {
            alertsList.innerHTML = `<div style="background: #ECFDF5; border: 1px solid #A7F3D0; border-radius: 8px; padding: 16px; color: #065F46; text-align: center; font-weight: 700;">✅ All stock levels healthy!</div>`;
        }

    } catch (e) {
        console.error('Failed to load dashboard:', e);
    }
}

function filterDashboardRecentFeed(type) {
    dashboardRecentFeedFilter = type;
    ['all', 'paid', 'staff', 'copy'].forEach(t => {
        const btn = document.getElementById(`dash-feed-btn-${t}`);
        if (btn) btn.classList.toggle('active', t === type.toLowerCase());
    });
    renderDashboardRecentFeed();
}

function renderDashboardRecentFeed() {
    const tbody = document.getElementById('dash-recent-sales-tbody');
    if (!tbody) return;
    tbody.innerHTML = '';

    let list = cachedDashboardSales || [];
    if (dashboardRecentFeedFilter === 'PAID') {
        list = list.filter(s => s.sale_type === 'ITEM_SALE' && s.payment_mode !== 'Free_Staff_College');
    } else if (dashboardRecentFeedFilter === 'STAFF') {
        list = list.filter(s => s.sale_type === 'STAFF_COLLEGE_ISSUE' || s.payment_mode === 'Free_Staff_College');
    } else if (dashboardRecentFeedFilter === 'COPY') {
        list = list.filter(s => s.sale_type === 'COPY_PAID' || s.sale_type === 'COPY_OFFICIAL');
    }

    if (list.length > 0) {
        list.forEach(s => {
            const tr = document.createElement('tr');
            let typeBadge = '';
            let amtDisplay = '';
            let payBadge = '';
            let itemDisplay = '';

            if (s.sale_type === 'STAFF_COLLEGE_ISSUE' || s.payment_mode === 'Free_Staff_College') {
                typeBadge = `<span style="background: #FFF7ED; color: #C2410C; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 800;">🏛️ Staff Issue</span>`;
                const val = s.total_item_value || 0;
                amtDisplay = `<span style="color: #16A34A; font-weight: 800; font-size: 12px;">FREE</span> <div style="font-size: 10px; color: #64748B;">Val: ₹${val.toFixed(2)}</div>`;
                payBadge = `<span style="background: #FFF7ED; color: #C2410C; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 700;">College Free</span>`;
                itemDisplay = `
                    <div>
                        <span style="background: #FFEDD5; color: #3730A3; font-family: monospace; font-size: 11px; font-weight: 700; padding: 1px 5px; border-radius: 4px;">${s.customer_staff_id || 'STF'}</span>
                        <b style="color: #9A3412; margin-left: 4px;">${s.customer_staff_name || 'Staff'}</b>
                        <span style="font-size: 11px; color: #64748B;">(${s.department || 'General'})</span>
                    </div>
                    <div style="font-size: 11px; color: #334155; margin-top: 2px;">Items: <b>${s.items || 'Store Supplies'}</b></div>
                    <div style="font-size: 10px; color: #64748B;">Purpose: <i>${s.purpose || 'Official Use'}</i></div>
                `;
            } else if (s.sale_type === 'COPY_OFFICIAL' || s.payment_mode === 'Free_Official') {
                typeBadge = `<span style="background: #FEF3C7; color: #B45309; padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 700;">📄 Free Copy</span>`;
                amtDisplay = `<span style="color: #10B981; font-weight: 800; font-size: 12px;">FREE</span>`;
                payBadge = `<span style="background: #F1F5F9; color: #475569; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 700;">College Free</span>`;
                itemDisplay = `
                    <div>
                        <span style="background: #FEF3C7; color: #B45309; font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 4px;">${s.customer_staff_id || 'AUD'}</span>
                        <b style="color: #92400E; margin-left: 4px;">${s.official_staff_name || s.customer_staff_name || 'Staff Member'}</b>
                        <span style="background: #FEF3C7; color: #B45309; padding: 1px 6px; border-radius: 4px; font-size: 11px; font-weight: 700; margin-left: 6px;">${s.num_copies || ''} sheets</span>
                    </div>
                    <div style="font-size: 11px; color: #64748B; margin-top: 2px;">Dept: ${s.department || 'General'} • Reason: <i>${s.reason || s.purpose || 'Official copy'}</i></div>
                `;
            } else if (s.sale_type === 'COPY_PAID') {
                typeBadge = `<span style="background: #F3E8FF; color: #7E22CE; padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 700;">📄 Paid Copy</span>`;
                amtDisplay = `<b style="color: #EA580C; font-size: 13px;">₹${s.total_amount.toFixed(2)}</b>`;
                payBadge = `<span style="background: #FFF7ED; color: #C2410C; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 700;">${s.payment_mode}</span>`;
                itemDisplay = `<span style="font-weight: 600; color: #1E293B;">${s.items || 'Paid Photocopies'}</span>`;
            } else {
                typeBadge = `<span style="background: #FFEDD5; color: #C2410C; padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 700;">🛒 Store Sale</span>`;
                amtDisplay = `<b style="color: #EA580C; font-size: 13px;">₹${s.total_amount.toFixed(2)}</b>`;
                payBadge = `<span style="background: #FFF7ED; color: #C2410C; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 700;">${s.payment_mode}</span>`;
                itemDisplay = `<span style="font-weight: 600; color: #1E293B;">${s.items || 'Store Item'}</span>`;
            }

            tr.innerHTML = `
                <td><b style="font-family: monospace; color: #0F172A;">${s.receipt_no}</b></td>
                <td>${typeBadge}</td>
                <td style="max-width: 340px; font-size: 12px;">${itemDisplay}</td>
                <td>${amtDisplay}</td>
                <td>${payBadge}</td>
                <td><span style="color: #475569; font-weight: 600;">${s.staff_name}</span></td>
                <td style="color: #64748B; font-size: 11px; font-family: monospace;">${s.timestamp}</td>
            `;
            tbody.appendChild(tr);
        });
    } else {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: #94A3B8; padding: 25px;">No transactions found matching this filter.</td></tr>`;
    }
}

// ================= STAFF INSTITUTIONAL USAGE TRACKER =================

function setStaffDateRange(range) {
    ['today', '7days', 'month', 'all'].forEach(r => {
        const chip = document.getElementById(`chip-staff-${r}`);
        if (chip) chip.classList.toggle('active', r === range);
    });

    const today = new Date();
    const pad = n => String(n).padStart(2, '0');
    const fmt = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const todayStr = fmt(today);
    let start = '', end = todayStr;

    if (range === 'today') {
        start = todayStr;
    } else if (range === '7days') {
        const d = new Date();
        d.setDate(d.getDate() - 7);
        start = fmt(d);
    } else if (range === 'month') {
        const d = new Date(today.getFullYear(), today.getMonth(), 1);
        start = fmt(d);
    } else if (range === 'all') {
        start = '2025-01-01';
        end = '2030-12-31';
    }

    const startInput = document.getElementById('staff-tracker-start');
    const endInput = document.getElementById('staff-tracker-end');
    if (startInput) startInput.value = start;
    if (endInput) endInput.value = end;
    loadStaffUsageData();
}

function debounceStaffSearch() {
    clearTimeout(staffTrackerSearchTimer);
    staffTrackerSearchTimer = setTimeout(() => {
        loadStaffUsageData();
    }, 300);
}

async function loadStaffUsageData() {
    const startInput = document.getElementById('staff-tracker-start');
    const endInput = document.getElementById('staff-tracker-end');
    const searchInput = document.getElementById('staff-tracker-search');
    const deptSelect = document.getElementById('staff-tracker-dept');
    const sortSelect = document.getElementById('staff-tracker-sort');

    if (!startInput || !endInput) return;

    if (!startInput.value || !endInput.value) {
        const today = new Date();
        const pad = n => String(n).padStart(2, '0');
        const fmt = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
        const firstOfMonth = new Date(today.getFullYear(), today.getMonth(), 1);
        if (!startInput.value) startInput.value = fmt(firstOfMonth);
        if (!endInput.value) endInput.value = fmt(today);
    }

    const start = startInput.value;
    const end = endInput.value;
    const search = searchInput ? searchInput.value.trim() : '';
    const deptVal = deptSelect ? deptSelect.value : '';
    const sortVal = sortSelect ? sortSelect.value : 'value_desc';

    const tbody = document.getElementById('staff-tracker-tbody');
    if (!tbody) return;

    try {
        const effId = getEffectiveInstitutionId();
        let url = `/api/staff-usage?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}&sort_by=${encodeURIComponent(sortVal)}`;
        if (search) url += `&search=${encodeURIComponent(search)}`;
        if (deptVal) url += `&department=${encodeURIComponent(deptVal)}`;
        if (effId && effId !== 'all') url += `&institution_id=${effId}`;

        const data = await safeFetchJson(url);
        staffTrackerData = data.staff_list || [];

        if (deptSelect && Array.isArray(data.departments)) {
            const prev = deptSelect.value;
            deptSelect.innerHTML = `<option value="">All Departments</option>` +
                data.departments.map(d => `<option value="${d}">${d}</option>`).join('');
            if (prev && deptSelect.querySelector(`option[value="${prev}"]`)) {
                deptSelect.value = prev;
            }
        }

        // Update Summary Bar
        const summary = data.summary || {};
        const countEl = document.getElementById('staff-summary-count');
        const valEl = document.getElementById('staff-summary-value');
        const itemsEl = document.getElementById('staff-summary-items');
        const copiesEl = document.getElementById('staff-summary-copies');

        if (countEl) countEl.textContent = `${summary.total_staff_count || 0} Staff`;
        if (valEl) valEl.textContent = `₹${(summary.grand_total_items_value || 0).toFixed(2)}`;
        if (itemsEl) itemsEl.textContent = `${summary.grand_total_items_count || 0} Units`;
        if (copiesEl) copiesEl.textContent = `${summary.grand_total_copies_sheets || 0} Sheets`;

        tbody.innerHTML = '';
        if (staffTrackerData.length === 0) {
            tbody.innerHTML = `<tr><td colspan="8" style="text-align: center; color: #94A3B8; padding: 25px;">No staff institutional requisitions or copies found for selected dates.</td></tr>`;
            return;
        }

        staffTrackerData.forEach((st, idx) => {
            const phoneBadge = st.staff_phone
                ? `<div style="font-size: 11px; color: #C2410C; font-weight: 600;">📞 ${st.staff_phone}</div>`
                : `<div style="font-size: 10px; color: #94A3B8;">No phone saved</div>`;
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><span style="background: #FFF7ED; color: #C2410C; font-family: monospace; font-size: 11px; font-weight: 800; padding: 2px 7px; border-radius: 4px;">${st.staff_id}</span></td>
                <td><b style="color: #0F172A; font-size: 13px;">${st.staff_name}</b>${phoneBadge}</td>
                <td><span style="color: #475569; font-weight: 600;">${st.department}</span></td>
                <td><b style="color: #7E22CE; font-size: 13px;">${st.total_items_count} units</b></td>
                <td><b style="color: #16A34A; font-size: 13px;">₹${st.total_items_value.toFixed(2)}</b></td>
                <td><span style="background: #FFFBEB; color: #B45309; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 12px;">${st.total_copies_sheets} sheets</span></td>
                <td><span style="color: #64748B; font-weight: 600;">${st.total_issues_count} visits</span></td>
                <td>
                    <button type="button" class="btn-header-secondary" onclick="viewStaffDetails(${idx})" style="padding: 4px 10px; font-size: 11px; background: #EA580C; color: white; border: none; font-weight: 700; cursor: pointer;">🔍 Full History</button>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        console.error('Failed to load staff usage data:', e);
    }
}

function viewStaffDetails(idx) {
    const st = staffTrackerData[idx];
    if (!st) return;

    const nameEl = document.getElementById('staff-modal-name');
    const subEl = document.getElementById('staff-modal-sub');
    const valEl = document.getElementById('staff-modal-val');
    const qtyEl = document.getElementById('staff-modal-items-qty');
    const copyEl = document.getElementById('staff-modal-copies');

    if (nameEl) nameEl.innerHTML = `<span>👤</span> ${st.staff_name}`;
    if (subEl) subEl.textContent = `Staff ID: ${st.staff_id} • Dept: ${st.department}${st.staff_phone ? ' • 📞 ' + st.staff_phone : ''}`;
    if (valEl) valEl.textContent = `₹${st.total_items_value.toFixed(2)}`;
    if (qtyEl) qtyEl.textContent = `${st.total_items_count} Units`;
    if (copyEl) copyEl.textContent = `${st.total_copies_sheets} Sheets`;

    // Breakdown
    const bTbody = document.getElementById('staff-modal-breakdown-tbody');
    if (bTbody) {
        bTbody.innerHTML = '';
        if (st.items_breakdown && st.items_breakdown.length > 0) {
            st.items_breakdown.forEach(it => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><b>${it.item_name}</b></td>
                    <td><span style="font-weight: 700; color: #7E22CE;">${it.quantity}</span></td>
                    <td>₹${it.unit_price ? it.unit_price.toFixed(2) : '0.00'}</td>
                    <td><b style="color: #16A34A;">₹${it.total_value.toFixed(2)}</b></td>
                `;
                bTbody.appendChild(tr);
            });
        } else {
            bTbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: #94A3B8; padding: 12px;">No specific store items recorded.</td></tr>`;
        }
    }

    // Activity
    const aTbody = document.getElementById('staff-modal-activity-tbody');
    if (aTbody) {
        aTbody.innerHTML = '';
        if (st.activity && st.activity.length > 0) {
            st.activity.forEach(act => {
                const tr = document.createElement('tr');
                const typeBadge = act.type === 'ITEM_ISSUE'
                    ? `<span style="background: #FFF7ED; color: #C2410C; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 800;">🏛️ Supplies</span>`
                    : `<span style="background: #FEF3C7; color: #B45309; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 800;">📄 Copies</span>`;
                tr.innerHTML = `
                    <td style="font-size: 11px; font-family: monospace;">${act.timestamp}</td>
                    <td><b style="font-family: monospace; font-size: 11px;">${act.receipt_no}</b></td>
                    <td>${typeBadge}</td>
                    <td style="font-size: 11px; max-width: 200px;">${act.summary}</td>
                    <td style="font-size: 11px; color: #475569;"><i>${act.purpose}</i></td>
                    <td style="font-size: 11px; color: #64748B;">${act.operator}</td>
                `;
                aTbody.appendChild(tr);
            });
        } else {
            aTbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: #94A3B8; padding: 12px;">No activity logs found.</td></tr>`;
        }
    }

    openModal('modal-staff-details');
}

function exportStaffUsageExcel() {
    const start = document.getElementById('staff-tracker-start').value;
    const end = document.getElementById('staff-tracker-end').value;
    window.location.href = appendScopeParams(`/api/staff-usage/export?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`);
}

function exportStaffUsagePdf() {
    const start = document.getElementById('staff-tracker-start').value;
    const end = document.getElementById('staff-tracker-end').value;
    window.location.href = appendScopeParams(`/api/staff-usage/export-pdf?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`);
}

function showStockFilterView(filterType) {
    switchView('inventory');
    const filterSelect = document.getElementById('inv-status-filter');
    if (filterSelect) {
        filterSelect.value = filterType;
    }
    const searchInput = document.getElementById('inv-search-input');
    if (searchInput) {
        searchInput.value = '';
    }
    loadInventoryData();
}

// ================= VIEW 2: VISUAL POS COUNTER =================

async function loadPosCatalog() {
    try {
        const effId = getEffectiveInstitutionId();
        const url = `/api/inventory${effId && effId !== 'all' ? `?institution_id=${effId}` : ''}`;
        const res = await apiFetch(url);
        const data = await res.json();
        posCatalog = data.items || [];
        filterPosCatalog();
    } catch (e) {
        console.error('Failed to load POS catalog:', e);
    }
}

function setPosCategory(cat) {
    posCategory = cat;
    document.querySelectorAll('#pos-cat-bar .category-pill').forEach(pill => {
        if ((cat === 'ALL' && pill.textContent.includes('All')) || pill.textContent.toLowerCase() === cat.toLowerCase()) {
            pill.classList.add('active');
        } else {
            pill.classList.remove('active');
        }
    });
    filterPosCatalog();
}

function filterPosCatalog() {
    const query = document.getElementById('pos-search-input').value.trim().toLowerCase();
    const grid = document.getElementById('pos-tiles-grid');
    grid.innerHTML = '';

    const filtered = posCatalog.filter(it => {
        const matchesCat = (posCategory === 'ALL') || (it.category.toLowerCase() === posCategory.toLowerCase());
        const matchesQuery = !query || it.name.toLowerCase().includes(query) || it.item_code.toLowerCase().includes(query);
        return matchesCat && matchesQuery;
    });

    if (filtered.length === 0) {
        grid.innerHTML = `<div style="grid-column: 1/-1; text-align: center; color: #94A3B8; padding: 40px;">No matching items found.</div>`;
        return;
    }

    filtered.forEach(it => {
        const card = document.createElement('div');
        card.className = 'product-card';
        card.onclick = () => addProductToCart(it);

        let stockClass = 'stock-ok';
        let stockText = `Stock: ${it.stock_quantity}`;
        if (it.stock_quantity <= 0) {
            stockClass = 'stock-out';
            stockText = 'Out of stock';
        } else if (it.stock_quantity <= it.min_alert_stock) {
            stockClass = 'stock-low';
            stockText = `Low: ${it.stock_quantity}`;
        }

        const catIcons = {
            'notebooks': '📓',
            'notebook': '📓',
            'stationery': '✏️',
            'paper': '📄',
            'electronics': '🔌',
            'drawing': '🎨',
            'books': '📚',
            'book': '📚',
            'general': '📦'
        };
        const catKey = (it.category || '').toLowerCase();
        const icon = catIcons[catKey] || '📦';

        card.innerHTML = `
            <div class="card-top-row">
                <span class="card-cat-tag">${icon} ${it.category}</span>
                <span class="card-stock-tag ${stockClass}">${stockText}</span>
            </div>
            <div style="display: flex; align-items: center; gap: 10px; margin: 10px 0;">
                <div style="width: 38px; height: 38px; border-radius: 8px; background: #F1F5F9; display: flex; align-items: center; justify-content: center; font-size: 20px; flex-shrink: 0;">
                    ${icon}
                </div>
                <div style="flex: 1; min-width: 0;">
                    <div class="card-item-name" style="margin: 0; font-size: 13px; font-weight: 800; color: #0F172A;" title="${it.name}">${it.name}</div>
                    <div style="font-size: 11px; color: #94A3B8; font-weight: 600; margin-top: 2px;">Code: ${it.item_code}</div>
                </div>
            </div>
            <div style="display: flex; justify-content: space-between; align-items: flex-end; margin-top: auto; padding-top: 6px; border-top: 1px dashed #E2E8F0;">
                <div>
                    <span style="font-size: 10px; color: #64748B; font-weight: 700; text-transform: uppercase;">Rate / ${it.unit || 'Pcs'}</span>
                    <div class="card-price-display" style="font-size: 16px;">₹${it.unit_price.toFixed(2)}</div>
                </div>
                <span style="background: #FFF7ED; color: #EA580C; font-weight: 800; font-size: 11px; padding: 4px 10px; border-radius: 6px;">+ Add</span>
            </div>
        `;
        grid.appendChild(card);
    });
}

function addProductToCart(item) {
    if (item.stock_quantity <= 0) {
        alert(`'${item.name}' is currently out of stock!`);
        return;
    }

    const existing = cart.find(x => x.id === item.id);
    if (existing) {
        if (existing.qty >= item.stock_quantity) {
            alert(`Cannot add more than remaining stock (${item.stock_quantity})`);
            return;
        }
        existing.qty += 1;
        existing.subtotal = existing.qty * existing.price;
    } else {
        cart.push({
            id: item.id,
            code: item.item_code,
            name: item.name,
            price: item.unit_price,
            qty: 1,
            subtotal: item.unit_price,
            max_stock: item.stock_quantity
        });
    }
    renderCart();
}

function setPosSaleMode(mode) {
    posSaleMode = mode;
    const paidBtn = document.getElementById('pos-mode-btn-paid');
    const staffBtn = document.getElementById('pos-mode-btn-staff');
    if (paidBtn) paidBtn.classList.toggle('active', mode === 'PAID');
    if (staffBtn) staffBtn.classList.toggle('active', mode === 'STAFF');

    const staffBox = document.getElementById('pos-staff-issue-box');
    const payWrapper = document.getElementById('pos-payment-methods-wrapper');
    const staffNotice = document.getElementById('pos-staff-payment-notice');
    const totalTitle = document.getElementById('pos-total-title');
    const completeBtn = document.getElementById('btn-complete-pos-sale');

    if (mode === 'STAFF') {
        if (staffBox) staffBox.style.display = 'block';
        if (payWrapper) payWrapper.style.display = 'none';
        if (staffNotice) staffNotice.style.display = 'block';
        if (totalTitle) totalTitle.textContent = 'Free Requisition:';
        if (completeBtn) completeBtn.innerHTML = '<span>ISSUE TO STAFF (COLLEGE FREE) ➔</span>';
    } else {
        if (staffBox) staffBox.style.display = 'none';
        if (payWrapper) payWrapper.style.display = 'block';
        if (staffNotice) staffNotice.style.display = 'none';
        if (totalTitle) totalTitle.textContent = 'Total Payable:';
        if (completeBtn) completeBtn.innerHTML = '<span>COMPLETE SALE ➔</span>';
    }
    renderCart();
}

function _updateStaffMatchBadge(badgeId, matchedStaff) {
    const badge = document.getElementById(badgeId);
    if (!badge) return;
    if (matchedStaff) {
        badge.textContent = `✅ Existing Staff (${matchedStaff.staff_id || matchedStaff.staff_id_code})`;
        badge.style.background = '#DCFCE7';
        badge.style.color = '#166534';
    } else {
        badge.textContent = '🆕 New Staff: ID & Contact will be registered';
        badge.style.background = '#FFEDD5';
        badge.style.color = '#C2410C';
    }
}

function onStaffIdInput() {
    const idInput = document.getElementById('pos-staff-id');
    if (!idInput) return;
    const val = idInput.value.trim().toUpperCase();
    const match = val && staffBeneficiaryList
        ? staffBeneficiaryList.find(s => (s.staff_id || s.staff_id_code || '').toUpperCase() === val)
        : null;
    _updateStaffMatchBadge('pos-staff-status-badge', match);
    if (match) {
        const nameInput = document.getElementById('pos-staff-name');
        const deptInput = document.getElementById('pos-staff-dept');
        const phoneInput = document.getElementById('pos-staff-phone');
        if (nameInput && match.name) nameInput.value = match.name;
        if (deptInput && match.dept) deptInput.value = match.dept;
        if (phoneInput && match.phone) phoneInput.value = match.phone;
    }
}

function onStaffNameSelected() {
    const nameInput = document.getElementById('pos-staff-name');
    if (!nameInput) return;
    const val = nameInput.value.trim().toLowerCase();
    const match = val && staffBeneficiaryList
        ? staffBeneficiaryList.find(s => (s.name || s.full_name || '').toLowerCase() === val)
        : null;
    _updateStaffMatchBadge('pos-staff-status-badge', match);
    if (match) {
        const idInput = document.getElementById('pos-staff-id');
        const deptInput = document.getElementById('pos-staff-dept');
        const phoneInput = document.getElementById('pos-staff-phone');
        if (idInput && (match.staff_id || match.staff_id_code)) idInput.value = match.staff_id || match.staff_id_code;
        if (deptInput && match.dept) deptInput.value = match.dept;
        if (phoneInput && match.phone) phoneInput.value = match.phone;
    }
}

function setPosPurpose(p) {
    const purpInput = document.getElementById('pos-staff-purpose');
    if (purpInput) purpInput.value = p;
}

function renderCart() {
    const container = document.getElementById('cart-items-container');
    const countPill = document.getElementById('cart-count-pill');
    const totalEl = document.getElementById('cart-total-amount');

    container.innerHTML = '';
    if (cart.length === 0) {
        container.innerHTML = `
            <div class="cart-empty-state">
                <span style="font-size: 28px;">🛒</span>
                <span>Cart is empty. Tap any product on the left to add.</span>
            </div>
        `;
        countPill.textContent = '0 Items';
        totalEl.textContent = '₹0.00';
        return;
    }

    let total = 0;
    let itemCount = 0;

    cart.forEach((it, idx) => {
        total += it.subtotal;
        itemCount += it.qty;

        const row = document.createElement('div');
        row.className = 'cart-row';
        row.innerHTML = `
            <div class="cart-item-info">
                <div class="cart-item-title">${it.name}</div>
                <div class="cart-item-rate">₹${it.price.toFixed(2)} each</div>
            </div>
            <div class="cart-stepper">
                <button type="button" class="step-btn" onclick="stepCartQty(${idx}, -1)">−</button>
                <span class="step-qty">${it.qty}</span>
                <button type="button" class="step-btn" onclick="stepCartQty(${idx}, 1)">+</button>
            </div>
            <div class="cart-subtotal-val">₹${it.subtotal.toFixed(2)}</div>
            <button type="button" class="cart-del-btn" onclick="removeCartItem(${idx})">✕</button>
        `;
        container.appendChild(row);
    });

    countPill.textContent = `${itemCount} Items`;
    if (posSaleMode === 'STAFF') {
        totalEl.innerHTML = `<span style="color: #16A34A; font-weight: 900;">₹0.00</span> <span style="font-size: 11px; color: #64748B; font-weight: 600;">(Val: ₹${total.toFixed(2)})</span>`;
    } else {
        totalEl.textContent = `₹${total.toFixed(2)}`;
    }
}

function stepCartQty(idx, change) {
    if (!cart[idx]) return;
    const newQty = cart[idx].qty + change;
    if (newQty <= 0) {
        cart.splice(idx, 1);
    } else {
        if (newQty > cart[idx].max_stock) {
            alert(`Stock limit reached (${cart[idx].max_stock})`);
            return;
        }
        cart[idx].qty = newQty;
        cart[idx].subtotal = cart[idx].qty * cart[idx].price;
    }
    renderCart();
}

function removeCartItem(idx) {
    cart.splice(idx, 1);
    renderCart();
}

function clearCart() {
    cart = [];
    renderCart();
}

function setPaymentMethod(method) {
    selectedPaymentMethod = method;
    document.querySelectorAll('.pay-btn').forEach(btn => btn.classList.remove('active'));
    const target = document.getElementById(`pay-btn-${method.toLowerCase()}`);
    if (target) target.classList.add('active');
}

async function checkoutPosCart() {
    if (cart.length === 0) {
        alert('Cart is empty. Please select products to complete a sale.');
        return;
    }

    const effId = getEffectiveInstitutionId();
    if (!effId || effId === 'all') {
        alert('Please select a specific Institute from the top Scope dropdown before completing a POS sale.');
        return;
    }

    const payload = {
        items: cart,
        staff_name: (currentUser && (currentUser.full_name || currentUser.username)) || "Store Operator",
        institution_id: parseInt(effId)
    };

    if (posSaleMode === 'STAFF') {
        const stfId = document.getElementById('pos-staff-id').value.trim();
        const stfName = document.getElementById('pos-staff-name').value.trim();
        const stfPhone = (document.getElementById('pos-staff-phone')?.value || '').trim();
        const stfDept = document.getElementById('pos-staff-dept').value.trim();
        const stfPurpose = document.getElementById('pos-staff-purpose').value.trim();

        if (!stfName) {
            alert('Please provide Staff Full Name for Institutional Requisition.');
            document.getElementById('pos-staff-name').focus();
            return;
        }
        const existingMatch = staffBeneficiaryList.find(s =>
            (stfId && (s.staff_id || '').toUpperCase() === stfId.toUpperCase()) ||
            (s.name || '').toLowerCase() === stfName.toLowerCase()
        );
        if (!existingMatch && !stfPhone) {
            alert('First-time staff registration requires a Contact Phone Number.');
            document.getElementById('pos-staff-phone')?.focus();
            return;
        }

        payload.sale_type = 'STAFF_COLLEGE_ISSUE';
        payload.payment_mode = 'Free_Staff_College';
        payload.customer_staff_id = stfId;
        payload.customer_staff_name = stfName;
        payload.customer_staff_phone = stfPhone;
        payload.department = stfDept || 'General Administration';
        payload.purpose = stfPurpose || 'Official College Use';
        payload.notes = `Staff Institutional Requisition: ${stfName} (${stfId || 'AUTO'} • ${payload.department}) - ${payload.purpose}`;
    } else {
        payload.sale_type = 'ITEM_SALE';
        payload.payment_mode = selectedPaymentMethod;
        payload.notes = "POS Counter Customer Sale";
    }

    try {
        const res = await apiFetch('/api/pos/checkout', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (data.success) {
            displayPrintableReceipt(data.receipt);
            clearCart();
            if (posSaleMode === 'STAFF') {
                document.getElementById('pos-staff-id').value = '';
                document.getElementById('pos-staff-name').value = '';
                if (document.getElementById('pos-staff-phone')) document.getElementById('pos-staff-phone').value = '';
                document.getElementById('pos-staff-dept').value = '';
                document.getElementById('pos-staff-purpose').value = '';
                _updateStaffMatchBadge('pos-staff-status-badge', null);
                if (data.created_new_staff && data.receipt && data.receipt.customer_staff_id) {
                    alert(`🆕 First-time Staff Registered!\nStaff ID: ${data.receipt.customer_staff_id}\nName: ${data.receipt.customer_staff_name}`);
                }
            }
            loadPosCatalog(); // refresh stock numbers
            loadStaffAutocomplete(); // register new staff in autocomplete
        } else {
            alert(data.error || 'Checkout failed');
        }
    } catch (e) {
        alert('Server connection error during checkout: ' + e.message);
    }
}

function displayPrintableReceipt(receipt) {
    const area = document.getElementById('receipt-print-area');
    let itemsText = '';
    receipt.items.forEach(it => {
        itemsText += `${it.name.padEnd(20).substring(0, 20)} x${String(it.qty).padEnd(2)} ₹${it.subtotal.toFixed(2)}\n`;
    });

    const isStaff = receipt.sale_type === 'STAFF_COLLEGE_ISSUE' || receipt.payment_mode === 'Free_Staff_College';
    let extraStaffInfo = '';
    if (isStaff) {
        extraStaffInfo = `Staff ID   : ${receipt.customer_staff_id || '-'}\nBeneficiary: ${receipt.customer_staff_name || '-'}\nContact    : ${receipt.customer_staff_phone || '-'}\nDepartment : ${receipt.department || '-'}\nPurpose    : ${receipt.purpose || '-'}\nCatalog Val: ₹${(receipt.catalog_value || 0).toFixed(2)}\n`;
    }

    area.innerHTML = `
========================================
       ${(receipt.institution_name || 'CROSOP COLLEGE CENTRAL STORE').toUpperCase().substring(0, 38)}
       Managed with Crosop Inventory    
========================================
Receipt No : ${receipt.receipt_no}
Type       : ${isStaff ? 'INSTITUTIONAL REQUISITION (FREE)' : 'CUSTOMER SALE'}
Date & Time: ${receipt.timestamp}
Sync Source: ${receipt.time_source}
Operator   : ${receipt.staff_operator || receipt.staff_name}
Payment    : ${receipt.payment_mode}
${extraStaffInfo}----------------------------------------
ITEM                   QTY    AMOUNT
----------------------------------------
${itemsText}----------------------------------------
${isStaff ? `CHARGE     : ₹0.00 (COLLEGE FREE)\nCATALOG VAL: ₹${(receipt.catalog_value || 0).toFixed(2)}` : `TOTAL AMOUNT : ₹${receipt.total_amount.toFixed(2)}`}
========================================
      Thank you! College Central Store   
    `;
    openModal('modal-receipt');
}

function printReceiptArea() {
    const content = document.getElementById('receipt-print-area').innerText;
    const printWin = window.open('', '', 'width=450,height=600');
    printWin.document.write(`<pre style="font-family: 'Courier New', monospace; font-size: 13px;">${content}</pre>`);
    printWin.document.close();
    printWin.focus();
    printWin.print();
    printWin.close();
}

// ================= VIEW 3: ANTI-PAPER LOSS AUDIT =================

function updatePaperPaidTotal() {
    const copies = parseInt(document.getElementById('paper-paid-copies').value) || 0;
    const rate = storeConfig.cost_per_copy || 1.50;
    const total = copies * rate;
    document.getElementById('paper-paid-amount').textContent = `₹${total.toFixed(2)}`;
}

async function handlePaperPaidSubmit(e) {
    e.preventDefault();
    const effId = getEffectiveInstitutionId();
    if (!effId || effId === 'all') {
        alert('Please select a specific Institute from the top Scope dropdown before recording photocopies.');
        return;
    }
    const copies = parseInt(document.getElementById('paper-paid-copies').value);
    const mode = document.getElementById('paper-paid-mode').value;

    const payload = {
        copy_type: 'PAID',
        num_copies: copies,
        payment_mode: mode,
        operator_staff_name: (currentUser && (currentUser.full_name || currentUser.username)) || 'Store Operator',
        institution_id: parseInt(effId)
    };

    try {
        const data = await safeFetchJson('/api/paper/record', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (data.success) {
            alert(`✅ ${data.message}`);
            document.getElementById('paper-paid-copies').value = 1;
            updatePaperPaidTotal();
            loadPaperAuditData();
            fetchSystemStatus();
        } else {
            alert(data.error || 'Failed to record photocopy');
        }
    } catch (e) {
        alert('Server communication error: ' + e.message);
    }
}

async function loadStaffAutocomplete() {
    try {
        const data = await safeFetchJson('/api/staff-names');
        const datalist = document.getElementById('staff-autocomplete-list');
        if (!datalist) return;
        datalist.innerHTML = '';
        staffBeneficiaryList = [];

        const namesSet = new Set();

        if (data.registered_staff && data.registered_staff.length > 0) {
            data.registered_staff.forEach(s => {
                if (s.full_name && !namesSet.has(s.full_name.toLowerCase())) {
                    namesSet.add(s.full_name.toLowerCase());
                    staffBeneficiaryList.push({
                        staff_id: s.staff_id_code,
                        staff_id_code: s.staff_id_code,
                        name: s.full_name,
                        full_name: s.full_name,
                        dept: s.department || '',
                        phone: s.phone || ''
                    });
                    const opt = document.createElement('option');
                    opt.value = s.full_name;
                    opt.label = `${s.staff_id_code} • ${s.department || 'Staff'}`;
                    datalist.appendChild(opt);
                }
            });
        }

        if (data.staff && data.staff.length > 0) {
            data.staff.forEach(s => {
                if (s.full_name && !namesSet.has(s.full_name.toLowerCase())) {
                    namesSet.add(s.full_name.toLowerCase());
                    staffBeneficiaryList.push({ staff_id: `STF-${s.username}`, name: s.full_name, dept: 'Store Admin' });
                    const opt = document.createElement('option');
                    opt.value = s.full_name;
                    opt.label = `Store Staff: ${s.username}`;
                    datalist.appendChild(opt);
                }
            });
        }

        if (data.beneficiaries && data.beneficiaries.length > 0) {
            data.beneficiaries.forEach(b => {
                const name = b.full_name || b.official_staff_name;
                if (name && !namesSet.has(name.toLowerCase())) {
                    namesSet.add(name.toLowerCase());
                    staffBeneficiaryList.push({
                        staff_id: b.staff_id || '',
                        name: name,
                        dept: b.department || ''
                    });
                    const opt = document.createElement('option');
                    opt.value = name;
                    opt.label = b.department ? `Dept: ${b.department}` : 'College Staff';
                    datalist.appendChild(opt);
                }
            });
        }
    } catch (e) {
        console.warn('Autocomplete load:', e);
    }
}

function autoFillPaperStaffById() {
    const idInput = document.getElementById('paper-off-staff-id');
    if (!idInput) return;
    const val = idInput.value.trim().toUpperCase();
    const match = val && staffBeneficiaryList
        ? staffBeneficiaryList.find(s => (s.staff_id || s.staff_id_code || '').toUpperCase() === val)
        : null;
    _updateStaffMatchBadge('paper-off-status-badge', match);
    if (match) {
        const nameInput = document.getElementById('paper-off-staff');
        const deptInput = document.getElementById('paper-off-dept');
        const phoneInput = document.getElementById('paper-off-phone');
        if (nameInput && match.name) nameInput.value = match.name;
        if (deptInput && match.dept) deptInput.value = match.dept;
        if (phoneInput && match.phone) phoneInput.value = match.phone;
    }
}

function autoFillStaffDept() {
    const input = document.getElementById('paper-off-staff');
    const idInput = document.getElementById('paper-off-staff-id');
    const deptInput = document.getElementById('paper-off-dept');
    const phoneInput = document.getElementById('paper-off-phone');
    if (!input || !deptInput) return;
    const name = input.value.trim();
    const found = name && staffBeneficiaryList
        ? staffBeneficiaryList.find(s => (s.name || '').toLowerCase() === name.toLowerCase())
        : null;
    _updateStaffMatchBadge('paper-off-status-badge', found);
    if (found) {
        if (idInput && (found.staff_id || found.staff_id_code)) idInput.value = found.staff_id || found.staff_id_code;
        if (found.dept) deptInput.value = found.dept;
        if (phoneInput && found.phone) phoneInput.value = found.phone;
    }
}

async function handlePaperOfficialSubmit(e) {
    e.preventDefault();
    const staffId = (document.getElementById('paper-off-staff-id')?.value || '').trim();
    const staff = document.getElementById('paper-off-staff').value.trim();
    const phone = (document.getElementById('paper-off-phone')?.value || '').trim();
    const dept = document.getElementById('paper-off-dept').value.trim();
    const copies = parseInt(document.getElementById('paper-off-copies').value) || 0;
    const reason = document.getElementById('paper-off-reason').value.trim();

    if (!staff) {
        alert('Please enter or select Staff Full Name');
        return;
    }

    const existingMatch = staffBeneficiaryList.find(s =>
        (staffId && (s.staff_id || '').toUpperCase() === staffId.toUpperCase()) ||
        (s.name || '').toLowerCase() === staff.toLowerCase()
    );
    if (!existingMatch && !phone) {
        alert('First-time staff registration requires a Contact Phone Number.');
        document.getElementById('paper-off-phone')?.focus();
        return;
    }

    if (copies <= 0) {
        alert('Number of copies must be at least 1 sheet');
        return;
    }

    const effId = getEffectiveInstitutionId();
    if (!effId || effId === 'all') {
        alert('Please select a specific Institute from the top Scope dropdown before logging official copies.');
        return;
    }

    const finalReason = (!reason || reason.toLowerCase() === 'null') ? 'Official College Use' : reason;

    const payload = {
        copy_type: 'OFFICIAL',
        num_copies: copies,
        staff_id_code: staffId,
        official_staff_name: staff,
        staff_phone: phone,
        department: dept || 'General',
        reason: finalReason,
        operator_staff_name: (currentUser && (currentUser.full_name || currentUser.username)) || 'Store Operator',
        institution_id: parseInt(effId)
    };

    try {
        const data = await safeFetchJson('/api/paper/record', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (data.success) {
            const newTag = data.created_new_staff ? `\n🆕 First-time Staff ID Created: ${data.staff_id}` : ` (ID: ${data.staff_id || '-'})`;
            alert(`✅ Institutional free copies logged! (${copies} sheets audited for ${staff}${newTag})`);
            if (document.getElementById('paper-off-staff-id')) document.getElementById('paper-off-staff-id').value = '';
            document.getElementById('paper-off-staff').value = '';
            if (document.getElementById('paper-off-phone')) document.getElementById('paper-off-phone').value = '';
            document.getElementById('paper-off-dept').value = '';
            document.getElementById('paper-off-reason').value = '';
            _updateStaffMatchBadge('paper-off-status-badge', null);
            loadStaffAutocomplete();
            loadPaperAuditData();
            fetchSystemStatus();
        } else {
            alert(data.error || 'Failed to record official copies');
        }
    } catch (e) {
        alert('Server communication error: ' + e.message);
    }
}

let paperSearchTimer = null;
function handlePaperSearchInput() {
    clearTimeout(paperSearchTimer);
    paperSearchTimer = setTimeout(() => {
        loadPaperAuditData();
    }, 300);
}

function exportPaperAuditExcel() {
    const dateInput = document.getElementById('paper-audit-date');
    const dateVal = dateInput ? dateInput.value : '';
    window.location.href = appendScopeParams(`/api/paper-audit/export?date=${encodeURIComponent(dateVal)}`);
}

function exportPaperAuditPdf() {
    const dateInput = document.getElementById('paper-audit-date');
    const dateVal = dateInput ? dateInput.value : '';
    window.location.href = appendScopeParams(`/api/paper-audit/export-pdf?date=${encodeURIComponent(dateVal)}`);
}

async function loadPaperAuditData() {
    const dateInput = document.getElementById('paper-audit-date');
    if (!dateInput.value) {
        const today = new Date().toISOString().split('T')[0];
        dateInput.value = today;
    }

    const sortEl = document.getElementById('paper-audit-sort');
    const typeEl = document.getElementById('paper-audit-type');
    const searchEl = document.getElementById('paper-audit-search');

    const sortVal = sortEl ? sortEl.value : 'newest';
    const typeVal = typeEl ? typeEl.value : 'ALL';
    const searchVal = searchEl ? searchEl.value.trim() : '';

    try {
        const effId = getEffectiveInstitutionId();
        let url = `/api/paper-audit?date=${dateInput.value}&sort=${sortVal}&type=${typeVal}`;
        if (searchVal) url += `&search=${encodeURIComponent(searchVal)}`;
        if (effId && effId !== 'all') url += `&institution_id=${effId}`;

        const data = await safeFetchJson(url);
        const tbody = document.getElementById('paper-audit-tbody');
        tbody.innerHTML = '';

        const logs = data.logs || [];

        if (logs.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: #94A3B8; padding: 25px;">No photocopy logs match your search for ${dateInput.value}.</td></tr>`;
        } else {
            logs.forEach(l => {
                const isPaid = l.copy_type === 'PAID';
                const typeBadge = isPaid
                    ? `<span style="background: #FFF7ED; color: #C2410C; padding: 3px 9px; border-radius: 4px; font-weight: 700; font-size: 11px;">📄 Paid Personal</span>`
                    : `<span style="background: #FEF3C7; color: #B45309; padding: 3px 9px; border-radius: 4px; font-weight: 700; font-size: 11px;">🏛️ Official Free</span>`;

                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${typeBadge}</td>
                    <td><b style="font-size: 13px;">${l.num_copies} sheets</b></td>
                    <td>${isPaid ? '<span style="color: #64748B;">Student / Staff Walk-in</span>' : `<b style="color: #0F172A; font-size: 13px;">👤 ${l.official_staff_name || 'Staff Member'}</b>`}</td>
                    <td>${isPaid ? '-' : `<span style="font-weight: 600; color: #1E293B;">${l.department || '-'}</span> • <i style="color: #64748B;">${l.reason || ''}</i>`}</td>
                    <td>${isPaid ? `<b style="color: #EA580C; font-size: 13px;">₹${(l.total_amount || 0).toFixed(2)}</b> <span style="font-size: 11px; color: #64748B;">(${l.payment_mode})</span>` : '<span style="color: #10B981; font-weight: 800; font-size: 12px;">FREE / COLLEGE</span>'}</td>
                    <td><span style="font-weight: 600; color: #475569;">${l.operator_staff_name || '-'}</span></td>
                    <td style="color: #64748B; font-size: 11px; font-family: monospace;">${l.timestamp}</td>
                `;
                tbody.appendChild(tr);
            });
        }

        // Also update Loss Intelligence IQ Audit
        loadLossIntelligenceData();

    } catch (e) {
        console.error('Failed to load paper audit:', e);
    }
}

async function loadLossIntelligenceData() {
    try {
        const effId = getEffectiveInstitutionId();
        const url = `/api/audit/loss-intelligence${effId && effId !== 'all' ? `?institution_id=${effId}` : ''}`;
        const data = await safeFetchJson(url);
        if (!data.success) return;

        const badgeEl = document.getElementById('loss-iq-status-badge');
        if (badgeEl) {
            badgeEl.textContent = data.iq_status;
            badgeEl.style.color = data.iq_color;
            badgeEl.style.background = data.iq_risk_score > 50 ? '#FEE2E2' : (data.iq_risk_score > 20 ? '#FEF3C7' : '#D1FAE5');
        }

        const scoreEl = document.getElementById('loss-iq-score-display');
        if (scoreEl) {
            scoreEl.textContent = `${data.iq_risk_score} / 100`;
            scoreEl.style.color = data.iq_color;
        }

        const sheetsEl = document.getElementById('loss-iq-paper-sheets');
        if (sheetsEl) sheetsEl.textContent = `${data.paper_shrinkage_sheets.toLocaleString()} Sheets`;

        const rupeesEl = document.getElementById('loss-iq-paper-rupees');
        if (rupeesEl) rupeesEl.textContent = `₹${data.estimated_paper_loss_rupees.toFixed(2)} Est. Rupee Leakage`;

        const freeValEl = document.getElementById('loss-iq-free-val');
        if (freeValEl) freeValEl.textContent = `₹${data.free_requisitions_total_value.toFixed(2)}`;

        const freeCountEl = document.getElementById('loss-iq-free-count');
        if (freeCountEl) freeCountEl.textContent = `${data.free_requisitions_count} Institutional Issues`;

        const flawsEl = document.getElementById('loss-iq-flaws-count');
        if (flawsEl) flawsEl.textContent = `${data.margin_flaws_count} Items`;

        const copyCostEl = document.getElementById('loss-iq-copy-cost');
        if (copyCostEl) copyCostEl.textContent = `₹${data.official_free_copies_cost.toFixed(2)}`;

        const copyCountEl = document.getElementById('loss-iq-copy-count');
        if (copyCountEl) copyCountEl.textContent = `${data.official_free_copies} Sheets Logged Free`;

        const recListEl = document.getElementById('loss-iq-recommendations-list');
        if (recListEl) {
            recListEl.innerHTML = '';
            if (data.actionable_recommendations && data.actionable_recommendations.length > 0) {
                data.actionable_recommendations.forEach(rec => {
                    const isWarning = rec.includes('Bleed') || rec.includes('Leakage') || rec.includes('Concentration');
                    recListEl.innerHTML += `
                        <div style="font-size: 12px; padding: 6px 10px; border-radius: 6px; background: ${isWarning ? '#FFFBEB' : '#F0FDF4'}; border: 1px solid ${isWarning ? '#FDE68A' : '#BBF7D0'}; color: ${isWarning ? '#92400E' : '#166534'}; display: flex; align-items: center; gap: 8px;">
                            <span>${isWarning ? '⚠️' : '✅'}</span>
                            <span>${rec}</span>
                        </div>
                    `;
                });
            } else {
                recListEl.innerHTML = `<div style="font-size: 12px; color: #166534;">✅ All audit markers healthy and secure.</div>`;
            }
        }
    } catch (e) {
        console.error('Failed to load loss intelligence:', e);
    }
}

// ================= VIEW 4: INVENTORY CATALOG =================

async function loadInventoryData() {
    const search = document.getElementById('inv-search-input').value.trim();
    const filter = document.getElementById('inv-status-filter').value;

    try {
        const effId = getEffectiveInstitutionId();
        let url = `/api/inventory?search=${encodeURIComponent(search)}&filter=${filter}`;
        if (effId && effId !== 'all') url += `&institution_id=${effId}`;
        const res = await apiFetch(url);
        const data = await res.json();
        const tbody = document.getElementById('inv-tbody');
        tbody.innerHTML = '';

        if (!data.items || data.items.length === 0) {
            tbody.innerHTML = `<tr><td colspan="9" style="text-align: center; color: #94A3B8; padding: 20px;">No inventory items found.</td></tr>`;
            return;
        }

        data.items.forEach(it => {
            let statusBadge = `<span style="background: #ECFDF5; color: #065F46; padding: 3px 8px; border-radius: 4px; font-weight: 700;">In Stock</span>`;
            if (it.stock_quantity <= 0) {
                statusBadge = `<span style="background: #FEE2E2; color: #991B1B; padding: 3px 8px; border-radius: 4px; font-weight: 700;">Out of Stock</span>`;
            } else if (it.stock_quantity <= it.min_alert_stock) {
                statusBadge = `<span style="background: #FEF3C7; color: #92400E; padding: 3px 8px; border-radius: 4px; font-weight: 700;">Low Stock (${it.stock_quantity})</span>`;
            }

            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><code>${it.item_code}</code></td>
                <td><b>${it.name}</b></td>
                <td><span style="background: #FFF7ED; color: #C2410C; padding: 2px 6px; border-radius: 4px;">${it.category}</span></td>
                <td><b>₹${it.unit_price.toFixed(2)}</b></td>
                <td>₹${it.cost_price.toFixed(2)}</td>
                <td><b>${it.stock_quantity}</b> ${it.unit}</td>
                <td>${it.min_alert_stock}</td>
                <td>${statusBadge}</td>
                <td>
                    <button class="btn-header-secondary" style="padding: 3px 8px; font-size: 11px;" onclick="openEditItemModal(${JSON.stringify(it).replace(/"/g, '&quot;')})">Edit</button>
                    ${currentUser.role === 'admin' ? `<button class="btn-header-secondary" style="padding: 3px 8px; font-size: 11px; color: #EF4444;" onclick="deleteInventoryItem(${it.id})">Del</button>` : ''}
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        console.error('Failed to load inventory:', e);
    }
}

async function refreshAutoItemCode() {
    const idVal = document.getElementById('item-form-id').value;
    if (idVal) return; // Keep existing code when editing
    const cat = document.getElementById('item-form-cat').value;
    const effId = getEffectiveInstitutionId();
    try {
        let url = `/api/inventory/next-code?category=${encodeURIComponent(cat)}`;
        if (effId && effId !== 'all') url += `&institution_id=${effId}`;
        const d = await safeFetchJson(url);
        if (d.success && d.item_code) {
            document.getElementById('item-form-code').value = d.item_code;
        }
    } catch (_) {}
}

function openAddItemModal() {
    document.getElementById('modal-item-title').textContent = 'Add New Inventory Item';
    document.getElementById('item-form-id').value = '';
    document.getElementById('item-form-code').value = '';
    document.getElementById('item-form-name').value = '';
    document.getElementById('item-form-cat').value = 'Stationery';
    document.getElementById('item-form-unit').value = 'pcs';
    document.getElementById('item-form-price').value = '';
    document.getElementById('item-form-cost').value = '0';
    document.getElementById('item-form-qty').value = '50';
    document.getElementById('item-form-alert').value = '10';
    openModal('modal-item');
    refreshAutoItemCode();
}

function openEditItemModal(it) {
    document.getElementById('modal-item-title').textContent = 'Edit Inventory Item';
    document.getElementById('item-form-id').value = it.id;
    document.getElementById('item-form-code').value = it.item_code;
    document.getElementById('item-form-name').value = it.name;
    document.getElementById('item-form-cat').value = it.category;
    document.getElementById('item-form-unit').value = it.unit;
    document.getElementById('item-form-price').value = it.unit_price;
    document.getElementById('item-form-cost').value = it.cost_price;
    document.getElementById('item-form-qty').value = it.stock_quantity;
    document.getElementById('item-form-alert').value = it.min_alert_stock;
    openModal('modal-item');
}

async function handleSaveItem(e) {
    e.preventDefault();
    const effId = getEffectiveInstitutionId();
    if (!effId || effId === 'all') {
        alert('Please select a specific Institute from the top Scope dropdown before saving an inventory item.');
        return;
    }
    const payload = {
        id: document.getElementById('item-form-id').value || null,
        item_code: document.getElementById('item-form-code').value.trim(),
        name: document.getElementById('item-form-name').value.trim(),
        category: document.getElementById('item-form-cat').value,
        unit: document.getElementById('item-form-unit').value.trim(),
        unit_price: parseFloat(document.getElementById('item-form-price').value),
        cost_price: parseFloat(document.getElementById('item-form-cost').value) || 0,
        stock_quantity: parseInt(document.getElementById('item-form-qty').value),
        min_alert_stock: parseInt(document.getElementById('item-form-alert').value) || 5,
        institution_id: parseInt(effId)
    };

    try {
        const res = await apiFetch('/api/inventory/save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (data.success) {
            closeModal('modal-item');
            loadInventoryData();
        } else {
            alert(data.error || 'Failed to save item');
        }
    } catch (e) {
        alert('Server communication error: ' + e.message);
    }
}

async function deleteInventoryItem(id) {
    if (!confirm('Are you sure you want to delete this product?')) return;
    const effId = getEffectiveInstitutionId();
    if (!effId || effId === 'all') {
        alert('Please select a specific Institute from the top Scope dropdown before deleting an item.');
        return;
    }
    try {
        const res = await apiFetch('/api/inventory/delete', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id, institution_id: parseInt(effId) })
        });
        const data = await res.json();
        if (data.success) {
            loadInventoryData();
        } else {
            alert(data.error || 'Failed to delete');
        }
    } catch (e) {
        alert('Delete failed: ' + e.message);
    }
}

async function handleExcelImport(e) {
    const file = e.target.files[0];
    if (!file) return;
    const effId = getEffectiveInstitutionId();
    if (!effId || effId === 'all') {
        alert('Please select a specific Institute from the top Scope dropdown before importing Excel inventory.');
        e.target.value = '';
        return;
    }

    const formData = new FormData();
    formData.append('file', file);

    try {
        const res = await apiFetch(`/api/inventory/import-excel?institution_id=${effId}`, {
            method: 'POST',
            body: formData
        });
        const data = await res.json();
        if (data.success) {
            alert(`✅ ${data.message}`);
            loadInventoryData();
        } else {
            alert(data.error || 'Bulk import failed');
        }
    } catch (e) {
        alert('Upload failed: ' + e.message);
    } finally {
        e.target.value = '';
    }
}

// ================= VIEW 5: STAFF PROCUREMENT REQUESTS =================

async function loadRequestsData() {
    try {
        const effId = getEffectiveInstitutionId();
        const url = `/api/requests${effId && effId !== 'all' ? `?institution_id=${effId}` : ''}`;
        const res = await apiFetch(url);
        const data = await res.json();
        const tbody = document.getElementById('req-tbody');
        tbody.innerHTML = '';

        if (!data.requests || data.requests.length === 0) {
            tbody.innerHTML = `<tr><td colspan="8" style="text-align: center; color: #94A3B8; padding: 20px;">No restock requests submitted yet.</td></tr>`;
            return;
        }

        data.requests.forEach(r => {
            let statusBadge = `<span style="background: #FEF3C7; color: #B45309; padding: 2px 8px; border-radius: 4px; font-weight: 700;">Pending</span>`;
            if (r.status === 'Approved') {
                statusBadge = `<span style="background: #ECFDF5; color: #065F46; padding: 2px 8px; border-radius: 4px; font-weight: 700;">Approved</span>`;
            } else if (r.status === 'Rejected') {
                statusBadge = `<span style="background: #FEE2E2; color: #991B1B; padding: 2px 8px; border-radius: 4px; font-weight: 700;">Rejected</span>`;
            }

            let actionHtml = '-';
            if (currentUser.role === 'admin' && r.status === 'Pending') {
                actionHtml = `
                    <button class="btn-header-secondary" style="padding: 2px 8px; font-size: 11px; color: #10B981;" onclick="updateRequestStatus(${r.id}, 'Approved', ${r.institution_id})">Approve</button>
                    <button class="btn-header-secondary" style="padding: 2px 8px; font-size: 11px; color: #EF4444;" onclick="updateRequestStatus(${r.id}, 'Rejected', ${r.institution_id})">Reject</button>
                `;
            }

            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><b>${r.item_name}</b></td>
                <td>${r.category}</td>
                <td><b>${r.quantity}</b></td>
                <td><span style="color: ${r.urgency === 'Critical' ? '#EF4444' : (r.urgency === 'High' ? '#F59E0B' : '#64748B')}; font-weight: 700;">${r.urgency}</span></td>
                <td>${r.requested_by_staff_name}</td>
                <td style="color: #475569;">${r.reason}</td>
                <td>${statusBadge}</td>
                <td>${actionHtml}</td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        console.error('Failed to load requests:', e);
    }
}

async function handleRequestSubmit(e) {
    e.preventDefault();
    const effId = getEffectiveInstitutionId();
    if (!effId || effId === 'all') {
        alert('Please select a specific Institute from the top Scope dropdown before submitting a request.');
        return;
    }
    const payload = {
        item_name: document.getElementById('req-item-name').value.trim(),
        category: document.getElementById('req-category').value,
        quantity: parseInt(document.getElementById('req-qty').value),
        urgency: document.getElementById('req-urgency').value,
        reason: document.getElementById('req-reason').value.trim(),
        staff_name: currentUser.full_name || currentUser.username,
        institution_id: parseInt(effId)
    };

    try {
        const res = await apiFetch('/api/requests/create', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (data.success) {
            alert('✅ Restock request submitted to administrator!');
            document.getElementById('req-item-name').value = '';
            document.getElementById('req-reason').value = '';
            loadRequestsData();
        } else {
            alert(data.error || 'Failed to submit request');
        }
    } catch (e) {
        alert('Server connection error: ' + e.message);
    }
}

async function updateRequestStatus(id, status, instId) {
    const remarks = prompt(`Enter remarks for ${status} request:`, status === 'Approved' ? 'Procurement authorized' : 'Item currently unavailable');
    if (remarks === null) return;
    const effId = instId || getEffectiveInstitutionId();

    try {
        const res = await apiFetch('/api/requests/update-status', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id, status, admin_remarks: remarks, institution_id: effId !== 'all' ? parseInt(effId) : undefined })
        });
        const data = await res.json();
        if (data.success) {
            loadRequestsData();
        }
    } catch (e) {
        alert('Failed to update status: ' + e.message);
    }
}

// ================= VIEW 6: FINANCIAL LEDGER =================

function setupDatePickers() {
    const today = new Date().toISOString().split('T')[0];
    const startEl = document.getElementById('ledger-start-date');
    const endEl = document.getElementById('ledger-end-date');
    if (startEl && !startEl.value) startEl.value = today;
    if (endEl && !endEl.value) endEl.value = today;

    const stfStart = document.getElementById('staff-tracker-start');
    const stfEnd = document.getElementById('staff-tracker-end');
    const d = new Date();
    const pad = n => String(n).padStart(2, '0');
    const firstOfMonth = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-01`;
    if (stfStart && !stfStart.value) stfStart.value = firstOfMonth;
    if (stfEnd && !stfEnd.value) stfEnd.value = today;
}

function setLedgerPreset(preset) {
    const startEl = document.getElementById('ledger-start-date');
    const endEl = document.getElementById('ledger-end-date');
    if (!startEl || !endEl) return;

    const now = new Date();
    const pad = n => String(n).padStart(2, '0');
    const fmt = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const todayStr = fmt(now);

    if (preset === 'today') {
        startEl.value = todayStr;
        endEl.value = todayStr;
    } else if (preset === 'yesterday') {
        const y = new Date(now);
        y.setDate(y.getDate() - 1);
        startEl.value = fmt(y);
        endEl.value = fmt(y);
    } else if (preset === 'week') {
        const w = new Date(now);
        w.setDate(w.getDate() - 7);
        startEl.value = fmt(w);
        endEl.value = todayStr;
    } else if (preset === 'month') {
        const m = new Date(now.getFullYear(), now.getMonth(), 1);
        startEl.value = fmt(m);
        endEl.value = todayStr;
    } else if (preset === 'all') {
        startEl.value = '2025-01-01';
        endEl.value = todayStr;
    }
    loadLedgerData();
}

async function loadLedgerData() {
    const start = document.getElementById('ledger-start-date').value;
    const end = document.getElementById('ledger-end-date').value;

    try {
        const effId = getEffectiveInstitutionId();
        let url = `/api/transactions?start_date=${start}&end_date=${end}`;
        if (effId && effId !== 'all') url += `&institution_id=${effId}`;

        const res = await apiFetch(url);
        const data = await res.json();

        document.getElementById('ledger-total-rev').textContent = `₹${(data.total_revenue || 0).toFixed(2)}`;

        const tbody = document.getElementById('ledger-tbody');
        tbody.innerHTML = '';

        if (!data.transactions || data.transactions.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: #94A3B8; padding: 20px;">No transactions found for selected date range.</td></tr>`;
        } else {
            data.transactions.forEach(t => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><b>${t.receipt_no}</b></td>
                    <td style="color: #64748B;">${t.timestamp}</td>
                    <td><span style="background: #F1F5F9; padding: 2px 6px; border-radius: 4px; font-weight: 600;">${t.sale_type}</span></td>
                    <td>${t.items_summary || t.notes || 'Store Item Sale'}</td>
                    <td><b style="color: #10B981;">₹${t.total_amount.toFixed(2)}</b></td>
                    <td><b>${t.payment_mode}</b></td>
                    <td>${t.staff_name}</td>
                `;
                tbody.appendChild(tr);
            });
        }

        // Also load detailed Profit & Margin Analytics for selected range
        loadProfitAnalytics(start, end);

    } catch (e) {
        console.error('Failed to load ledger:', e);
    }
}

async function loadProfitAnalytics(start, end) {
    try {
        const effId = getEffectiveInstitutionId();
        let url = `/api/financial/profit?start_date=${start}&end_date=${end}`;
        if (effId && effId !== 'all') url += `&institution_id=${effId}`;

        const p = await safeFetchJson(url);
        if (!p.success) return;

        const periodNetEl = document.getElementById('profit-period-net');
        if (periodNetEl) periodNetEl.textContent = `₹${p.total_net_profit.toFixed(2)}`;

        const badgeEl = document.getElementById('profit-badge-margin');
        if (badgeEl) badgeEl.textContent = `Gross Margin: ${p.overall_margin_pct}%`;

        const revEl = document.getElementById('profit-metric-revenue');
        if (revEl) revEl.textContent = `₹${p.total_revenue.toFixed(2)}`;

        const cogsEl = document.getElementById('profit-metric-cogs');
        if (cogsEl) cogsEl.textContent = `₹${p.total_cogs.toFixed(2)}`;

        const storeProfEl = document.getElementById('profit-metric-store-prof');
        if (storeProfEl) storeProfEl.textContent = `₹${p.store_profit.toFixed(2)}`;

        const storeMarginEl = document.getElementById('profit-metric-store-margin');
        if (storeMarginEl) storeMarginEl.textContent = `Margin: ${p.store_margin_pct}%`;

        const copyProfEl = document.getElementById('profit-metric-copy-prof');
        if (copyProfEl) copyProfEl.textContent = `₹${p.copy_profit.toFixed(2)}`;

        const staffValEl = document.getElementById('profit-metric-staff-val');
        if (staffValEl) staffValEl.textContent = `₹${p.staff_issue_value.toFixed(2)}`;

        // Render daily breakdown table
        const dailyTbody = document.getElementById('profit-daily-tbody');
        if (dailyTbody) {
            dailyTbody.innerHTML = '';
            if (p.daily_breakdown && p.daily_breakdown.length > 0) {
                p.daily_breakdown.forEach(d => {
                    const tr = document.createElement('tr');
                    tr.innerHTML = `
                        <td><b>${d.date}</b></td>
                        <td>₹${d.total_revenue.toFixed(2)}</td>
                        <td style="color: #EF4444;">₹${(d.store_cogs + d.copy_cost).toFixed(2)}</td>
                        <td style="color: #0284C7;">₹${d.copy_profit.toFixed(2)}</td>
                        <td><b style="color: #10B981; font-size: 13px;">₹${d.total_profit.toFixed(2)}</b></td>
                    `;
                    dailyTbody.appendChild(tr);
                });
            } else {
                dailyTbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: #94A3B8; padding: 12px;">No daily sales recorded for this date range.</td></tr>`;
            }
        }

        // Render top items table
        const topTbody = document.getElementById('profit-top-items-tbody');
        if (topTbody) {
            topTbody.innerHTML = '';
            if (p.top_profitable_items && p.top_profitable_items.length > 0) {
                p.top_profitable_items.forEach(it => {
                    const tr = document.createElement('tr');
                    tr.innerHTML = `
                        <td><b style="font-size: 12px;">${it.name}</b></td>
                        <td>${it.qty}</td>
                        <td><b style="color: #10B981;">₹${it.profit.toFixed(2)}</b></td>
                    `;
                    topTbody.appendChild(tr);
                });
            } else {
                topTbody.innerHTML = `<tr><td colspan="3" style="text-align: center; color: #94A3B8; padding: 12px;">No item profit data.</td></tr>`;
            }
        }

    } catch (e) {
        console.error('Failed to load profit analytics:', e);
    }
}

function exportLedgerExcel() {
    const start = document.getElementById('ledger-start-date').value;
    const end = document.getElementById('ledger-end-date').value;
    window.location.href = appendScopeParams(`/api/transactions/export?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`);
}

function exportLedgerPdf() {
    const start = document.getElementById('ledger-start-date').value;
    const end = document.getElementById('ledger-end-date').value;
    window.location.href = appendScopeParams(`/api/transactions/export-pdf?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`);
}

function exportInventoryExcel() {
    window.location.href = appendScopeParams('/api/inventory/export-excel');
}

function exportInventoryPdf() {
    window.location.href = appendScopeParams('/api/inventory/export-pdf');
}

function exportCashUpiExcel() {
    const start = document.getElementById('cu-start-date')?.value || '';
    const end = document.getElementById('cu-end-date')?.value || '';
    window.location.href = appendScopeParams(`/api/financial/cash-upi/export?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`);
}

function exportCashUpiPdf() {
    const start = document.getElementById('cu-start-date')?.value || '';
    const end = document.getElementById('cu-end-date')?.value || '';
    window.location.href = appendScopeParams(`/api/financial/cash-upi/export-pdf?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`);
}

// ================= VIEW 7: DEDICATED ADMIN PANEL =================

let backupPollTimer = null;

function stopBackupStatusPolling() {
    if (backupPollTimer) {
        clearInterval(backupPollTimer);
        backupPollTimer = null;
    }
}

function startBackupStatusPolling() {
    stopBackupStatusPolling();
    backupPollTimer = setInterval(() => {
        const viewAdmin = document.getElementById('view-admin');
        if (currentAdminTab === 'backup' && viewAdmin && viewAdmin.classList.contains('active')) {
            loadAdminBackupConfig(true);
        } else {
            stopBackupStatusPolling();
        }
    }, 1000);
}

function switchAdminTab(tabName) {
    currentAdminTab = tabName;
    ['orgs', 'staff', 'config', 'bridge', 'backup'].forEach(t => {
        const btn = document.getElementById(`admin-tab-btn-${t}`);
        const pane = document.getElementById(`admin-pane-${t}`);
        if (btn) btn.classList.toggle('active', t === tabName);
        if (pane) pane.style.display = (t === tabName) ? 'block' : 'none';
    });
    if (tabName === 'bridge') {
        stopBackupStatusPolling();
        loadAdminBridgeQr();
    } else if (tabName === 'config') {
        stopBackupStatusPolling();
        const sel = document.getElementById('cfg-institute-select');
        if (sel && sel.value) loadInstituteConfigForm(sel.value);
    } else if (tabName === 'backup') {
        loadAdminBackupConfig(false);
        startBackupStatusPolling();
    } else {
        stopBackupStatusPolling();
    }
}

function renderAdminBackupState(data, onlyStatus = false) {
    if (!data) return;
    const folderInput = document.getElementById('backup-folder-path');
    const toggle = document.getElementById('backup-enabled-toggle');
    if (!onlyStatus) {
        if (folderInput) folderInput.value = data.folder_path || '';
        if (toggle) toggle.checked = !!data.enabled;
    }

    const st = data.status || {};
    const badge = document.getElementById('backup-status-badge');
    if (badge) {
        if (st.last_error) {
            badge.textContent = '⚠️ BACKUP ERROR';
            badge.style.background = '#FEE2E2';
            badge.style.color = '#991B1B';
        } else if (data.enabled) {
            badge.textContent = '🟢 ACTIVE — Backing up every 1s';
            badge.style.background = '#DCFCE7';
            badge.style.color = '#15803D';
        } else {
            badge.textContent = '⏸️ INACTIVE';
            badge.style.background = '#F1F5F9';
            badge.style.color = '#475569';
        }
    }

    const timeEl = document.getElementById('backup-stat-time');
    const filesEl = document.getElementById('backup-stat-files');
    const sizeEl = document.getElementById('backup-stat-size');
    const cyclesEl = document.getElementById('backup-stat-cycles');
    const errEl = document.getElementById('backup-stat-error');

    if (timeEl) timeEl.textContent = st.last_backup_at || 'Not yet run';
    if (filesEl) filesEl.textContent = `${st.files_count || 0} DB files`;
    if (sizeEl) {
        const kb = ((st.total_bytes || 0) / 1024).toFixed(1);
        const ms = st.last_duration_ms ? ` • ${st.last_duration_ms} ms` : '';
        sizeEl.textContent = `${kb} KB${ms}`;
    }
    if (cyclesEl) cyclesEl.textContent = String(st.cycle_count || 0);
    if (errEl) {
        if (st.last_error) {
            errEl.textContent = `Error: ${st.last_error}`;
            errEl.style.display = 'block';
        } else {
            errEl.style.display = 'none';
        }
    }
}

async function loadAdminBackupConfig(onlyStatus = false) {
    try {
        const data = await safeFetchJson('/api/admin/backup/config');
        renderAdminBackupState(data, onlyStatus);
    } catch (e) {
        console.warn('Backup config load error:', e);
    }
}

async function browseBackupFolder() {
    const btn = document.getElementById('btn-browse-backup-folder');
    const input = document.getElementById('backup-folder-path');
    const origText = btn ? btn.textContent : '';
    if (btn) {
        btn.disabled = true;
        btn.textContent = '⏳ Opening PC Picker...';
    }
    try {
        const res = await authFetch('/api/admin/backup/browse-folder', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ initial_dir: input ? input.value.trim() : '' })
        });
        const data = await res.json();
        if (!res.ok || !data.success) {
            alert(data.error || 'Could not open PC folder picker.');
            return;
        }
        if (!data.cancelled && data.folder_path && input) {
            input.value = data.folder_path;
        }
    } catch (e) {
        alert('Error opening folder dialog: ' + e.message);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = origText;
        }
    }
}

async function saveBackupConfig(enableOverride) {
    const folder = (document.getElementById('backup-folder-path')?.value || '').trim();
    const toggle = document.getElementById('backup-enabled-toggle');
    const enabled = (typeof enableOverride === 'boolean') ? enableOverride : !!(toggle && toggle.checked);
    if (toggle) toggle.checked = enabled;

    try {
        const res = await authFetch('/api/admin/backup/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ enabled, folder_path: folder, interval_seconds: 1 })
        });
        const data = await res.json();
        renderAdminBackupState(data, false);
        if (!res.ok || !data.success) {
            alert(data.error || 'Failed to save backup settings.');
            return;
        }
        if (enabled) startBackupStatusPolling();
    } catch (e) {
        alert('Backup configuration error: ' + e.message);
    }
}

async function runBackupNow() {
    const folder = (document.getElementById('backup-folder-path')?.value || '').trim();
    try {
        const res = await authFetch('/api/admin/backup/run-now', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ folder_path: folder })
        });
        const data = await res.json();
        renderAdminBackupState(data, true);
        if (!res.ok || !data.success) {
            alert(data.error || 'Backup failed.');
        }
    } catch (e) {
        alert('Backup failed: ' + e.message);
    }
}

async function loadAdminBridgeQr() {
    try {
        const data = await safeFetchJson('/api/qr');
        const img = document.getElementById('admin-bridge-qr');
        const urlEl = document.getElementById('admin-bridge-url');
        if (img) img.src = `data:image/png;base64,${data.qr_base64}`;
        if (urlEl) urlEl.textContent = data.url;
    } catch (e) {
        console.warn('Bridge QR load error:', e);
    }
}

async function loadAdminData() {
    try {
        await loadAdminOrganizations();
        await loadAdminInstitutions();
        await loadAdminUsers();
        if (currentAdminTab === 'bridge') {
            loadAdminBridgeQr();
        } else if (currentAdminTab === 'backup') {
            loadAdminBackupConfig(false);
            startBackupStatusPolling();
        }
    } catch (e) {
        console.error('Failed to load admin:', e);
    }
}

async function loadAdminOrganizations() {
    const data = await safeFetchJson('/api/admin/organizations');
    adminOrganizations = data.organizations || [];

    const tbody = document.getElementById('admin-orgs-tbody');
    if (tbody) {
        tbody.innerHTML = '';
        if (adminOrganizations.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: #94A3B8; padding: 16px;">No organizations created yet.</td></tr>`;
        } else {
            adminOrganizations.forEach(o => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><b style="font-family: monospace; color: #C2410C;">${o.code}</b></td>
                    <td><b>${o.name}</b></td>
                    <td style="color: #64748B;">${o.description || '-'}</td>
                    <td><span style="background: #FFF7ED; color: #C2410C; padding: 2px 8px; border-radius: 999px; font-weight: 700;">${o.institute_count || 0}</span></td>
                    <td><span style="background: #FFF7ED; color: #C2410C; padding: 2px 8px; border-radius: 999px; font-weight: 700;">${o.staff_count || 0}</span></td>
                    <td>${o.is_active ? '<span style="color: #10B981; font-weight: 700;">Active</span>' : '<span style="color: #EF4444; font-weight: 700;">Inactive</span>'}</td>
                    <td style="display: flex; gap: 6px; flex-wrap: wrap;">
                        <button type="button" class="btn-header-secondary" style="padding: 2px 8px; font-size: 11px;" onclick="openOrgModal(${JSON.stringify(o).replace(/"/g, '&quot;')})">✏️ Edit</button>
                        <button type="button" class="btn-header-secondary" style="padding: 2px 8px; font-size: 11px; color: #EA580C;" onclick="openAddInstituteModal(${o.id})">+ Institute</button>
                    </td>
                `;
                tbody.appendChild(tr);
            });
        }
    }

    // Populate organization dropdowns across Admin Panel
    const orgFilter = document.getElementById('admin-inst-org-filter');
    if (orgFilter) {
        const prev = orgFilter.value;
        orgFilter.innerHTML = `<option value="all">All Organizations</option>` +
            adminOrganizations.map(o => `<option value="${o.id}">${o.code}: ${o.name}</option>`).join('');
        if (prev && orgFilter.querySelector(`option[value="${prev}"]`)) orgFilter.value = prev;
    }

    ['inst-form-org', 'user-new-org', 'edit-user-org'].forEach(selId => {
        const sel = document.getElementById(selId);
        if (sel) {
            const prev = sel.value;
            sel.innerHTML = adminOrganizations.filter(o => o.is_active).map(o => `<option value="${o.id}">${o.code}: ${o.name}</option>`).join('');
            if (prev && sel.querySelector(`option[value="${prev}"]`)) sel.value = prev;
        }
    });
}

async function loadAdminInstitutions() {
    try {
        const orgFilter = document.getElementById('admin-inst-org-filter');
        const filterOrgVal = orgFilter ? orgFilter.value : 'all';
        const data = await safeFetchJson('/api/institutions?include_inactive=1');
        const allInsts = data.institutions || [];
        organizationInstitutions = allInsts.filter(i => i.is_active);

        const filteredInsts = (filterOrgVal && filterOrgVal !== 'all')
            ? allInsts.filter(i => String(i.organization_id) === String(filterOrgVal))
            : allInsts;

        const tbody = document.getElementById('admin-institutions-tbody');
        if (tbody) {
            tbody.innerHTML = '';
            if (filteredInsts.length === 0) {
                tbody.innerHTML = `<tr><td colspan="8" style="text-align: center; color: #94A3B8; padding: 16px;">No institutes registered under this organization.</td></tr>`;
            } else {
                filteredInsts.forEach(i => {
                    const tr = document.createElement('tr');
                    tr.innerHTML = `
                        <td><b style="font-family: monospace; color: #C2410C;">${i.code}</b></td>
                        <td><b>${i.name}</b></td>
                        <td><span style="background: #F1F5F9; color: #334155; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700;">🏢 ${i.organization_name || 'Organization'}</span></td>
                        <td><code style="background: #FFF7ED; color: #C2410C; padding: 2px 7px; border-radius: 4px; font-size: 11px;">🗄️ institutes_db/${i.db_filename || ('inst_' + i.id + '.db')}</code></td>
                        <td><span style="color: #334155; font-weight: 600;">👤 ${i.contact_person || 'N/A'}</span><div style="font-size: 11px; color: #64748B;">${i.phone || '-'}</div></td>
                        <td><span style="font-weight: 700; color: #C2410C;">${i.staff_count || 0} staff</span></td>
                        <td>${i.is_active ? '<span style="background: #DCFCE7; color: #15803D; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700;">Active</span>' : '<span style="background: #FEE2E2; color: #991B1B; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700;">Inactive</span>'}</td>
                        <td style="display: flex; gap: 6px; flex-wrap: wrap;">
                            <button type="button" class="btn-header-secondary" style="padding: 2px 8px; font-size: 11px; color: #EA580C;" onclick="openInstituteStaff(${i.organization_id}, ${i.id})">👥 Staff</button>
                            <button type="button" class="btn-header-secondary" style="padding: 2px 8px; font-size: 11px;" onclick="openAddInstituteModal(${i.organization_id}, ${JSON.stringify(i).replace(/"/g, '&quot;')})">✏️ Edit</button>
                            <button type="button" class="btn-header-secondary" style="padding: 2px 8px; font-size: 11px;" onclick="toggleInstituteActive(${i.id})">${i.is_active ? 'Disable' : 'Enable'}</button>
                        </td>
                    `;
                    tbody.appendChild(tr);
                });
            }
        }

        // Populate header switcher & config institute selector & staff assignment selectors
        if (currentUser && currentUser.role === 'admin') {
            populateInstituteSwitcher(organizationInstitutions);
        }

        const cfgSel = document.getElementById('cfg-institute-select');
        if (cfgSel) {
            const prevCfg = cfgSel.value;
            cfgSel.innerHTML = organizationInstitutions.map(i => `<option value="${i.id}">${i.code}: ${i.name}</option>`).join('');
            if (prevCfg && cfgSel.querySelector(`option[value="${prevCfg}"]`)) cfgSel.value = prevCfg;
            if (cfgSel.value) loadInstituteConfigForm(cfgSel.value);
        }

        filterInstSelectByOrg('user-new-org', 'user-new-inst');
    } catch (e) {
        console.error('Failed to load admin institutions:', e);
    }
}

async function loadAdminUsers() {
    const usersData = await safeFetchJson('/api/admin/users');
    adminUsersCache = usersData.users || [];
    const tbody = document.getElementById('admin-users-tbody');
    if (!tbody) return;
    tbody.innerHTML = '';

    adminUsersCache.forEach(u => {
        const isSuper = u.username === 'admin';
        const instBadge = u.role === 'admin'
            ? `<span style="background: #FFF7ED; color: #C2410C; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700;">🌐 Global Admin Access</span>`
            : (u.role === 'chairman'
                ? `<span style="background: #FFEDD5; color: #9A3412; border: 1px solid #FED7AA; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700;">👔 Chairman / Detective Access</span>`
                : (u.institution_name
                ? `<span style="background: #ECFDF5; color: #065F46; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700;">🏛️ ${u.institution_code}: ${u.institution_name}</span><div style="font-size: 10px; color: #64748B;">DB: ${u.institution_db_filename || ('inst_' + u.institution_id + '.db')}</div>`
                : `<span style="background: #FEE2E2; color: #991B1B; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700;">⚠️ Unassigned</span>`));

        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td>${u.id}</td>
            <td><b>${u.username}</b></td>
            <td>${u.full_name}</td>
            <td><span style="color: ${u.role === 'admin' ? '#C2410C' : '#475569'}; font-weight: 700;">${u.role.toUpperCase()}</span></td>
            <td><span style="font-size: 12px; color: #334155;">${u.organization_name || '-'}</span></td>
            <td>${instBadge}</td>
            <td>${u.phone || '-'}</td>
            <td>${u.is_active ? '<span style="color: #10B981; font-weight: 700;">Active</span>' : '<span style="color: #EF4444; font-weight: 700;">Disabled</span>'}</td>
            <td style="display: flex; gap: 6px; flex-wrap: wrap;">
                ${isSuper ? '<span style="color: #94A3B8; font-size: 11px;">Super Admin</span>' : `
                    <button type="button" class="btn-header-secondary" style="padding: 2px 8px; font-size: 11px; color: #EA580C;" onclick="openAssignUserModal(${u.id})">✏️ Assign / Edit</button>
                    <button type="button" class="btn-header-secondary" style="padding: 2px 8px; font-size: 11px;" onclick="toggleUserActive(${u.id})">
                        ${u.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                `}
            </td>
        `;
        tbody.appendChild(tr);
    });
}

function filterInstSelectByOrg(orgSelectId, instSelectId, preselectInstId = null) {
    const orgSel = document.getElementById(orgSelectId);
    const instSel = document.getElementById(instSelectId);
    if (!instSel) return;
    const orgId = orgSel ? orgSel.value : '';
    const filtered = orgId
        ? organizationInstitutions.filter(i => String(i.organization_id) === String(orgId))
        : organizationInstitutions;
    if (filtered.length === 0) {
        instSel.innerHTML = `<option value="">-- No active institutes in this org --</option>`;
    } else {
        instSel.innerHTML = filtered.map(i => `<option value="${i.id}">${i.code}: ${i.name}</option>`).join('');
        if (preselectInstId && instSel.querySelector(`option[value="${preselectInstId}"]`)) {
            instSel.value = String(preselectInstId);
        }
    }
}

function onNewUserRoleChange() {
    const role = document.getElementById('user-new-role').value;
    const isStaff = role === 'staff';
    const orgGrp = document.getElementById('user-new-org-group');
    const instGrp = document.getElementById('user-new-inst-group');
    if (orgGrp) orgGrp.style.display = isStaff ? 'block' : 'none';
    if (instGrp) instGrp.style.display = isStaff ? 'block' : 'none';
}

function onEditUserRoleChange() {
    const role = document.getElementById('edit-user-role').value;
    const isStaff = role === 'staff';
    const orgGrp = document.getElementById('edit-user-org-group');
    const instGrp = document.getElementById('edit-user-inst-group');
    if (orgGrp) orgGrp.style.display = isStaff ? 'block' : 'none';
    if (instGrp) instGrp.style.display = isStaff ? 'block' : 'none';
}

function openOrgModal(org = null) {
    document.getElementById('org-modal-title').textContent = org ? 'Edit Organization' : 'Create New Organization';
    document.getElementById('org-form-id').value = org ? org.id : '';
    document.getElementById('org-form-code').value = org ? org.code : '';
    document.getElementById('org-form-name').value = org ? org.name : '';
    document.getElementById('org-form-desc').value = org ? (org.description || '') : '';
    openModal('modal-organization');
}

async function handleSaveOrganization(e) {
    e.preventDefault();
    const payload = {
        id: document.getElementById('org-form-id').value || null,
        code: document.getElementById('org-form-code').value.trim(),
        name: document.getElementById('org-form-name').value.trim(),
        description: document.getElementById('org-form-desc').value.trim()
    };
    try {
        const data = await safeFetchJson('/api/admin/organizations/save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (data.success) {
            alert(`✅ ${data.message}`);
            closeModal('modal-organization');
            await loadAdminData();
        } else {
            alert(data.error || 'Failed to save organization');
        }
    } catch (err) {
        alert(err.message || 'Error saving organization');
    }
}

function openAddInstituteModal(orgId = null, instObj = null) {
    document.getElementById('inst-modal-title').textContent = instObj ? 'Edit Institute' : 'Create Institute Under Organization';
    document.getElementById('inst-form-id').value = instObj ? instObj.id : '';
    const orgSel = document.getElementById('inst-form-org');
    if (orgSel && (orgId || (instObj && instObj.organization_id))) {
        orgSel.value = String(instObj ? instObj.organization_id : orgId);
    }
    document.getElementById('inst-form-code').value = instObj ? instObj.code : '';
    document.getElementById('inst-form-name').value = instObj ? instObj.name : '';
    document.getElementById('inst-form-contact').value = instObj ? (instObj.contact_person || '') : '';
    document.getElementById('inst-form-phone').value = instObj ? (instObj.phone || '') : '';
    openModal('modal-institute');
}

async function handleSaveInstitute(e) {
    e.preventDefault();
    const payload = {
        id: document.getElementById('inst-form-id').value || null,
        organization_id: parseInt(document.getElementById('inst-form-org').value),
        code: document.getElementById('inst-form-code').value.trim(),
        name: document.getElementById('inst-form-name').value.trim(),
        contact_person: document.getElementById('inst-form-contact').value.trim(),
        phone: document.getElementById('inst-form-phone').value.trim()
    };

    try {
        const data = await safeFetchJson('/api/institutions/save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (data.success) {
            alert(`✅ ${data.message}`);
            closeModal('modal-institute');
            await loadAdminData();
            loadDashboardData();
        } else {
            alert(data.error || 'Failed to save institution');
        }
    } catch (err) {
        alert(err.message || 'Error saving institution');
    }
}

async function toggleInstituteActive(id) {
    try {
        const data = await safeFetchJson('/api/institutions/toggle', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id })
        });
        if (data.success) {
            await loadAdminData();
        } else {
            alert(data.error || 'Failed to update institute status');
        }
    } catch (err) {
        alert(err.message || 'Error toggling institute');
    }
}

async function loadInstituteConfigForm(instId) {
    if (!instId) return;
    try {
        const cfg = await safeFetchJson(`/api/admin/config?institution_id=${instId}`);
        document.getElementById('cfg-college-name').value = cfg.college_name || '';
        document.getElementById('cfg-cost-copy').value = cfg.cost_per_copy;
        document.getElementById('cfg-paper-cost-sheet').value = cfg.paper_cost_sheet;
        document.getElementById('cfg-paper-stock').value = cfg.paper_stock_sheets;
        document.getElementById('cfg-phone').value = cfg.store_keeper_phone || '';
        document.getElementById('cfg-name').value = cfg.store_keeper_name || '';
    } catch (e) {
        console.warn('Config load failed:', e);
    }
}

async function handleConfigSave(e) {
    e.preventDefault();
    const instId = document.getElementById('cfg-institute-select').value;
    if (!instId) {
        alert('Please select an institute to configure.');
        return;
    }
    const payload = {
        institution_id: parseInt(instId),
        college_name: document.getElementById('cfg-college-name').value.trim(),
        cost_per_copy: parseFloat(document.getElementById('cfg-cost-copy').value),
        paper_cost_sheet: parseFloat(document.getElementById('cfg-paper-cost-sheet').value),
        paper_stock_sheets: parseInt(document.getElementById('cfg-paper-stock').value),
        store_keeper_phone: document.getElementById('cfg-phone').value.trim(),
        store_keeper_name: document.getElementById('cfg-name').value.trim()
    };

    try {
        const data = await safeFetchJson('/api/admin/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (data.success) {
            alert(`✅ ${data.message}`);
            fetchSystemStatus();
        } else {
            alert(data.error || 'Failed to save config');
        }
    } catch (e) {
        alert('Failed to save config: ' + e.message);
    }
}

async function handleCreateUser(e) {
    e.preventDefault();
    const role = document.getElementById('user-new-role').value;
    const instVal = document.getElementById('user-new-inst').value;
    const orgVal = document.getElementById('user-new-org').value;

    if (role === 'staff' && !instVal) {
        alert('Please select an Institute to assign this staff account to.');
        return;
    }

    const payload = {
        full_name: document.getElementById('user-new-fullname').value.trim(),
        username: document.getElementById('user-new-username').value.trim(),
        password: document.getElementById('user-new-password').value.trim(),
        role: role,
        phone: document.getElementById('user-new-phone').value.trim(),
        organization_id: role === 'staff' && orgVal ? parseInt(orgVal) : null,
        institution_id: role === 'staff' && instVal ? parseInt(instVal) : null
    };

    try {
        const data = await safeFetchJson('/api/admin/users/create', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (data.success) {
            alert(`✅ ${data.message}`);
            document.getElementById('user-new-fullname').value = '';
            document.getElementById('user-new-username').value = '';
            document.getElementById('user-new-password').value = '';
            document.getElementById('user-new-phone').value = '';
            loadAdminData();
        } else {
            alert(data.error || 'Failed to create user');
        }
    } catch (e) {
        alert('Server communication error: ' + e.message);
    }
}

function openAssignUserModal(userId) {
    const u = adminUsersCache.find(x => x.id === userId);
    if (!u) return;
    document.getElementById('edit-user-id').value = u.id;
    document.getElementById('edit-user-username').value = u.username;
    document.getElementById('edit-user-fullname').value = u.full_name;
    document.getElementById('edit-user-role').value = u.role;
    document.getElementById('edit-user-phone').value = u.phone || '';
    document.getElementById('edit-user-password').value = '';

    const orgSel = document.getElementById('edit-user-org');
    if (orgSel && u.organization_id) {
        orgSel.value = String(u.organization_id);
    }
    filterInstSelectByOrg('edit-user-org', 'edit-user-inst', u.institution_id);
    onEditUserRoleChange();
    openModal('modal-assign-user');
}

async function handleUpdateUser(e) {
    e.preventDefault();
    const role = document.getElementById('edit-user-role').value;
    const orgVal = document.getElementById('edit-user-org').value;
    const instVal = document.getElementById('edit-user-inst').value;
    const newPwd = document.getElementById('edit-user-password').value.trim();

    if (role === 'staff' && !instVal) {
        alert('Please assign an Institute for this staff user.');
        return;
    }

    const payload = {
        id: parseInt(document.getElementById('edit-user-id').value),
        full_name: document.getElementById('edit-user-fullname').value.trim(),
        role: role,
        phone: document.getElementById('edit-user-phone').value.trim(),
        organization_id: role === 'staff' && orgVal ? parseInt(orgVal) : null,
        institution_id: role === 'staff' && instVal ? parseInt(instVal) : null,
        new_password: newPwd || undefined
    };

    try {
        const data = await safeFetchJson('/api/admin/users/update', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (data.success) {
            alert(`✅ ${data.message}`);
            closeModal('modal-assign-user');
            loadAdminData();
        } else {
            alert(data.error || 'Failed to update staff assignment');
        }
    } catch (err) {
        alert('Server error: ' + err.message);
    }
}

async function toggleUserActive(id) {
    try {
        const data = await safeFetchJson('/api/admin/users/toggle', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id })
        });
        if (data.success) {
            loadAdminData();
        } else {
            alert(data.error || 'Action failed');
        }
    } catch (e) {
        alert('Failed to update user status: ' + e.message);
    }
}

// ================= MODAL HELPERS =================

function openModal(id) {
    const m = document.getElementById(id);
    if (m) m.classList.add('active');
}

function closeModal(id) {
    const m = document.getElementById(id);
    if (m) m.classList.remove('active');
}

async function openQrModal() {
    try {
        const data = await safeFetchJson('/api/qr');
        document.getElementById('qr-modal-img').src = `data:image/png;base64,${data.qr_base64}`;
        document.getElementById('qr-modal-url').textContent = data.url;
        openModal('modal-qr');
    } catch (e) {
        alert('Failed to load QR code: ' + e.message);
    }
}

// ================= FIRST-TIME ONBOARDING CONFIGURATION =================

async function handleFirstTimeSetupSubmit(e) {
    e.preventDefault();
    const orgName = document.getElementById('setup-org-name').value.trim();
    const collegeCode = document.getElementById('setup-college-code').value.trim();
    const college = document.getElementById('setup-college-name').value.trim();
    const paper = parseInt(document.getElementById('setup-paper-stock').value) || 5000;
    const cost = parseFloat(document.getElementById('setup-cost-copy').value) || 1.50;
    const p1 = document.getElementById('setup-admin-pwd').value.trim();
    const p2 = document.getElementById('setup-admin-pwd-confirm').value.trim();

    const staffFullname = document.getElementById('setup-staff-fullname').value.trim();
    const staffPhone = document.getElementById('setup-staff-phone').value.trim();
    const staffUsername = document.getElementById('setup-staff-username').value.trim();
    const staffPassword = document.getElementById('setup-staff-password').value.trim();

    if (!orgName || !college) {
        alert('Organization Name and First Institute Name are required');
        return;
    }

    const pwdSection = document.getElementById('setup-admin-pwd-section');
    const requireSetupPwd = pwdSection && pwdSection.style.display !== 'none';

    if (requireSetupPwd) {
        if (p1 !== p2) {
            alert('New Admin passwords do not match. Please re-enter.');
            return;
        }

        if (p1.length < 4 || p1 === 'Admin*26' || p1.toLowerCase() === 'admin') {
            alert('Admin password must be at least 4 characters and not the default password.');
            return;
        }
    }

    if (!staffUsername || !staffPassword) {
        alert('Please provide Staff Username and Password to create the first operator account.');
        return;
    }

    try {
        const payload = {
            organization_name: orgName,
            college_code: collegeCode || 'INST-01',
            college_name: college,
            store_keeper_name: staffFullname,
            store_keeper_phone: staffPhone,
            paper_stock_sheets: paper,
            cost_per_copy: cost,
            admin_password: p1,
            staff_fullname: staffFullname,
            staff_username: staffUsername,
            staff_password: staffPassword,
            staff_phone: staffPhone
        };

        const data = await safeFetchJson('/api/setup/first-time', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (data.success) {
            currentSystemConfigured = true;
            firstTimeModalDismissed = true;
            closeModal('modal-first-time-setup');
            alert('🎉 Organization, Institute & Staff Setup Completed!\nYou can now manage additional Organizations, Institutes, and Staff from Administration.');
            fetchSystemStatus();
            switchView('admin');
            switchAdminTab('orgs');
        } else {
            alert(data.error || 'Failed to save configuration');
        }
    } catch (err) {
        alert('Setup error: ' + err.message);
    }
}

// ================= STORE AI ASSISTANT =================

// ================= DEDICATED CASH VS UPI PAGE =================

function setCashUpiPreset(preset) {
    ['today', '7days', 'month', 'all'].forEach(p => {
        const btn = document.getElementById(`cu-chip-${p}`);
        if (btn) btn.classList.toggle('active', p === preset);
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
        start = fmt(new Date(now.getFullYear(), now.month ? now.month : now.getMonth(), 1));
    } else if (preset === 'all') {
        start = '2025-01-01';
        end = '2030-12-31';
    }
    const sEl = document.getElementById('cu-start-date');
    const eEl = document.getElementById('cu-end-date');
    if (sEl) sEl.value = start;
    if (eEl) eEl.value = end;
    loadCashUpiPage();
}

async function loadCashUpiPage() {
    const sEl = document.getElementById('cu-start-date');
    const eEl = document.getElementById('cu-end-date');
    const todayStr = new Date().toISOString().split('T')[0];
    if (sEl && !sEl.value) sEl.value = todayStr;
    if (eEl && !eEl.value) eEl.value = todayStr;

    try {
        const effId = getEffectiveInstitutionId();
        let url = `/api/financial/cash-upi?start_date=${encodeURIComponent(sEl ? sEl.value : todayStr)}&end_date=${encodeURIComponent(eEl ? eEl.value : todayStr)}`;
        if (effId && effId !== 'all') url += `&institution_id=${effId}`;
        const d = await safeFetchJson(url);

        document.getElementById('cu-grand-total').textContent = `₹${(d.grand_total || 0).toFixed(2)}`;
        document.getElementById('cu-cash-total').textContent = `₹${(d.cash_total || 0).toFixed(2)}`;
        document.getElementById('cu-upi-total').textContent = `₹${(d.upi_total || 0).toFixed(2)}`;
        document.getElementById('cu-cash-pct-badge').textContent = `${d.cash_pct || 0}%`;
        document.getElementById('cu-upi-pct-badge').textContent = `${d.upi_pct || 0}%`;
        document.getElementById('cu-cash-sub').textContent = `${d.cash_count || 0} bills • Items: ₹${(d.cash_items_total || 0).toFixed(2)} | Copies: ₹${(d.cash_copies_total || 0).toFixed(2)}`;
        document.getElementById('cu-upi-sub').textContent = `${d.upi_count || 0} bills • Items: ₹${(d.upi_items_total || 0).toFixed(2)} | Copies: ₹${(d.upi_copies_total || 0).toFixed(2)}`;

        const cashPct = d.cash_pct || 0;
        const upiPct = d.upi_pct || 0;
        document.getElementById('cu-bar-cash-lbl').textContent = `💵 Cash: ${cashPct}% (₹${(d.cash_total || 0).toFixed(2)})`;
        document.getElementById('cu-bar-upi-lbl').textContent = `📱 UPI: ${upiPct}% (₹${(d.upi_total || 0).toFixed(2)})`;
        document.getElementById('cu-bar-cash').style.width = `${(d.grand_total > 0) ? cashPct : 50}%`;
        document.getElementById('cu-bar-upi').style.width = `${(d.grand_total > 0) ? upiPct : 50}%`;

        const renderModeRows = (tbodyId, list, color) => {
            const tb = document.getElementById(tbodyId);
            if (!tb) return;
            if (!list || list.length === 0) {
                tb.innerHTML = `<tr><td colspan="4" style="text-align: center; color: #94A3B8; padding: 18px;">No transactions in selected dates.</td></tr>`;
                return;
            }
            tb.innerHTML = list.map(t => `
                <tr>
                    <td><b style="font-family: monospace;">${t.receipt_no}</b></td>
                    <td style="font-size: 11px;">${t.items_summary || 'Store Sale'}</td>
                    <td><b style="color: ${color};">₹${Number(t.total_amount || 0).toFixed(2)}</b></td>
                    <td style="font-size: 11px; color: #64748B;">${t.timestamp}</td>
                </tr>
            `).join('');
        };
        renderModeRows('cu-cash-tbody', d.cash_transactions, '#15803D');
        renderModeRows('cu-upi-tbody', d.upi_transactions, '#C2410C');
    } catch (e) {
        console.error('Cash vs UPI load failed:', e);
    }
}

// ================= DEDICATED STAFF OFFICIAL PURCHASE HISTORY PAGE =================

let dedicatedStaffTimer = null;
function debounceDedicatedStaffHistory() {
    clearTimeout(dedicatedStaffTimer);
    dedicatedStaffTimer = setTimeout(() => loadDedicatedStaffHistory(), 300);
}

function setDedicatedStaffRange(preset) {
    ['all', 'today', '7days', 'month'].forEach(p => {
        const btn = document.getElementById(`sh-chip-${p}`);
        if (btn) btn.classList.toggle('active', p === preset);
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
    const sEl = document.getElementById('sh-start');
    const eEl = document.getElementById('sh-end');
    if (sEl) sEl.value = start;
    if (eEl) eEl.value = end;
    loadDedicatedStaffHistory();
}

function exportStaffHistoryExcel() {
    const start = document.getElementById('sh-start')?.value || '2025-01-01';
    const end = document.getElementById('sh-end')?.value || '2030-12-31';
    window.location.href = appendScopeParams(`/api/staff-usage/export?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`);
}

function exportStaffHistoryPdf() {
    const start = document.getElementById('sh-start')?.value || '2025-01-01';
    const end = document.getElementById('sh-end')?.value || '2030-12-31';
    window.location.href = appendScopeParams(`/api/staff-usage/export-pdf?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`);
}

async function loadDedicatedStaffHistory() {
    const sEl = document.getElementById('sh-start');
    const eEl = document.getElementById('sh-end');
    if (sEl && !sEl.value) sEl.value = '2025-01-01';
    if (eEl && !eEl.value) eEl.value = '2030-12-31';

    const start = sEl ? sEl.value : '2025-01-01';
    const end = eEl ? eEl.value : '2030-12-31';
    const search = (document.getElementById('sh-search')?.value || '').trim();
    const dept = document.getElementById('sh-dept')?.value || '';
    const sort = document.getElementById('sh-sort')?.value || 'value_desc';

    try {
        const effId = getEffectiveInstitutionId();
        let url = `/api/staff-usage?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}&sort_by=${encodeURIComponent(sort)}`;
        if (search) url += `&search=${encodeURIComponent(search)}`;
        if (dept) url += `&department=${encodeURIComponent(dept)}`;
        if (effId && effId !== 'all') url += `&institution_id=${effId}`;
        const d = await safeFetchJson(url);

        const deptSel = document.getElementById('sh-dept');
        if (deptSel && Array.isArray(d.departments)) {
            const prev = deptSel.value;
            deptSel.innerHTML = `<option value="">All Departments</option>` +
                d.departments.map(dep => `<option value="${dep}">${dep}</option>`).join('');
            if (prev && deptSel.querySelector(`option[value="${prev}"]`)) deptSel.value = prev;
        }

        const sum = d.summary || {};
        document.getElementById('sh-sum-staff').textContent = `${sum.total_staff_count || 0} Staff`;
        document.getElementById('sh-sum-val').textContent = `₹${(sum.grand_total_items_value || 0).toFixed(2)}`;
        document.getElementById('sh-sum-units').textContent = `${sum.grand_total_items_count || 0} Units`;
        document.getElementById('sh-sum-copies').textContent = `${sum.grand_total_copies_sheets || 0} Sheets`;

        const box = document.getElementById('sh-detailed-list');
        if (!box) return;
        const list = d.staff_list || [];
        if (list.length === 0) {
            box.innerHTML = `<div style="text-align: center; color: #94A3B8; padding: 30px; background: #F8FAFC; border-radius: 10px;">No official staff purchase or copy records found for this filter.</div>`;
            return;
        }

        box.innerHTML = list.map(st => {
            const itemsSummary = (st.items_breakdown || []).map(it =>
                `<span style="background: #F0FDF4; border: 1px solid #BBF7D0; color: #166534; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700;">${it.item_name}: ${it.quantity} pcs (₹${Number(it.total_value || 0).toFixed(2)})</span>`
            ).join(' ');
            const activityRows = (st.activity || []).map(a => `
                <tr>
                    <td style="font-family: monospace; font-size: 11px;">${a.timestamp}</td>
                    <td><b style="font-family: monospace; font-size: 11px;">${a.receipt_no}</b></td>
                    <td>${a.type === 'ITEM_ISSUE' ? '<span style="background:#FFF7ED;color:#C2410C;padding:2px 6px;border-radius:4px;font-size:10px;font-weight:800;">🏛️ Items Free</span>' : '<span style="background:#FEF3C7;color:#B45309;padding:2px 6px;border-radius:4px;font-size:10px;font-weight:800;">📄 Copies Free</span>'}</td>
                    <td style="font-size: 12px;"><b>${a.summary}</b></td>
                    <td style="font-size: 11px; color: #475569;"><i>${a.purpose}</i></td>
                    <td style="font-size: 11px; color: #64748B;">${a.operator}</td>
                </tr>
            `).join('');

            return `
                <div style="background: #FFFFFF; border: 1.5px solid #E2E8F0; border-radius: 12px; padding: 14px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 8px;">
                        <div>
                            <span style="background: #FFF7ED; color: #C2410C; font-family: monospace; font-size: 11px; font-weight: 800; padding: 2px 8px; border-radius: 4px;">${st.staff_id}</span>
                            <b style="font-size: 15px; color: #0F172A; margin-left: 6px;">${st.staff_name}</b>
                            <span style="font-size: 12px; color: #64748B; margin-left: 6px;">• ${st.department}${st.staff_phone ? ' • 📞 ' + st.staff_phone : ''}</span>
                        </div>
                        <div style="display: flex; gap: 10px; align-items: center;">
                            <span style="font-size: 12px; font-weight: 700; color: #7E22CE;">${st.total_items_count} units</span>
                            <span style="font-size: 12px; font-weight: 700; color: #B45309;">${st.total_copies_sheets} sheets</span>
                            <span style="font-size: 14px; font-weight: 900; color: #16A34A;">₹${Number(st.total_items_value || 0).toFixed(2)}</span>
                        </div>
                    </div>
                    ${itemsSummary ? `<div style="display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px;">${itemsSummary}</div>` : ''}
                    <div class="data-table-wrapper" style="max-height: 220px; overflow-y: auto;">
                        <table class="saas-table">
                            <thead><tr><th>Date &amp; Time</th><th>Receipt</th><th>Type</th><th>Items / Copies</th><th>Purpose</th><th>Operator</th></tr></thead>
                            <tbody>${activityRows}</tbody>
                        </table>
                    </div>
                </div>
            `;
        }).join('');
    } catch (e) {
        console.error('Dedicated staff history load error:', e);
    }
}

async function loadAiBriefing() {
    const box = document.getElementById('ai-chat-messages');
    if (!box) return;
    box.innerHTML = `
        <div class="ai-message assistant">
            <div>Analyzing real-time store database... ⚡</div>
        </div>
    `;

    try {
        const data = await safeFetchJson('/api/ai/insights');
        box.innerHTML = '';
        appendAiMessage('assistant', data.response || 'No briefing response received.');
    } catch (e) {
        box.innerHTML = '';
        appendAiMessage('assistant', `⚠️ Could not generate briefing: ${e.message}`);
    }
}

function askAiPrompt(promptText) {
    const input = document.getElementById('ai-chat-input');
    if (input) input.value = promptText;
    const form = input.closest('form');
    if (form) form.dispatchEvent(new Event('submit', { cancelable: true }));
}

async function handleAiChatSubmit(e) {
    e.preventDefault();
    const input = document.getElementById('ai-chat-input');
    const prompt = input.value.trim();
    if (!prompt) return;

    appendAiMessage('user', prompt);
    input.value = '';

    const sendBtn = document.getElementById('ai-send-btn');
    if (sendBtn) sendBtn.disabled = true;

    // Loading indicator
    const tempId = 'ai-loading-' + Date.now();
    const box = document.getElementById('ai-chat-messages');
    const loadingEl = document.createElement('div');
    loadingEl.id = tempId;
    loadingEl.className = 'ai-message assistant';
    loadingEl.innerHTML = `<div>Analyzing store database records... ⏳</div>`;
    box.appendChild(loadingEl);
    box.scrollTop = box.scrollHeight;

    try {
        const data = await safeFetchJson('/api/ai/query', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt })
        });
        const el = document.getElementById(tempId);
        if (el) el.remove();
        appendAiMessage('assistant', data.response || 'No insight available.');
    } catch (err) {
        const el = document.getElementById(tempId);
        if (el) el.remove();
        appendAiMessage('assistant', `⚠️ Query failed: ${err.message}`);
    } finally {
        if (sendBtn) sendBtn.disabled = false;
    }
}

function appendAiMessage(role, text) {
    const box = document.getElementById('ai-chat-messages');
    if (!box) return;

    const msg = document.createElement('div');
    msg.className = `ai-message ${role}`;

    const now = new Date();
    const timeStr = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;

    let formattedText = text
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/\*\*(.*?)\*\*/g, '<b>$1</b>')
        .replace(/\n\n/g, '<br><br>')
        .replace(/\n/g, '<br>');

    msg.innerHTML = `
        <div>${formattedText}</div>
        <div class="ai-message-time">${timeStr} • ${role === 'user' ? 'You' : 'Crosop Store AI'}</div>
    `;

    box.appendChild(msg);
    box.scrollTop = box.scrollHeight;
}

function clearAiChat() {
    const box = document.getElementById('ai-chat-messages');
    if (box) {
        box.innerHTML = '';
        appendAiMessage('assistant', 'Chat cleared. Ask me anything about store sales, revenue, low stock alerts, or anti-paper loss audits!');
    }
}

let currentHubPreset = 'today';

function openReportsHubModal() {
    setReportsHubPreset(currentHubPreset || 'today');
    openModal('modal-reports-hub');
}

function setReportsHubPreset(preset) {
    currentHubPreset = preset;
    ['today', '7days', 'month', 'all'].forEach(p => {
        const chip = document.getElementById(`hub-chip-${p}`);
        if (chip) chip.classList.toggle('active', p === preset);
    });
    const today = new Date();
    const fmt = d => d.toISOString().split('T')[0];
    let s = fmt(today);
    let e = fmt(today);
    if (preset === '7days') {
        const d7 = new Date(today);
        d7.setDate(d7.getDate() - 6);
        s = fmt(d7);
    } else if (preset === 'month') {
        s = fmt(new Date(today.getFullYear(), today.getMonth(), 1));
    } else if (preset === 'all') {
        s = '2025-01-01';
        e = fmt(today);
    }
    const sEl = document.getElementById('hub-start-date');
    const eEl = document.getElementById('hub-end-date');
    if (sEl) sEl.value = s;
    if (eEl) eEl.value = e;
}

function downloadHubReport(kind, fmt) {
    const today = new Date().toISOString().split('T')[0];
    const start = document.getElementById('hub-start-date')?.value || today;
    const end = document.getElementById('hub-end-date')?.value || today;
    const isPdf = fmt === 'pdf';
    const routes = {
        sales: isPdf
            ? `/api/transactions/export-pdf?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`
            : `/api/transactions/export?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`,
        cashupi: isPdf
            ? `/api/financial/cash-upi/export-pdf?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`
            : `/api/financial/cash-upi/export?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`,
        staff: isPdf
            ? `/api/staff-usage/export-pdf?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`
            : `/api/staff-usage/export?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(end)}`,
        paper: isPdf
            ? `/api/paper-audit/export-pdf?date=${encodeURIComponent(currentHubPreset === 'all' ? 'ALL' : end)}`
            : `/api/paper-audit/export?date=${encodeURIComponent(currentHubPreset === 'all' ? 'ALL' : end)}`,
        inventory: isPdf ? '/api/inventory/export-pdf' : '/api/inventory/export-excel',
    };
    const path = routes[kind];
    if (path) {
        window.location.href = appendScopeParams(path);
    }
}



