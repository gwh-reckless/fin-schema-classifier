#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
根据指定 JSON 文件生成离线单文件的 viewer.html 查看器。

用法:
    python generate_viewer.py level.json
    python generate_viewer.py level_with_expand.json -o viewer_expand.html
    python generate_viewer.py -i level.json -o viewer.html --title "自定义标题"

输入 JSON 预期结构 (与 level.json 兼容):
{
  "title":  "...",
  "source": "...",
  "data": [
    {
      "一级分类": "...",
      "二级分类": "...",
      "三级分类": "...",
      "备注":     "(可选)",
      "数据项": [
        {
          "名称": "...",
          "说明": "...",
          "最低安全级别": 1~4,
          "扩写": "(可选, 存在时会作为可折叠项显示)"
        }
      ]
    }
  ]
}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


# ---------- HTML 模板 ----------
# 说明: 数据通过占位符 __LEVEL_DATA_PLACEHOLDER__ 注入。
# 这里保留与原 viewer.html 基本一致的交互, 并额外支持 "扩写" 字段 (若存在则折叠显示)。

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>__PAGE_TITLE__</title>
<style>
  :root {
    --bg: #f5f6f8;
    --panel: #ffffff;
    --border: #e1e4e8;
    --text: #24292e;
    --muted: #6a737d;
    --accent: #0366d6;
    --accent-soft: #e8f0fe;
    --hl: #fff3bf;
    --l1: #2b9348;
    --l2: #80b918;
    --l3: #f48c06;
    --l4: #d00000;
    --row-alt: #fafbfc;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
                 "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
    font-size: 14px;
    line-height: 1.55;
  }
  header {
    background: linear-gradient(135deg, #1e3a8a 0%, #0366d6 100%);
    color: #fff;
    padding: 16px 24px;
  }
  header h1 { margin: 0 0 4px 0; font-size: 18px; font-weight: 600; }
  header .sub { font-size: 12px; opacity: 0.85; }
  main { max-width: 1440px; margin: 0 auto; padding: 16px; }
  .panel {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 6px;
    margin-bottom: 12px;
  }
  .filters { padding: 14px 16px; }
  .filters-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 10px 14px;
  }
  .field { display: flex; flex-direction: column; }
  .field label { font-size: 12px; color: var(--muted); margin-bottom: 4px; font-weight: 500; }
  .field select, .field input[type="text"] {
    height: 32px;
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 0 8px;
    font-size: 13px;
    background: #fff;
    color: var(--text);
    outline: none;
    transition: border-color 0.15s, box-shadow 0.15s;
  }
  .field select:focus, .field input[type="text"]:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 2px var(--accent-soft);
  }
  .row {
    display: flex; flex-wrap: wrap; align-items: center;
    gap: 14px; margin-top: 12px; padding-top: 12px;
    border-top: 1px dashed var(--border);
  }
  .chips { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .chips .chip-label { font-size: 12px; color: var(--muted); }
  .chip {
    display: inline-flex; align-items: center; gap: 4px;
    padding: 4px 10px;
    border: 1px solid var(--border);
    border-radius: 16px;
    font-size: 12px;
    cursor: pointer;
    user-select: none;
    background: #fff;
    transition: all 0.15s;
  }
  .chip input { display: none; }
  .chip.active { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
  .chip .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; }
  .chip[data-level="1"] .dot { background: var(--l1); }
  .chip[data-level="2"] .dot { background: var(--l2); }
  .chip[data-level="3"] .dot { background: var(--l3); }
  .chip[data-level="4"] .dot { background: var(--l4); }

  button {
    height: 30px; padding: 0 14px;
    border: 1px solid var(--border);
    background: #fff; border-radius: 4px;
    cursor: pointer; font-size: 13px;
    color: var(--text); transition: all 0.15s;
  }
  button:hover { border-color: var(--accent); color: var(--accent); }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
  button.primary:hover { background: #0256b8; color: #fff; }

  .stats {
    padding: 10px 16px; font-size: 12px; color: var(--muted);
    display: flex; gap: 18px; flex-wrap: wrap; align-items: center;
  }
  .stats b { color: var(--text); font-weight: 600; }
  .stat-level { display: inline-flex; align-items: center; gap: 4px; }
  .stat-level .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }

  .results-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  thead th {
    position: sticky; top: 0;
    background: #f6f8fa; font-weight: 600; text-align: left;
    padding: 10px 12px; border-bottom: 1px solid var(--border);
    white-space: nowrap; z-index: 1;
  }
  tbody td { padding: 10px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
  tbody tr:nth-child(even) td { background: var(--row-alt); }
  tbody tr:hover td { background: var(--accent-soft); }
  td.col-l1, td.col-l2, td.col-l3 { white-space: nowrap; color: var(--muted); }
  td.col-name { font-weight: 600; min-width: 140px; }
  td.col-desc { color: #444; }
  td.col-level { text-align: center; white-space: nowrap; }
  .level-badge {
    display: inline-block; min-width: 22px; padding: 2px 8px;
    border-radius: 10px; color: #fff; font-size: 12px; font-weight: 600;
  }
  .level-badge[data-level="1"] { background: var(--l1); }
  .level-badge[data-level="2"] { background: var(--l2); }
  .level-badge[data-level="3"] { background: var(--l3); }
  .level-badge[data-level="4"] { background: var(--l4); }

  mark { background: var(--hl); color: inherit; padding: 0 2px; border-radius: 2px; }
  .empty { padding: 40px 20px; text-align: center; color: var(--muted); font-size: 13px; }
  .note { font-size: 12px; color: var(--muted); padding: 0 16px 12px; }
  footer { text-align: center; padding: 16px; color: var(--muted); font-size: 12px; }

  details.remark, details.expand {
    margin-top: 4px; font-size: 12px; color: var(--muted);
  }
  details.remark summary, details.expand summary { cursor: pointer; }
  details.expand { color: #555; }
  details.expand[open] > div { margin-top: 4px; line-height: 1.6; }

  /* --- 编辑相关 --- */
  .editable {
    outline: none;
    padding: 1px 3px;
    border-radius: 2px;
    min-height: 1em;
    cursor: text;
    transition: background 0.1s;
  }
  .editable:hover { background: #fffbe8; }
  .editable:focus { background: #fff3bf; box-shadow: 0 0 0 2px var(--accent-soft); }
  .editable:empty::before {
    content: attr(data-placeholder);
    color: #c6c6c6;
    pointer-events: none;
  }
  .level-badge { cursor: pointer; user-select: none; }
  .level-badge:hover { opacity: 0.85; }
  .level-badge[title]::after { content: ''; }
  td.col-ops { width: 36px; text-align: center; white-space: nowrap; }
  .btn-del {
    background: none;
    border: 1px solid transparent;
    color: var(--l4);
    padding: 0 6px;
    height: 22px;
    border-radius: 3px;
    cursor: pointer;
    font-size: 14px;
    line-height: 1;
  }
  .btn-del:hover { background: #fff5f5; border-color: #f5c2c7; }
  .dirty-flag {
    display: none;
    margin-left: 8px;
    padding: 2px 8px;
    background: #ffecb3;
    color: #7a5300;
    border-radius: 10px;
    font-size: 11px;
    font-weight: 600;
  }
  body.dirty .dirty-flag { display: inline-block; }
  body.dirty #btn-export-json {
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
  }
</style>
</head>
<body>
<header>
  <h1 id="title">__PAGE_TITLE__</h1>
  <div class="sub">
    <span id="subtitle">加载中…</span>
    <span class="dirty-flag" id="dirty-flag">未保存的修改</span>
  </div>
</header>
<main>
  <div class="panel filters">
    <div class="filters-grid">
      <div class="field">
        <label>一级分类</label>
        <select id="f-l1"><option value="">全部</option></select>
      </div>
      <div class="field">
        <label>二级分类</label>
        <select id="f-l2"><option value="">全部</option></select>
      </div>
      <div class="field">
        <label>三级分类</label>
        <select id="f-l3"><option value="">全部</option></select>
      </div>
      <div class="field">
        <label>数据项名称（四级）</label>
        <input id="f-name" type="text" placeholder="按名称关键字过滤…">
      </div>
      <div class="field" style="grid-column: span 2;">
        <label>全文搜索（名称 + 说明 + 扩写 + 所有分类 + 备注）</label>
        <input id="f-all" type="text" placeholder="输入任意关键字，多词空格分隔（AND）">
      </div>
    </div>
    <div class="row">
      <div class="chips">
        <span class="chip-label">最低安全级别：</span>
        <label class="chip" data-level="1"><input type="checkbox" value="1"><span class="dot"></span>1 级</label>
        <label class="chip" data-level="2"><input type="checkbox" value="2"><span class="dot"></span>2 级</label>
        <label class="chip" data-level="3"><input type="checkbox" value="3"><span class="dot"></span>3 级</label>
        <label class="chip" data-level="4"><input type="checkbox" value="4"><span class="dot"></span>4 级</label>
      </div>
      <div style="flex: 1"></div>
      <button id="btn-reset">重置筛选</button>
      <button id="btn-export">导出筛选结果 (CSV)</button>
      <button id="btn-export-json" title="导出完整数据为 JSON（可直接替换原 level.json）">导出 JSON</button>
      <label class="file-load" style="display:inline-block;">
        <input id="file-input" type="file" accept="application/json" style="display:none">
        <button type="button" id="btn-load">加载其他 JSON</button>
      </label>
    </div>
  </div>

  <div class="panel">
    <div class="stats" id="stats"></div>
    <div class="results-wrap">
      <table id="results">
        <thead>
          <tr>
            <th>一级分类</th>
            <th>二级分类</th>
            <th>三级分类</th>
            <th>数据项名称</th>
            <th>说明</th>
            <th>最低安全级别</th>
            <th></th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
      <div class="empty" id="empty" style="display:none;">没有匹配的数据项</div>
    </div>
    <div class="note">提示：<b>单击名称 / 说明 / 扩写可直接编辑</b>；单击级别徽章可循环切换 1→2→3→4（Shift+点击反向）；右侧 ✕ 可删除该行；改完点「导出 JSON」下载。</div>
  </div>
</main>
<footer>离线单文件查看器 · 无需网络 · 由 generate_viewer.py 生成</footer>

<!-- 内嵌 JSON 数据，确保完全离线可用 -->
<script id="level-data" type="application/json">
__LEVEL_DATA_PLACEHOLDER__
</script>
<script>
(function () {
  'use strict';

  var dataset = null;
  var flatItems = [];

  function $(id) { return document.getElementById(id); }

  function loadEmbedded() {
    try {
      var raw = document.getElementById('level-data').textContent.trim();
      if (!raw) return null;
      return JSON.parse(raw);
    } catch (e) {
      console.error('解析内嵌 JSON 失败：', e);
      return null;
    }
  }

  function flatten(ds) {
    var out = [];
    (ds.data || []).forEach(function (group, gi) {
      var l1 = group['一级分类'] || '';
      var l2 = group['二级分类'] || '';
      var l3 = group['三级分类'] || '';
      var remark = group['备注'] || '';
      (group['数据项'] || []).forEach(function (item, ii) {
        out.push({
          l1: l1, l2: l2, l3: l3,
          name:   item['名称']       || '',
          desc:   item['说明']       || '',
          level:  item['最低安全级别'],
          expand: item['扩写']       || '',
          remark: remark,
          _hasExpand: Object.prototype.hasOwnProperty.call(item, '扩写'),
          _gi: gi, _ii: ii,
          _ref: item
        });
      });
    });
    return out;
  }

  function uniq(arr) {
    var seen = Object.create(null), out = [];
    for (var i = 0; i < arr.length; i++) {
      if (arr[i] && !seen[arr[i]]) { seen[arr[i]] = true; out.push(arr[i]); }
    }
    return out;
  }

  function populateSelect(sel, values) {
    var cur = sel.value;
    sel.innerHTML = '<option value="">全部</option>';
    values.forEach(function (v) {
      var opt = document.createElement('option');
      opt.value = v; opt.textContent = v;
      sel.appendChild(opt);
    });
    if (values.indexOf(cur) >= 0) sel.value = cur;
  }

  function escapeHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }

  function highlight(text, terms) {
    var s = escapeHtml(text || '');
    if (!terms || !terms.length) return s;
    var escaped = terms
      .filter(Boolean)
      .map(function (t) { return t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); })
      .filter(function (t) { return t.length; });
    if (!escaped.length) return s;
    var re = new RegExp('(' + escaped.join('|') + ')', 'gi');
    return s.replace(re, '<mark>$1</mark>');
  }

  function buildFilters() {
    var l1s = uniq(flatItems.map(function (x) { return x.l1; })).sort();
    populateSelect($('f-l1'), l1s);
    refreshDependentFilters();
  }

  function refreshDependentFilters() {
    var l1 = $('f-l1').value;
    var l2 = $('f-l2').value;
    var pool2 = flatItems.filter(function (x) { return !l1 || x.l1 === l1; });
    populateSelect($('f-l2'), uniq(pool2.map(function (x) { return x.l2; })).sort());
    if ($('f-l2').value !== l2) l2 = $('f-l2').value;
    var pool3 = pool2.filter(function (x) { return !l2 || x.l2 === l2; });
    populateSelect($('f-l3'), uniq(pool3.map(function (x) { return x.l3; })).sort());
  }

  function getSelectedLevels() {
    var boxes = document.querySelectorAll('.chips .chip input');
    var out = [];
    boxes.forEach(function (b) { if (b.checked) out.push(Number(b.value)); });
    return out;
  }

  function tokenize(s) { return (s || '').trim().split(/\s+/).filter(Boolean); }

  function applyFilters() {
    var l1 = $('f-l1').value;
    var l2 = $('f-l2').value;
    var l3 = $('f-l3').value;
    var nameQ = $('f-name').value.trim().toLowerCase();
    var allQ  = $('f-all').value.trim().toLowerCase();
    var levels = getSelectedLevels();
    var nameTerms = tokenize(nameQ);
    var allTerms  = tokenize(allQ);

    var rows = flatItems.filter(function (x) {
      if (l1 && x.l1 !== l1) return false;
      if (l2 && x.l2 !== l2) return false;
      if (l3 && x.l3 !== l3) return false;
      if (levels.length && levels.indexOf(Number(x.level)) < 0) return false;
      if (nameTerms.length) {
        var n = x.name.toLowerCase();
        for (var i = 0; i < nameTerms.length; i++) {
          if (n.indexOf(nameTerms[i]) < 0) return false;
        }
      }
      if (allTerms.length) {
        var hay = (x.l1 + ' ' + x.l2 + ' ' + x.l3 + ' ' + x.name + ' ' +
                   x.desc + ' ' + (x.expand || '') + ' ' + (x.remark || '')).toLowerCase();
        for (var j = 0; j < allTerms.length; j++) {
          if (hay.indexOf(allTerms[j]) < 0) return false;
        }
      }
      return true;
    });

    render(rows, { nameTerms: nameTerms, allTerms: allTerms });
    renderStats(rows);
    window._filteredRows = rows;
  }

  function render(rows, ctx) {
    var tbody = document.querySelector('#results tbody');
    tbody.innerHTML = '';
    if (!rows.length) { $('empty').style.display = 'block'; return; }
    $('empty').style.display = 'none';
    var allTerms  = (ctx.allTerms  || []).slice();
    var nameTerms = (ctx.nameTerms || []);
    var nameHighlightTerms = uniq(allTerms.concat(nameTerms));

    var frag = document.createDocumentFragment();
    rows.forEach(function (r) {
      var tr = document.createElement('tr');
      tr.dataset.gi = r._gi;
      tr.dataset.ii = r._ii;
      var expandHtml = r._hasExpand
        ? '<details class="expand" open><summary>扩写说明</summary>' +
            '<div class="editable field-expand" contenteditable="true" data-placeholder="(空)">' +
              highlight(r.expand, allTerms) +
            '</div></details>'
        : '<details class="expand"><summary>扩写说明（点此添加）</summary>' +
            '<div class="editable field-expand" contenteditable="true" data-placeholder="点击输入扩写内容"></div>' +
          '</details>';
      var remarkHtml = r.remark
        ? '<details class="remark"><summary>备注</summary>' +
            escapeHtml(r.remark) + '</details>'
        : '';
      tr.innerHTML =
        '<td class="col-l1">' + highlight(r.l1, allTerms) + '</td>' +
        '<td class="col-l2">' + highlight(r.l2, allTerms) + '</td>' +
        '<td class="col-l3">' + highlight(r.l3, allTerms) + '</td>' +
        '<td class="col-name">' +
          '<div class="editable field-name" contenteditable="true" data-placeholder="数据项名称">' +
            highlight(r.name, nameHighlightTerms) +
          '</div>' +
          expandHtml + remarkHtml +
        '</td>' +
        '<td class="col-desc">' +
          '<div class="editable field-desc" contenteditable="true" data-placeholder="说明">' +
            highlight(r.desc, allTerms) +
          '</div>' +
        '</td>' +
        '<td class="col-level">' +
          '<span class="level-badge field-level" data-level="' + escapeHtml(r.level) +
            '" title="单击循环 1→2→3→4；Shift+单击反向">' +
            escapeHtml(r.level) + '</span>' +
        '</td>' +
        '<td class="col-ops"><button type="button" class="btn-del" title="删除该行">✕</button></td>';

      frag.appendChild(tr);
    });
    tbody.appendChild(frag);
  }

  function renderStats(rows) {
    var total = flatItems.length;
    var counts = { 1: 0, 2: 0, 3: 0, 4: 0 };
    rows.forEach(function (r) { counts[r.level] = (counts[r.level] || 0) + 1; });
    $('stats').innerHTML =
      '共 <b>' + rows.length + '</b> 条 / 总计 <b>' + total + '</b> 条' +
      '<span class="stat-level"><span class="dot" style="background:var(--l1)"></span>1级：<b>' + counts[1] + '</b></span>' +
      '<span class="stat-level"><span class="dot" style="background:var(--l2)"></span>2级：<b>' + counts[2] + '</b></span>' +
      '<span class="stat-level"><span class="dot" style="background:var(--l3)"></span>3级：<b>' + counts[3] + '</b></span>' +
      '<span class="stat-level"><span class="dot" style="background:var(--l4)"></span>4级：<b>' + counts[4] + '</b></span>';
  }

  function copyText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text);
      } else {
        var ta = document.createElement('textarea');
        ta.value = text; document.body.appendChild(ta);
        ta.select(); document.execCommand('copy');
        document.body.removeChild(ta);
      }
    } catch (e) { /* ignore */ }
  }

  function flash(el) {
    var old = el.style.background;
    el.style.transition = 'background 0.3s';
    el.style.background = '#d4edda';
    setTimeout(function () { el.style.background = old || ''; }, 600);
  }

  function exportCSV(rows) {
    if (!rows || !rows.length) { alert('没有可导出的数据'); return; }
    var hasExpand = rows.some(function (r) { return r.expand; });
    var headers = ['一级分类', '二级分类', '三级分类', '数据项名称', '说明', '最低安全级别'];
    if (hasExpand) headers.push('扩写');
    function cell(s) {
      s = String(s == null ? '' : s);
      if (/[",\n]/.test(s)) s = '"' + s.replace(/"/g, '""') + '"';
      return s;
    }
    var lines = [headers.join(',')];
    rows.forEach(function (r) {
      var row = [r.l1, r.l2, r.l3, r.name, r.desc, r.level];
      if (hasExpand) row.push(r.expand || '');
      lines.push(row.map(cell).join(','));
    });
    var blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'level-filtered.csv';
    document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 100);
  }

  // --- 编辑 & 脏状态 ---
  var dirty = false;
  function markDirty() {
    if (!dirty) {
      dirty = true;
      document.body.classList.add('dirty');
    }
  }
  function clearDirty() {
    dirty = false;
    document.body.classList.remove('dirty');
  }

  function getRowItem(tr) {
    if (!tr || !dataset) return null;
    var gi = Number(tr.dataset.gi);
    var ii = Number(tr.dataset.ii);
    var group = dataset.data[gi];
    if (!group) return null;
    var item = (group['数据项'] || [])[ii];
    return item || null;
  }

  function findFlatItem(gi, ii) {
    for (var i = 0; i < flatItems.length; i++) {
      if (flatItems[i]._gi === gi && flatItems[i]._ii === ii) return flatItems[i];
    }
    return null;
  }

  function onCellEdit(e) {
    var el = e.target;
    if (!el.classList || !el.classList.contains('editable')) return;
    var tr = el.closest('tr');
    var item = getRowItem(tr);
    if (!item) return;
    // contenteditable 的内容里不应出现 <mark>，提交时用纯文本
    var text = el.innerText.replace(/\s+$/g, '');
    var flat = findFlatItem(Number(tr.dataset.gi), Number(tr.dataset.ii));
    if (el.classList.contains('field-name')) {
      if (item['名称'] !== text) { item['名称'] = text; if (flat) flat.name = text; markDirty(); }
    } else if (el.classList.contains('field-desc')) {
      if (item['说明'] !== text) { item['说明'] = text; if (flat) flat.desc = text; markDirty(); }
    } else if (el.classList.contains('field-expand')) {
      if (text === '') {
        if (Object.prototype.hasOwnProperty.call(item, '扩写')) {
          delete item['扩写'];
          if (flat) { flat.expand = ''; flat._hasExpand = false; }
          markDirty();
        }
      } else if (item['扩写'] !== text) {
        item['扩写'] = text;
        if (flat) { flat.expand = text; flat._hasExpand = true; }
        markDirty();
      }
    }
  }

  function onEditKeyDown(e) {
    var el = e.target;
    if (!el.classList || !el.classList.contains('editable')) return;
    // 名称、说明这类单行字段：回车提交失焦；扩写允许多行
    if (e.key === 'Enter' && !e.shiftKey && !el.classList.contains('field-expand')) {
      e.preventDefault();
      el.blur();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      el.blur();
    }
  }

  function onLevelClick(e) {
    var el = e.target;
    if (!el.classList || !el.classList.contains('field-level')) return;
    var tr = el.closest('tr');
    var item = getRowItem(tr);
    if (!item) return;
    var cur = Number(item['最低安全级别']) || 1;
    var next = e.shiftKey ? (cur === 1 ? 4 : cur - 1) : (cur === 4 ? 1 : cur + 1);
    item['最低安全级别'] = next;
    var flat = findFlatItem(Number(tr.dataset.gi), Number(tr.dataset.ii));
    if (flat) flat.level = next;
    el.textContent = String(next);
    el.dataset.level = String(next);
    markDirty();
    renderStats(window._filteredRows || flatItems);
  }

  function onRowDelete(e) {
    var btn = e.target;
    if (!btn.classList || !btn.classList.contains('btn-del')) return;
    var tr = btn.closest('tr');
    if (!tr) return;
    var gi = Number(tr.dataset.gi);
    var ii = Number(tr.dataset.ii);
    var group = dataset.data[gi];
    var item = (group && group['数据项']) ? group['数据项'][ii] : null;
    if (!item) return;
    if (!confirm('确认删除数据项「' + (item['名称'] || '') + '」？')) return;
    group['数据项'].splice(ii, 1);
    markDirty();
    // 索引变了，重建扁平表并重绘
    flatItems = flatten(dataset);
    buildFilters();
    applyFilters();
  }

  function bindTableEdit() {
    var tbody = document.querySelector('#results tbody');
    // blur 时才落库，避免高频输入中途多次写
    tbody.addEventListener('focusout', onCellEdit);
    tbody.addEventListener('keydown', onEditKeyDown);
    tbody.addEventListener('click', function (e) {
      onLevelClick(e);
      onRowDelete(e);
    });
    // 阻止在 contenteditable 中双击冒泡到整行复制（以前的行为）
  }

  function exportJSON() {
    if (!dataset) { alert('尚未加载数据'); return; }
    var text = JSON.stringify(dataset, null, 2);
    var blob = new Blob([text], { type: 'application/json;charset=utf-8;' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    // 默认文件名取 title 中的关键字，保底 level.json
    a.download = 'level.json';
    document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 100);
    clearDirty();
  }

  window.addEventListener('beforeunload', function (e) {
    if (!dirty) return;
    e.preventDefault();
    e.returnValue = '';
  });

  function setDataset(ds) {
    if (!ds || !Array.isArray(ds.data)) {
      alert('JSON 格式不正确：缺少 data 数组');
      return;
    }
    dataset = ds;
    flatItems = flatten(ds);
    $('title').textContent = ds.title || '金融数据定级规则查看器';
    $('subtitle').textContent = (ds.source ? '数据源：' + ds.source + ' · ' : '') +
      '共 ' + flatItems.length + ' 个数据项';
    $('f-l1').value = ''; $('f-l2').value = ''; $('f-l3').value = '';
    $('f-name').value = ''; $('f-all').value = '';
    document.querySelectorAll('.chips .chip input').forEach(function (b) { b.checked = false; });
    document.querySelectorAll('.chips .chip').forEach(function (c) { c.classList.remove('active'); });
    clearDirty();
    buildFilters();
    applyFilters();
  }

  function bindEvents() {
    ['f-l1', 'f-l2', 'f-l3'].forEach(function (id) {
      $(id).addEventListener('change', function () {
        refreshDependentFilters();
        applyFilters();
      });
    });
    $('f-name').addEventListener('input', applyFilters);
    $('f-all').addEventListener('input', applyFilters);

    document.querySelectorAll('.chips .chip').forEach(function (chip) {
      var input = chip.querySelector('input');
      chip.addEventListener('click', function (e) {
        if (e.target.tagName !== 'INPUT') { input.checked = !input.checked; }
        chip.classList.toggle('active', input.checked);
        applyFilters();
      });
    });

    $('btn-reset').addEventListener('click', function () {
      $('f-l1').value = ''; $('f-l2').value = ''; $('f-l3').value = '';
      $('f-name').value = ''; $('f-all').value = '';
      document.querySelectorAll('.chips .chip input').forEach(function (b) { b.checked = false; });
      document.querySelectorAll('.chips .chip').forEach(function (c) { c.classList.remove('active'); });
      refreshDependentFilters();
      applyFilters();
    });

    $('btn-export').addEventListener('click', function () {
      exportCSV(window._filteredRows || []);
    });

    $('btn-export-json').addEventListener('click', exportJSON);

    $('btn-load').addEventListener('click', function () { $('file-input').click(); });
    $('file-input').addEventListener('change', function (e) {
      var f = e.target.files && e.target.files[0];
      if (!f) return;
      if (dirty && !confirm('当前存在未导出的修改，加载新文件会丢弃它们，确认继续？')) {
        e.target.value = '';
        return;
      }
      var reader = new FileReader();
      reader.onload = function () {
        try {
          var ds = JSON.parse(reader.result);
          setDataset(ds);
        } catch (err) {
          alert('解析失败：' + err.message);
        }
      };
      reader.readAsText(f, 'utf-8');
      e.target.value = '';
    });

    bindTableEdit();
  }

  var embedded = loadEmbedded();
  bindEvents();
  if (embedded) {
    setDataset(embedded);
  } else {
    $('subtitle').textContent = '未加载内置数据，请点击右侧按钮加载 JSON 文件';
  }
})();
</script>
</body>
</html>
"""


def _sanitize_for_script_tag(json_text: str) -> str:
    """
    避免 JSON 中出现 </script> 导致标签被提前闭合。
    即便数据中不含这类子串, 做一次安全替换也无副作用。
    """
    return (
        json_text
        .replace("</script>", "<\\/script>")
        .replace("<!--", "<\\!--")
    )


def generate_html(data: dict, page_title: str | None = None) -> str:
    # 使用紧凑但可读的 JSON 格式 (中文原样输出, 便于搜索/高亮)
    json_text = json.dumps(data, ensure_ascii=False, indent=2)
    json_text = _sanitize_for_script_tag(json_text)

    title = page_title or data.get("title") or "金融数据定级规则查看器"
    html = (
        HTML_TEMPLATE
        .replace("__PAGE_TITLE__", title)
        .replace("__LEVEL_DATA_PLACEHOLDER__", json_text)
    )
    return html


def _validate(data) -> tuple[bool, str]:
    if not isinstance(data, dict):
        return False, "JSON 顶层必须是对象 (object)"
    if "data" not in data or not isinstance(data["data"], list):
        return False, "JSON 缺少数组字段 'data'"
    return True, ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="根据指定 JSON 文件生成离线单文件 viewer.html"
    )
    parser.add_argument(
        "input", nargs="?",
        help="输入 JSON 文件路径 (如 level.json / level_with_expand.json)",
    )
    parser.add_argument(
        "-i", "--input", dest="input_opt",
        help="输入 JSON 文件路径 (与位置参数二选一)",
    )
    parser.add_argument(
        "-o", "--output", default=None,
        help="输出 HTML 文件路径 (默认: viewer_<输入文件名>.html)",
    )
    parser.add_argument(
        "-t", "--title", default=None,
        help="页面标题 (默认取 JSON 中的 title 字段)",
    )
    args = parser.parse_args(argv)

    input_path = args.input_opt or args.input
    if not input_path:
        parser.error("必须通过位置参数或 -i/--input 指定输入 JSON 文件")

    src = Path(input_path)
    if not src.is_file():
        print(f"[错误] 输入文件不存在: {src}", file=sys.stderr)
        return 2

    try:
        with src.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        print(f"[错误] JSON 解析失败: {e}", file=sys.stderr)
        return 2

    ok, msg = _validate(data)
    if not ok:
        print(f"[错误] {msg}", file=sys.stderr)
        return 2

    if args.output:
        dst = Path(args.output)
    else:
        dst = src.with_name(f"viewer_{src.stem}.html")

    html = generate_html(data, page_title=args.title)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("w", encoding="utf-8", newline="\n") as f:
        f.write(html)

    # 简单统计
    total = sum(len(g.get("数据项", [])) for g in data.get("data", []))
    groups = len(data.get("data", []))
    print(f"[完成] 已生成: {dst}")
    print(f"       分组: {groups} 个 · 数据项: {total} 条 · 来源: {src}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
