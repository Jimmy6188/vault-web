/**
 * Vault Web — 前端逻辑
 */

// === 状态 ===
let entries = [];
let currentEntryId = null;
let importFile = null;
let importData = null;

// === 初始化 ===
document.addEventListener("DOMContentLoaded", async () => {
    await checkStatus();

    // 搜索和筛选
    document.getElementById("search-input").addEventListener("input", debounce(loadEntries, 300));
    document.getElementById("category-filter").addEventListener("change", loadEntries);

    // 拖拽上传
    const uploadArea = document.getElementById("upload-area");
    if (uploadArea) {
        uploadArea.addEventListener("dragover", (e) => { e.preventDefault(); uploadArea.style.borderColor = "var(--primary)"; });
        uploadArea.addEventListener("dragleave", () => { uploadArea.style.borderColor = ""; });
        uploadArea.addEventListener("drop", (e) => {
            e.preventDefault();
            uploadArea.style.borderColor = "";
            if (e.dataTransfer.files.length) handleFile(e.dataTransfer.files[0]);
        });
    }

    // 回车解锁
    document.getElementById("unlock-password").addEventListener("keydown", (e) => { if (e.key === "Enter") unlock(); });
    document.getElementById("setup-password-confirm").addEventListener("keydown", (e) => { if (e.key === "Enter") setupPassword(); });
});

// === API 调用 ===
async function api(method, path, body = null) {
    const opts = { method, headers: {} };
    if (body && !(body instanceof FormData)) {
        opts.headers["Content-Type"] = "application/json";
        opts.body = JSON.stringify(body);
    } else if (body instanceof FormData) {
        opts.body = body;
    }
    const res = await fetch(path, opts);
    if (res.status === 401) {
        showLockScreen();
        throw new Error("未解锁");
    }
    return res;
}

// === 状态检查 ===
async function checkStatus() {
    const res = await fetch("/api/status");
    const data = await res.json();

    if (!data.has_password) {
        showLockScreen("setup");
    } else if (!data.unlocked) {
        showLockScreen("unlock");
    } else {
        showMainApp();
    }
}

// === 界面切换 ===
function showLockScreen(mode) {
    document.getElementById("lock-screen").classList.remove("hidden");
    document.getElementById("main-app").classList.add("hidden");
    document.getElementById("setup-section").classList.toggle("hidden", mode !== "setup");
    document.getElementById("unlock-section").classList.toggle("hidden", mode !== "unlock");
    document.getElementById("forgot-section").classList.add("hidden");
    document.getElementById("reset-confirm-section").classList.add("hidden");
    document.getElementById("lock-error").classList.add("hidden");
    document.getElementById("unlock-error").classList.add("hidden");
    document.getElementById("forgot-error").classList.add("hidden");
    document.getElementById("forgot-answer").value = "";
}

function showMainApp() {
    document.getElementById("lock-screen").classList.add("hidden");
    document.getElementById("main-app").classList.remove("hidden");
    loadEntries();
}

// === 锁定/解锁 ===
async function setupPassword() {
    const pw = document.getElementById("setup-password").value;
    const pw2 = document.getElementById("setup-password-confirm").value;
    if (pw !== pw2) return showLockError("两次输入的密码不一致");
    if (pw.length < 4) return showLockError("密码至少 4 位");

    // 安全问题
    const questionEl = document.getElementById("setup-question");
    const question = questionEl.value;
    const customQuestion = document.getElementById("setup-custom-question").value.trim();
    const answer = document.getElementById("setup-answer").value.trim();

    if (!question) return showLockError("请选择安全问题");
    if (question === "custom" && !customQuestion) return showLockError("请输入自定义问题");
    if (answer.length < 2) return showLockError("答案至少 2 个字符");

    const questionText = question === "custom" ? customQuestion : questionEl.options[questionEl.selectedIndex].text;

    const res = await api("POST", "/api/setup", {
        password: pw,
        security_question: questionText,
        security_answer: answer,
    });
    if (!res.ok) return showLockError((await res.json()).error);
    showMainApp();
}

async function unlock() {
    const pw = document.getElementById("unlock-password").value;
    document.getElementById("unlock-error").classList.add("hidden");
    const res = await api("POST", "/api/unlock", { password: pw });
    if (!res.ok) {
        showUnlockError("❌ 密码错误，请重试");
        document.getElementById("unlock-password").value = "";
        document.getElementById("unlock-password").focus();
        return;
    }
    showMainApp();
}

async function lockVault() {
    await api("POST", "/api/lock");
    showLockScreen("unlock");
}

function showLockError(msg) {
    const el = document.getElementById("lock-error");
    el.textContent = msg;
    el.classList.remove("hidden");
}

