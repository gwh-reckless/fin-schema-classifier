/* 金融数据分级分类 - 前端逻辑 */

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const escapeHTML = (s) => String(s ?? "").replace(/[&<>"']/g,
  c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function toast(msg, type = "info") {
  const el = $("#toast");
  el.textContent = msg;
  el.className = "toast show" + (type === "error" ? " error" : "");
  setTimeout(() => { el.className = "toast"; }, 2000);
}

function securityBadge(level) {
  const labels = {
    1: "1级 公开",
    2: "2级 内部",
    3: "3级 秘密",
    4: "4级 机密",
  };
  return `<span class="sec-badge sec-${level}">${labels[level] || level}</span>`;
}

function pathChain(item) {
  return `
    <div class="path-chain">
      <span class="lv1">${escapeHTML(item["一级分类"])}</span>
      <span class="sep">›</span>
      <span class="lv2">${escapeHTML(item["二级分类"])}</span>
      <span class="sep">›</span>
      <span class="lv3">${escapeHTML(item["三级分类"])}</span>
      <span class="sep">›</span>
      <span class="lv4">${escapeHTML(item["四级分类"])}</span>
    </div>`;
}

function renderBreakdown(breakdown) {
  if (!breakdown || breakdown.length === 0) return "";
  const rows = breakdown.map(sd => {
    const scoreCell = (sd.full === null || sd.full === undefined)
      ? escapeHTML(String(sd.got))
      : `${sd.got} / ${sd.full}`;
    return `
      <tr>
        <td class="sig-name">${escapeHTML(sd.name)}</td>
        <td class="sig-score">${escapeHTML(scoreCell)}</td>
        <td class="sig-detail">${escapeHTML(sd.detail || "")}</td>
      </tr>`;
  }).join("");
  return `
    <div class="breakdown">
      <div class="title">📊 打分明细</div>
      <table>${rows}</table>
    </div>`;
}

function renderMatch(m, rank) {
  const item = m.item;
  const rankClass = rank === 1 ? "rank-1" : "";
  return `
    <div class="match-card ${rankClass}" data-rank="${rank}">
      <div class="hd" data-toggle="1">
        <span class="rank">${rank}</span>
        <span class="score">${m.score}</span>
        <span class="reason">${escapeHTML(m.match_type || "")}</span>
        ${securityBadge(item["最低安全级别"])}
        <span class="fold-hint">▼</span>
      </div>
      <div class="body">
        ${pathChain(item)}
        <div class="info-grid">
          <div class="k">说明</div>
          <div class="v">${escapeHTML(item["说明"])}</div>
        </div>
        ${renderBreakdown(m.breakdown)}
      </div>
    </div>`;
}

/* ==================== API Wrapper ==================== */

function waitForPywebview() {
  return new Promise(resolve => {
    if (window.pywebview && window.pywebview.api) {
      resolve(); return;
    }
    window.addEventListener("pywebviewready", () => resolve(), { once: true });
  });
}

async function api() {
  await waitForPywebview();
  return window.pywebview.api;
}

/* ==================== 业务逻辑 ==================== */

async function initScorers() {
  const a = await api();
  const scorers = await a.list_scorers();
  const current = await a.current_scorer();
  const sel = $("#scorer");
  sel.innerHTML = "";
  for (const s of scorers) {
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = `${s.name}` + (s.type === "config" ? " (json)" : "");
    opt.dataset.desc = s.description || "";
    opt.dataset.type = s.type;
    if (s.id === current) opt.selected = true;
    sel.appendChild(opt);
  }
  updateScorerHint();
}

function updateScorerHint() {
  const sel = $("#scorer");
  const opt = sel.options[sel.selectedIndex];
  if (!opt) return;
  const typeLabel = opt.dataset.type === "config" ? "[JSON 配置]" : "[内置预设]";
  $("#scorerHint").textContent = `${typeLabel} ${opt.dataset.desc || ""}`;
}

async function handleClassify() {
  const query = $("#query").value.trim();
  if (!query) {
    toast("请输入 表名.字段名", "error");
    return;
  }
  const topN = parseInt($("#topN").value) || 5;
  const btn = $("#btnClassify");
  btn.disabled = true;
  btn.textContent = "分类中…";

  try {
    const a = await api();

    // 切换 scorer
    const scorerId = $("#scorer").value;
    const r1 = await a.use_scorer(scorerId);
    if (!r1.ok) throw new Error(r1.error || "切换 scorer 失败");

    // 分类
    const r2 = await a.classify(query, topN);
    if (!r2.ok) throw new Error(r2.error || "分类失败");

    renderResults(r2);
  } catch (e) {
    toast(e.message || String(e), "error");
    console.error(e);
  } finally {
    btn.disabled = false;
    btn.textContent = "分类";
  }
}

function renderResults(r) {
  $("#resultsPanel").classList.remove("hidden");
  $("#resultsTitle").textContent = `匹配结果：${r.query}`;
  $("#resultsMeta").textContent = `使用 ${r.scorer} · 共 ${r.matches.length} 条`;
  const box = $("#results");
  if (r.matches.length === 0) {
    box.innerHTML = `<div class="search-empty">⚠ 未找到匹配的分类，请尝试更通用的字段名</div>`;
    return;
  }
  box.innerHTML = r.matches.map((m, i) => renderMatch(m, i + 1)).join("");
}

/* 折叠/展开 */
document.addEventListener("click", (e) => {
  const hd = e.target.closest(".match-card .hd");
  if (!hd) return;
  const card = hd.closest(".match-card");
  card.classList.toggle("collapsed");
  const hint = hd.querySelector(".fold-hint");
  if (hint) hint.textContent = card.classList.contains("collapsed") ? "▶" : "▼";
});

/* 搜索 */
let searchTimer = null;
function handleSearch() {
  const kw = $("#searchBox").value.trim();
  clearTimeout(searchTimer);
  if (!kw) {
    $("#searchResults").innerHTML = "";
    return;
  }
  searchTimer = setTimeout(async () => {
    try {
      const a = await api();
      const r = await a.search(kw, 50);
      if (!r.ok) throw new Error(r.error);
      renderSearchResults(r.results, kw);
    } catch (e) {
      toast(e.message, "error");
    }
  }, 250);
}

function renderSearchResults(items, kw) {
  const box = $("#searchResults");
  if (!items.length) {
    box.innerHTML = `<div class="search-empty">未找到包含 "${escapeHTML(kw)}" 的数据项</div>`;
    return;
  }
  const hl = (text) => {
    if (!kw) return escapeHTML(text);
    const re = new RegExp(kw.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "g");
    return escapeHTML(text).replace(new RegExp(kw, "g"), m => `<mark>${m}</mark>`);
  };
  box.innerHTML = items.map(item => `
    <div class="search-row">
      <div class="path">
        ${hl(item["一级分类"])} › ${hl(item["二级分类"])} ›
        ${hl(item["三级分类"])} › <strong>${hl(item["四级分类"])}</strong>
        ${securityBadge(item["最低安全级别"])}
      </div>
      <div class="desc">${hl(item["说明"])}</div>
    </div>
  `).join("");
}

/* ==================== 事件绑定 ==================== */

document.addEventListener("DOMContentLoaded", async () => {
  await initScorers();

  $("#scorer").addEventListener("change", updateScorerHint);
  $("#btnClassify").addEventListener("click", handleClassify);
  $("#query").addEventListener("keydown", (e) => {
    if (e.key === "Enter") handleClassify();
  });
  $("#searchBox").addEventListener("input", handleSearch);
});


/* ==================== Tab 切换 ==================== */

document.addEventListener("click", (e) => {
  const tab = e.target.closest(".tab");
  if (!tab) return;
  const name = tab.dataset.tab;
  $$(".tab").forEach(t => t.classList.toggle("active", t === tab));
  $$(".tab-panel").forEach(p => p.classList.toggle("active", p.dataset.tab === name));
});

/* ==================== 批量导入 ==================== */

let batchState = {
  path: "",
  sheet: "",
  headers: [],
  preview: [],
  totalRows: 0,
  polling: null,
};

async function pickExcel() {
  const a = await api();
  const r = await a.pick_excel();
  if (r.cancelled) return;
  if (!r.ok) { toast(r.error || "选择失败", "error"); return; }
  await loadExcel(r.path);
}

async function loadExcel(path) {
  try {
    const a = await api();
    const r = await a.preview_excel(path, 5);
    if (!r.ok) { toast(r.error || "读取失败", "error"); return; }

    batchState.path = r.path;
    batchState.sheet = r.active_sheet;
    batchState.headers = r.headers;
    batchState.preview = r.preview;
    batchState.totalRows = r.total_rows;

    $("#excelPath").value = r.path;
    $("#previewMeta").textContent =
      `工作表: ${r.active_sheet} · ${r.total_rows} 行数据 · ${r.headers.length} 列`;

    renderColumnSelects(r.headers);
    renderPreview(r.headers, r.preview);
    await initBatchScorer();

    $("#mappingPanel").classList.remove("hidden");
    $("#progressPanel").classList.add("hidden");
  } catch (e) {
    toast(e.message || String(e), "error");
  }
}

function renderColumnSelects(headers) {
  const mkOptions = () => headers
    .map((h, i) => `<option value="${i}">${escapeHTML(h)}</option>`).join("");

  const tableCol = $("#tableCol");
  const fieldCol = $("#fieldCol");
  tableCol.innerHTML = mkOptions();
  fieldCol.innerHTML = mkOptions();

  // 智能猜测
  const tGuess = guessColumn(headers, ["表名", "表", "table", "TABLE_NAME"]);
  const fGuess = guessColumn(headers, ["字段", "字段名", "列", "field", "COLUMN_NAME"]);
  if (tGuess >= 0) tableCol.value = tGuess;
  if (fGuess >= 0) fieldCol.value = fGuess;
  if (tGuess === fGuess && fGuess >= 0 && headers.length > 1) {
    // 若猜到同一列，让字段列避开表名列
    fieldCol.value = (fGuess + 1) % headers.length;
  }

  tableCol.addEventListener("change", updatePreviewHighlight);
  fieldCol.addEventListener("change", updatePreviewHighlight);
  updatePreviewHighlight();
}

function guessColumn(headers, candidates) {
  for (let i = 0; i < headers.length; i++) {
    const h = String(headers[i]).toLowerCase();
    for (const c of candidates) {
      if (h === c.toLowerCase() || h.includes(c.toLowerCase())) return i;
    }
  }
  return -1;
}

function renderPreview(headers, rows) {
  const t = $("#previewTable");
  const thead = `<tr>${headers.map((h, i) =>
    `<th data-col="${i}">${escapeHTML(h)}</th>`).join("")}</tr>`;
  const tbody = rows.map(r =>
    `<tr>${r.map(c => `<td title="${escapeHTML(c)}">${escapeHTML(c)}</td>`).join("")}</tr>`
  ).join("");
  t.innerHTML = thead + tbody;
}

function updatePreviewHighlight() {
  const tIdx = parseInt($("#tableCol").value);
  const fIdx = parseInt($("#fieldCol").value);
  $$("#previewTable th").forEach((th, i) => {
    th.classList.remove("col-table", "col-field");
    if (i === tIdx) th.classList.add("col-table");
    if (i === fIdx) th.classList.add("col-field");
  });
}

async function initBatchScorer() {
  const a = await api();
  const scorers = await a.list_scorers();
  const current = $("#scorer").value;
  const sel = $("#batchScorer");
  sel.innerHTML = "";
  for (const s of scorers) {
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = `${s.name}` + (s.type === "config" ? " (json)" : "");
    if (s.id === current) opt.selected = true;
    sel.appendChild(opt);
  }
}

async function startBatch() {
  const tIdx = parseInt($("#tableCol").value);
  const fIdx = parseInt($("#fieldCol").value);
  if (tIdx === fIdx) {
    toast("表名列和字段列不能相同", "error");
    return;
  }
  const scorerId = $("#batchScorer").value;

  try {
    const a = await api();
    const r = await a.start_batch(
      batchState.path, batchState.sheet, tIdx, fIdx, scorerId
    );
    if (!r.ok) { toast(r.error || "启动失败", "error"); return; }

    $("#progressPanel").classList.remove("hidden");
    $("#reviewPanel").classList.add("hidden");
    $("#btnStartBatch").disabled = true;
    $("#btnCancelBatch").classList.remove("hidden");

    // 轮询进度
    pollBatch();
  } catch (e) {
    toast(e.message || String(e), "error");
  }
}

async function pollBatch() {
  if (batchState.polling) clearInterval(batchState.polling);
  batchState.polling = setInterval(async () => {
    try {
      const a = await api();
      const s = await a.batch_status();
      updateProgress(s);
      if (!s.running) {
        clearInterval(batchState.polling);
        batchState.polling = null;
        $("#btnStartBatch").disabled = false;
        $("#btnCancelBatch").classList.add("hidden");
        if (s.error) {
          toast("批量处理出错", "error");
          $("#progressText").textContent = "错误: " + s.error;
        } else if (s.has_results) {
          toast(`处理完成，共 ${s.done} 条`);
          await loadReview();
        }
      }
    } catch (e) {
      console.error(e);
    }
  }, 300);
}

function updateProgress(s) {
  const pct = s.total > 0 ? Math.round((s.done / s.total) * 100) : 0;
  $("#progressBar").style.width = pct + "%";
  $("#progressMeta").textContent = `${s.done} / ${s.total}`;
  if (s.running) {
    $("#progressText").textContent =
      `正在处理: ${s.current || "…"}`;
  } else if (s.cancelled) {
    $("#progressText").textContent = "已取消";
  } else if (s.has_results) {
    $("#progressText").textContent = `✓ 已完成 ${s.done} 条记录的分类`;
  }
}

async function cancelBatch() {
  const a = await api();
  await a.cancel_batch();
  toast("正在取消…");
}

async function exportBatch() {
  try {
    const a = await api();
    const defaultName = batchState.path
      ? batchState.path.replace(/\\/g, "/").split("/").pop().replace(/\.(xlsx|xls)$/i, "") + "_分类结果.xlsx"
      : "分类结果.xlsx";
    const r = await a.export_batch(defaultName);
    if (r.cancelled) return;
    if (!r.ok) { toast(r.error || "导出失败", "error"); return; }
    toast(`已导出 ${r.rows} 行到: ${r.path}`);
    $("#exportHint").textContent = `✓ 已保存到 ${r.path}`;
  } catch (e) {
    toast(e.message || String(e), "error");
  }
}

/* ==================== 事件绑定（增量） ==================== */

document.addEventListener("DOMContentLoaded", () => {
  $("#btnPickExcel")?.addEventListener("click", pickExcel);
  $("#btnStartBatch")?.addEventListener("click", startBatch);
  $("#btnCancelBatch")?.addEventListener("click", cancelBatch);
  $("#btnExport")?.addEventListener("click", exportBatch);
  $("#btnAbout")?.addEventListener("click", () => {
    $("#aboutModal").classList.remove("hidden");
  });
});


/* ==================== 人工复核 ==================== */

let reviewState = {
  rows: [],          // 所有行的最新数据
  filterText: "",
  onlyUnconfirmed: false,
  pickerRowIdx: -1,  // 正在操作的行
  pickerTimer: null,
};

async function loadReview() {
  const a = await api();
  // 一次拉全部（数据量一般不大；如果超大可以改分页）
  const r = await a.get_review_rows(0, 100000);
  if (!r.ok) { toast(r.error || "加载复核数据失败", "error"); return; }

  reviewState.rows = r.rows;
  $("#reviewPanel").classList.remove("hidden");
  updateReviewMeta();
  renderReviewList();
}

function updateReviewMeta() {
  const total = reviewState.rows.length;
  const confirmed = reviewState.rows.filter(isConfirmed).length;
  $("#reviewMeta").textContent = `共 ${total} 条 · 已确认 ${confirmed} 条`;
}

function isConfirmed(row) {
  return row.manual_item || (row.selected_idx >= 0 && row.candidates.length > 0);
}

function pathShort(item) {
  if (!item) return "";
  return `${item["一级分类"]} › ${item["二级分类"]} › ${item["三级分类"]} › ${item["四级分类"]}`;
}

function filteredRows() {
  const kw = reviewState.filterText.trim().toLowerCase();
  const onlyU = reviewState.onlyUnconfirmed;
  return reviewState.rows.filter(r => {
    if (onlyU && isConfirmed(r)) return false;
    if (!kw) return true;
    const inQuery = r.query.toLowerCase().includes(kw);
    const selected = currentSelection(r);
    const inPath = selected ? pathShort(selected.item).toLowerCase().includes(kw) : false;
    return inQuery || inPath;
  });
}

function currentSelection(row) {
  if (row.manual_item) {
    return { item: row.manual_item, score: "", match_type: "手动指定", source: "manual" };
  }
  if (row.selected_idx >= 0 && row.candidates.length > 0) {
    const c = row.candidates[row.selected_idx];
    return { item: c.item, score: c.score, match_type: c.match_type,
             source: `候选#${row.selected_idx + 1}` };
  }
  return null;
}

function renderReviewList() {
  const rows = filteredRows();
  const box = $("#reviewList");
  if (rows.length === 0) {
    box.innerHTML = `<div class="review-empty">没有匹配的行</div>`;
    return;
  }
  box.innerHTML = rows.map(r => renderReviewRow(r)).join("");
}

function renderReviewRow(r) {
  const sel = currentSelection(r);
  let selHTML;
  let selClass = "";
  if (sel) {
    if (sel.source === "manual") selClass = "manual-mark";
    selHTML = `<span class="selected-path">${escapeHTML(pathShort(sel.item))}</span>
               ${securityBadge(sel.item["最低安全级别"])}`;
  } else {
    selClass = "no-mark";
    selHTML = `<span>${r.status || "未确认"}</span>`;
  }
  const rowClass = r.manual_item ? "has-manual"
                  : (r.candidates.length === 0 ? "no-match" : "");
  return `
    <div class="review-row ${rowClass}" data-row="${r.row_idx}">
      <div class="row-hd" data-toggle-row="1">
        <span class="row-num">#${r.row_idx + 1}</span>
        <span class="row-query">
          ${r.table ? `<span class="q-table">${escapeHTML(r.table)}</span><span class="q-dot">.</span>` : ""}
          <span class="q-field">${escapeHTML(r.field || "(空)")}</span>
        </span>
        <span class="row-selected ${selClass}">${selHTML}</span>
        <span class="fold-hint">▼</span>
      </div>
      <div class="row-body">
        ${r.manual_item ? renderManualBox(r) : ""}
        ${renderCandidates(r)}
        <div class="review-actions">
          <button class="btn-secondary small" data-action="manual" data-row="${r.row_idx}">手动检索分类…</button>
          <span class="spacer"></span>
          ${r.manual_item ? '' : `
            <button class="btn-secondary small" data-action="none" data-row="${r.row_idx}">
              ${r.selected_idx === -1 && !r.manual_item ? "✓ 不采用任何" : "不采用任何"}
            </button>
          `}
        </div>
      </div>
    </div>
  `;
}

function renderManualBox(r) {
  const item = r.manual_item;
  return `
    <div class="manual-box">
      <div class="ml">
        <span class="ml-tag">手动指定</span>
        ${escapeHTML(pathShort(item))}
        ${securityBadge(item["最低安全级别"])}
      </div>
      <button class="btn-secondary small" data-action="clear-manual" data-row="${r.row_idx}">
        清除
      </button>
    </div>
  `;
}

function renderCandidates(r) {
  if (r.candidates.length === 0) {
    return `<div class="cand none-option">无候选 (${escapeHTML(r.status || "")})</div>`;
  }
  return `
    <div class="candidates">
      ${r.candidates.map((c, i) => `
        <div class="cand ${!r.manual_item && r.selected_idx === i ? 'selected' : ''}"
             data-action="pick" data-row="${r.row_idx}" data-idx="${i}">
          <div class="cand-radio"></div>
          <div class="cand-body">
            <div class="cand-head">
              <span class="cand-score">${c.score}</span>
              ${securityBadge(c.item["最低安全级别"])}
              <span class="cand-reason">${escapeHTML(c.match_type || "")}</span>
            </div>
            <div>${escapeHTML(pathShort(c.item))}</div>
            <div class="cand-desc">${escapeHTML(c.item["说明"] || "")}</div>
          </div>
        </div>
      `).join("")}
    </div>
  `;
}

/* 事件：折叠/展开、选择、手动、清除 */
document.addEventListener("click", async (e) => {
  const reviewRow = e.target.closest(".review-row");
  if (!reviewRow) return;

  // 折叠/展开
  const hd = e.target.closest(".row-hd");
  if (hd && !e.target.closest("button")) {
    reviewRow.classList.toggle("expanded");
    const hint = hd.querySelector(".fold-hint");
    if (hint) hint.textContent = reviewRow.classList.contains("expanded") ? "▲" : "▼";
    return;
  }

  // 按钮操作
  const actBtn = e.target.closest("[data-action]");
  if (!actBtn) return;
  const action = actBtn.dataset.action;
  const rowIdx = parseInt(actBtn.dataset.row);
  const row = reviewState.rows.find(r => r.row_idx === rowIdx);
  if (!row) return;

  const a = await api();

  if (action === "pick") {
    const idx = parseInt(actBtn.dataset.idx);
    await a.set_selected(rowIdx, idx);
    row.selected_idx = idx;
    row.manual_item = null;
    rerenderRow(row);
  } else if (action === "none") {
    await a.set_selected(rowIdx, -1);
    row.selected_idx = -1;
    row.manual_item = null;
    rerenderRow(row);
  } else if (action === "clear-manual") {
    await a.set_manual_item(rowIdx, null);
    row.manual_item = null;
    row.selected_idx = row.candidates.length > 0 ? 0 : -1;
    rerenderRow(row);
  } else if (action === "manual") {
    openPicker(rowIdx);
  }
});

function rerenderRow(row) {
  const old = document.querySelector(`.review-row[data-row="${row.row_idx}"]`);
  if (!old) return;
  const wasExpanded = old.classList.contains("expanded");
  const tmp = document.createElement("div");
  tmp.innerHTML = renderReviewRow(row);
  const fresh = tmp.firstElementChild;
  if (wasExpanded) fresh.classList.add("expanded");
  old.replaceWith(fresh);
  updateReviewMeta();
}

/* 筛选 */
$("#reviewFilter")?.addEventListener("input", (e) => {
  reviewState.filterText = e.target.value;
  renderReviewList();
});
$("#filterUnconfirmed")?.addEventListener("change", (e) => {
  reviewState.onlyUnconfirmed = e.target.checked;
  renderReviewList();
});

/* ==================== 手动检索 Picker ==================== */

function openPicker(rowIdx) {
  reviewState.pickerRowIdx = rowIdx;
  const row = reviewState.rows.find(r => r.row_idx === rowIdx);
  $("#pickerTarget").textContent = row ? row.query : "";
  $("#pickerSearch").value = "";
  $("#pickerResults").innerHTML = "";
  $("#pickerModal").classList.remove("hidden");
  setTimeout(() => $("#pickerSearch").focus(), 50);
}

function closePicker() {
  $("#pickerModal").classList.add("hidden");
  reviewState.pickerRowIdx = -1;
}

document.addEventListener("click", (e) => {
  if (e.target.closest("[data-close]") ||
      e.target.classList.contains("modal-backdrop")) {
    closePicker();
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("#pickerModal").classList.contains("hidden")) {
    closePicker();
  }
});

$("#pickerSearch")?.addEventListener("input", async (e) => {
  const kw = e.target.value.trim();
  clearTimeout(reviewState.pickerTimer);
  if (!kw) {
    $("#pickerResults").innerHTML = "";
    return;
  }
  reviewState.pickerTimer = setTimeout(async () => {
    const a = await api();
    const r = await a.search(kw, 50);
    if (!r.ok) return;
    renderPickerResults(r.results);
  }, 200);
});

function renderPickerResults(items) {
  const box = $("#pickerResults");
  if (!items.length) {
    box.innerHTML = `<div class="search-empty">无结果</div>`;
    return;
  }
  box.innerHTML = items.map((item, i) => `
    <div class="picker-row" data-pick="${i}">
      <div class="path">
        ${escapeHTML(item["一级分类"])} › ${escapeHTML(item["二级分类"])} ›
        ${escapeHTML(item["三级分类"])} ›
        <strong>${escapeHTML(item["四级分类"])}</strong>
        ${securityBadge(item["最低安全级别"])}
      </div>
      <div class="desc">${escapeHTML(item["说明"])}</div>
    </div>
  `).join("");
  box._items = items;
}

$("#pickerResults")?.addEventListener("click", async (e) => {
  const pr = e.target.closest(".picker-row");
  if (!pr) return;
  const idx = parseInt(pr.dataset.pick);
  const items = $("#pickerResults")._items || [];
  const item = items[idx];
  if (!item) return;

  const rowIdx = reviewState.pickerRowIdx;
  const a = await api();
  await a.set_manual_item(rowIdx, item);
  const row = reviewState.rows.find(r => r.row_idx === rowIdx);
  if (row) {
    row.manual_item = item;
    row.selected_idx = -1;
    rerenderRow(row);
  }
  closePicker();
  toast("已手动指定");
});