function showUnlockError(msg) {
    const el = document.getElementById("unlock-error");
    el.textContent = msg;
    el.classList.remove("hidden");
}

function showForgotPassword() {
    document.getElementById("unlock-section").classList.add("hidden");
    document.getElementById("forgot-section").classList.remove("hidden");
    document.getElementById("unlock-error").classList.add("hidden");
    // 加载安全问题
    loadSecurityQuestion();
}

async function loadSecurityQuestion() {
    const res = await fetch("/api/security-question");
    const data = await res.json();
    if (data.question) {
        document.getElementById("forgot-question-label").textContent = data.question;
    } else {
        document.getElementById("forgot-question-label").textContent = "未设置安全问题，无法重置";
    }
}

async function verifySecurityAnswer() {
    const answer = document.getElementById("forgot-answer").value.trim();
    if (!answer) return;
    const res = await fetch("/api/verify-answer", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({answer}),
    });
    if (!res.ok) {
        const data = await res.json();
        const errEl = document.getElementById("forgot-error");
        errEl.textContent = "❌ " + (data.error || "答案错误");
        errEl.classList.remove("hidden");
        document.getElementById("forgot-answer").value = "";
        return;
    }
    // 验证通过，显示确认重置
    document.getElementById("forgot-section").classList.add("hidden");
    document.getElementById("reset-confirm-section").classList.remove("hidden");
}

async function resetVault() {
    if (!confirm("确定要重置吗？所有数据将被删除！")) return;
    const res = await api("POST", "/api/reset");
    if (!res.ok) return showToast("重置失败", "error");
    showToast("已重置，请设置新密码", "success");
    showLockScreen("setup");
}

// 安全问题选择切换
document.addEventListener("change", (e) => {
    if (e.target.id === "setup-question") {
        const customInput = document.getElementById("setup-custom-question");
        customInput.classList.toggle("hidden", e.target.value !== "custom");
    }
});

// === 条目加载 ===
async function loadEntries() {
    const q = document.getElementById("search-input").value;
    const cat = document.getElementById("category-filter").value;
    let url = "/api/entries";
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (cat) params.set("category", cat);
    if (params.toString()) url += "?" + params.toString();

    const res = await api("GET", url);
    entries = await res.json();
    renderEntries();
}

function renderEntries() {
    const list = document.getElementById("entry-list");
    const empty = document.getElementById("empty-state");

    if (!entries.length) {
        list.innerHTML = "";
        empty.classList.remove("hidden");
        return;
    }

    empty.classList.add("hidden");
    list.innerHTML = entries.map(e => `
        <div class="entry-card" onclick="showDetail('${e.id}')">
            <div class="entry-card-header">
                <span class="entry-card-title">${esc(e.provider)}</span>
                <span class="entry-card-category">${esc(e.category)}</span>
            </div>
            <div class="entry-card-meta">
                ${e.username ? `<span>👤 ${esc(e.username)}</span>` : ""}
                ${e.api_key ? `<span>🔑 ${mask(e.api_key)}</span>` : ""}
                ${e.website ? `<span>🌐 ${esc(e.website)}</span>` : ""}
            </div>
        </div>
    `).join("");
}

// === 新增/编辑弹窗 ===
function showAddForm() {
    document.getElementById("modal-title").textContent = "新增条目";
    document.getElementById("entry-form").reset();
    document.getElementById("entry-id").value = "";
    document.getElementById("custom-fields").innerHTML = "";
    document.getElementById("entry-modal").classList.remove("hidden");
}

function closeModal() {
    document.getElementById("entry-modal").classList.add("hidden");
}

async function saveEntry(ev) {
    ev.preventDefault();
    const id = document.getElementById("entry-id").value;

    // 收集自定义字段
    const customFields = {};
    document.querySelectorAll("#custom-fields .custom-field-row").forEach(row => {
        const key = row.querySelector(".cf-key").value.trim();
        const val = row.querySelector(".cf-val").value.trim();
        if (key) customFields[key] = val;
    });

    const data = {
        provider: document.getElementById("entry-provider").value,
        category: document.getElementById("entry-category").value,
        website: document.getElementById("entry-website").value,
        api_url: document.getElementById("entry-api-url").value,
        api_key: document.getElementById("entry-api-key").value,
        username: document.getElementById("entry-username").value,
        password: document.getElementById("entry-password").value,
        notes: document.getElementById("entry-notes").value,
        custom_fields: customFields,
    };

    if (id) {
        await api("PUT", `/api/entries/${id}`, data);
        showToast("已更新", "success");
    } else {
        await api("POST", "/api/entries", data);
        showToast("已添加", "success");
    }

    closeModal();
    loadEntries();
}

// === 详情弹窗 ===
function showDetail(id) {
    const entry = entries.find(e => e.id === id);
    if (!entry) return;
    currentEntryId = id;

    document.getElementById("detail-title").textContent = entry.provider;

    const customFieldsHtml = Object.entries(entry.custom_fields || {}).map(([k, v]) => `
        <div class="detail-row">
            <span class="detail-label">${esc(k)}</span>
            <span class="detail-value copyable" onclick="copyText('${esc(v)}')">${esc(v)}</span>
        </div>
    `).join("");

    document.getElementById("detail-content").innerHTML = `
        <div class="detail-section">
            <h3>基本信息</h3>
            <div class="detail-row"><span class="detail-label">分类</span><span class="detail-value">${esc(entry.category)}</span></div>
            ${entry.website ? `<div class="detail-row"><span class="detail-label">官网</span><span class="detail-value copyable" onclick="copyText('${esc(entry.website)}')">${esc(entry.website)}</span></div>` : ""}
            ${entry.api_url ? `<div class="detail-row"><span class="detail-label">API URL</span><span class="detail-value copyable" onclick="copyText('${esc(entry.api_url)}')">${esc(entry.api_url)}</span></div>` : ""}
        </div>
        <div class="detail-section">
            <h3>凭证</h3>
            ${entry.username ? `<div class="detail-row"><span class="detail-label">账户名</span><span class="detail-value copyable" onclick="copyText('${esc(entry.username)}')">${esc(entry.username)}</span></div>` : ""}
            ${entry.api_key ? `<div class="detail-row"><span class="detail-label">API Key</span><span class="detail-value copyable" onclick="copyText('${esc(entry.api_key)}')">${esc(entry.api_key)}</span></div>` : ""}
            ${entry.password ? `<div class="detail-row"><span class="detail-label">密码</span><span class="detail-value copyable" onclick="copyText('${esc(entry.password)}')">${esc(entry.password)}</span></div>` : ""}
        </div>
        ${customFieldsHtml ? `<div class="detail-section"><h3>自定义字段</h3>${customFieldsHtml}</div>` : ""}
        ${entry.notes ? `<div class="detail-section"><h3>备注</h3><p style="font-size:14px">${esc(entry.notes).replace(/\n/g, "<br>")}</p></div>` : ""}
    `;

    document.getElementById("detail-modal").classList.remove("hidden");
}

function closeDetailModal() {
    document.getElementById("detail-modal").classList.add("hidden");
    currentEntryId = null;
}

function editCurrentEntry() {
    const entry = entries.find(e => e.id === currentEntryId);
    if (!entry) return;

    closeDetailModal();
    document.getElementById("modal-title").textContent = "编辑条目";
    document.getElementById("entry-id").value = entry.id;
    document.getElementById("entry-provider").value = entry.provider || "";
    document.getElementById("entry-category").value = entry.category || "Other";
    document.getElementById("entry-website").value = entry.website || "";
    document.getElementById("entry-api-url").value = entry.api_url || "";
    document.getElementById("entry-api-key").value = entry.api_key || "";
    document.getElementById("entry-username").value = entry.username || "";
    document.getElementById("entry-password").value = entry.password || "";
    document.getElementById("entry-notes").value = entry.notes || "";

    // 自定义字段
    const cfContainer = document.getElementById("custom-fields");
    cfContainer.innerHTML = "";
    for (const [k, v] of Object.entries(entry.custom_fields || {})) {
        addCustomField(k, v);
    }

    document.getElementById("entry-modal").classList.remove("hidden");
}

async function deleteCurrentEntry() {
    if (!confirm("确定要删除这条记录吗？此操作不可恢复。")) return;
    await api("DELETE", `/api/entries/${currentEntryId}`);
    closeDetailModal();
    showToast("已删除", "success");
    loadEntries();
}

// === 自定义字段 ===
function addCustomField(key = "", val = "") {
    const container = document.getElementById("custom-fields");
    const row = document.createElement("div");
    row.className = "custom-field-row";
    row.innerHTML = `
        <input type="text" class="cf-key" placeholder="字段名" value="${esc(key)}">
        <input type="text" class="cf-val" placeholder="值" value="${esc(val)}">
        <button type="button" class="btn-close" onclick="this.parentElement.remove()">✕</button>
    `;
    container.appendChild(row);
}

// === 导入功能 ===
function showImportModal() {
    resetImport();
    document.getElementById("import-modal").classList.remove("hidden");
}

function closeImportModal() {
    document.getElementById("import-modal").classList.add("hidden");
}

function resetImport() {
    document.getElementById("import-step1").classList.remove("hidden");
    document.getElementById("import-step2").classList.add("hidden");
    document.getElementById("import-file").value = "";
    importFile = null;
    importData = null;
}

function handleFileSelect(ev) {
    if (ev.target.files.length) handleFile(ev.target.files[0]);
}

async function handleFile(file) {
    importFile = file;
    const fd = new FormData();
    fd.append("file", file);

    const res = await api("POST", "/api/import/preview", fd);
    if (!res.ok) return showToast("解析失败: " + (await res.json()).error, "error");

    importData = await res.json();

    // 显示映射
    document.getElementById("import-total").textContent = importData.total;

    const mappingHtml = Object.entries(importData.mapping).map(([from, to]) => `
        <div class="mapping-row">
            <span class="mapping-from">${esc(from)}</span>
            <span class="mapping-arrow">→</span>
            <span class="mapping-to">${esc(to)}</span>
        </div>
    `).join("");

    const unmappedHtml = importData.unmapped_columns.map(col => `
        <div class="mapping-row">
            <span class="mapping-from">${esc(col)}</span>
            <span class="mapping-arrow">→</span>
            <span class="mapping-to unmapped">自定义字段</span>
        </div>
    `).join("");

    document.getElementById("import-mapping").innerHTML = mappingHtml + unmappedHtml;

    // 预览表格
    const previewRows = importData.preview.slice(0, 5);
    const allKeys = [...new Set(previewRows.flatMap(r => Object.keys(r)))];
    document.getElementById("import-preview").innerHTML = `
        <table class="preview-table">
            <tr>${allKeys.map(k => `<th>${esc(k)}</th>`).join("")}</tr>
            ${previewRows.map(r => `<tr>${allKeys.map(k => `<td>${esc(r[k] || "")}</td>`).join("")}</tr>`).join("")}
        </table>
    `;

    document.getElementById("import-step1").classList.add("hidden");
    document.getElementById("import-step2").classList.remove("hidden");
}

async function confirmImport() {
    if (!importFile) return;
    const fd = new FormData();
    fd.append("file", importFile);

    const res = await api("POST", "/api/import", fd);
    if (!res.ok) return showToast("导入失败: " + (await res.json()).error, "error");

    const data = await res.json();
    showToast(`成功导入 ${data.count} 条数据`, "success");
    closeImportModal();
    loadEntries();
}

// === 修改密码 ===
function showChangePassword() {
    document.getElementById("old-password").value = "";
    document.getElementById("new-password").value = "";
    document.getElementById("new-password-confirm").value = "";
    document.getElementById("password-error").classList.add("hidden");
    document.getElementById("password-modal").classList.remove("hidden");
}

function closePasswordModal() {
    document.getElementById("password-modal").classList.add("hidden");
}

async function changePassword() {
    const oldPw = document.getElementById("old-password").value;
    const newPw = document.getElementById("new-password").value;
    const newPw2 = document.getElementById("new-password-confirm").value;
    const errEl = document.getElementById("password-error");

    if (!oldPw) return showPasswordError("请输入当前密码");
    if (newPw.length < 4) return showPasswordError("新密码至少 4 位");
    if (newPw !== newPw2) return showPasswordError("两次输入的新密码不一致");

    const res = await api("POST", "/api/change-password", {
        old_password: oldPw,
        new_password: newPw,
    });

    if (!res.ok) return showPasswordError((await res.json()).error || "修改失败");

    showToast("密码修改成功", "success");
    closePasswordModal();
}

function showPasswordError(msg) {
    const el = document.getElementById("password-error");
    el.textContent = msg;
    el.classList.remove("hidden");
}

// === 导出 ===
async function exportData() {
    const res = await fetch("/api/export");
    if (!res.ok) return showToast("导出失败", "error");

    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `vault_backup_${new Date().toISOString().slice(0, 10)}.enc`;
    a.click();
    URL.revokeObjectURL(url);
    showToast("导出成功", "success");
}

// === 工具函数 ===
function copyText(text) {
    navigator.clipboard.writeText(text).then(() => showToast("已复制到剪贴板", "success"));
}

function showToast(msg, type = "") {
    const toast = document.getElementById("toast");
    toast.textContent = msg;
    toast.className = "toast " + type;
    toast.classList.remove("hidden");
    setTimeout(() => toast.classList.add("hidden"), 2500);
}

function mask(str) {
    if (!str) return "";
    if (str.length <= 8) return "****";
    return str.slice(0, 4) + "..." + str.slice(-4);
}

function esc(str) {
    const div = document.createElement("div");
    div.textContent = str || "";
    return div.innerHTML;
}

function debounce(fn, ms) {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}
