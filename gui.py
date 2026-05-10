#!/usr/bin/env python3
"""
金融数据分级分类 - 桌面 GUI (PyWebView)

运行:
    python gui.py

打包:
    pyinstaller --noconfirm --onefile --windowed --name classify-gui \
        --add-data "level.json;." \
        --add-data "gui_web;gui_web" \
        --add-data "scorers;scorers" \
        gui.py
"""
import os
import sys
import json
import threading
import traceback
from dataclasses import asdict
from typing import List, Dict, Optional

import webview

from classifier import Classifier, PRESET_DESCRIPTIONS, DEFAULT_PRESET
from classifier.scorers import Scorer


def resource_path(relative: str) -> str:
    """获取资源绝对路径，兼容 PyInstaller 打包后的 _MEIPASS"""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative)


class Api:
    """暴露给 JS 的 Python API"""

    def __init__(self):
        level_path = resource_path("level.json")
        self._level_path = level_path
        self._classifier = Classifier(level_path, scorer=DEFAULT_PRESET)
        self._cache = {}  # scorer 名 -> Classifier 实例(带该 scorer)
        self._cache[DEFAULT_PRESET] = self._classifier
        # 批量处理状态
        self._batch_state = {
            "running": False,
            "total": 0,
            "done": 0,
            "current": "",
            "review_rows": None,    # 逐行的候选列表，供人工复核
            "headers": None,
            "error": None,
            "cancelled": False,
        }
        self._batch_lock = threading.Lock()

    # ---------- scorer 管理 ----------

    def list_scorers(self) -> List[Dict]:
        """返回内置 preset 和 scorers/ 目录下的 JSON 配置"""
        result = []
        for name, desc in PRESET_DESCRIPTIONS.items():
            result.append({"type": "preset", "id": name, "name": name, "description": desc})

        scorers_dir = resource_path("scorers")
        if os.path.isdir(scorers_dir):
            for fn in sorted(os.listdir(scorers_dir)):
                if not fn.endswith(".json"):
                    continue
                path = os.path.join(scorers_dir, fn)
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        cfg = json.load(f)
                    result.append({
                        "type": "config",
                        "id": path,
                        "name": cfg.get("name", fn),
                        "description": cfg.get("description", fn),
                        "file": fn,
                    })
                except Exception:
                    pass
        return result

    def use_scorer(self, scorer_id: str) -> Dict:
        """切换到指定 scorer（preset 名或 JSON 路径）"""
        try:
            if scorer_id in self._cache:
                self._classifier = self._cache[scorer_id]
            else:
                self._classifier = Classifier(self._level_path, scorer=scorer_id)
                self._cache[scorer_id] = self._classifier
            return {"ok": True, "scorer": self._classifier.scorer_name}
        except Exception as e:
            return {"ok": False, "error": str(e), "trace": traceback.format_exc()}

    def current_scorer(self) -> str:
        return self._classifier.scorer_name

    # ---------- 分类 / 搜索 / 列表 ----------

    def classify(self, query: str, top_n: int = 5) -> Dict:
        """分类查询，返回 Top-N 匹配"""
        try:
            self._classifier.top_n = top_n
            matches = self._classifier.classify(query)
            return {
                "ok": True,
                "query": query,
                "scorer": self._classifier.scorer_name,
                "matches": [_match_to_dict(m) for m in matches],
            }
        except Exception as e:
            return {"ok": False, "error": str(e), "trace": traceback.format_exc()}

    def search(self, keyword: str, limit: int = 50) -> Dict:
        """关键词搜索"""
        try:
            kw = (keyword or "").strip()
            if not kw:
                return {"ok": True, "results": []}
            results = []
            for item in self._classifier.index:
                if (kw in item["四级分类"]
                        or kw in item["说明"]
                        or kw in item["三级分类"]
                        or kw in item["二级分类"]
                        or kw in item["一级分类"]):
                    results.append(item)
                    if len(results) >= limit:
                        break
            return {"ok": True, "results": results}
        except Exception as e:
            return {"ok": False, "error": str(e), "trace": traceback.format_exc()}

    def list_all(self) -> Dict:
        """返回完整分类树"""
        return {"ok": True, "items": self._classifier.index}

    # ---------- Excel 批量处理 ----------

    def pick_excel(self) -> Dict:
        """弹出文件选择对话框，返回选中的 Excel 路径"""
        try:
            window = webview.active_window()
            result = window.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=("Excel 文件 (*.xlsx;*.xls)", "所有文件 (*.*)"),
            )
            if not result:
                return {"ok": False, "cancelled": True}
            return {"ok": True, "path": result[0]}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def preview_excel(self, path: str, preview_rows: int = 5) -> Dict:
        """读取 Excel，返回表头、前 N 行预览和 sheet 列表"""
        try:
            from openpyxl import load_workbook
            wb = load_workbook(path, read_only=True, data_only=True)
            sheet_names = wb.sheetnames
            ws = wb[sheet_names[0]]

            rows_iter = ws.iter_rows(values_only=True)
            headers_row = next(rows_iter, None)
            if not headers_row:
                wb.close()
                return {"ok": False, "error": "Excel 为空"}

            headers = [
                str(h) if h is not None else f"列{i+1}"
                for i, h in enumerate(headers_row)
            ]

            preview = []
            total_rows = 0
            for i, row in enumerate(rows_iter):
                total_rows += 1
                if i < preview_rows:
                    preview.append([
                        "" if v is None else str(v) for v in row
                    ])
            wb.close()

            return {
                "ok": True,
                "path": path,
                "sheet_names": sheet_names,
                "active_sheet": sheet_names[0],
                "headers": headers,
                "preview": preview,
                "total_rows": total_rows,
            }
        except Exception as e:
            return {"ok": False, "error": str(e), "trace": traceback.format_exc()}

    def start_batch(self, path: str, sheet: str,
                    table_col: int, field_col: int,
                    scorer_id: str = None) -> Dict:
        """启动批量处理（后台线程），通过 batch_status 轮询进度"""
        with self._batch_lock:
            if self._batch_state["running"]:
                return {"ok": False, "error": "已有批量任务在运行"}
            self._batch_state = {
                "running": True,
                "total": 0,
                "done": 0,
                "current": "",
                "review_rows": None,
                "headers": None,
                "error": None,
                "cancelled": False,
            }

        t = threading.Thread(
            target=self._batch_worker,
            args=(path, sheet, int(table_col), int(field_col), scorer_id),
            daemon=True,
        )
        t.start()
        return {"ok": True}

    def _batch_worker(self, path: str, sheet: str,
                      table_col: int, field_col: int,
                      scorer_id: Optional[str]):
        try:
            # 切换 scorer
            if scorer_id:
                if scorer_id in self._cache:
                    classifier = self._cache[scorer_id]
                else:
                    classifier = Classifier(self._level_path, scorer=scorer_id)
                    self._cache[scorer_id] = classifier
            else:
                classifier = self._classifier
            # 每行保留多个候选供人工复核
            CANDIDATES_PER_ROW = 5
            classifier.top_n = CANDIDATES_PER_ROW

            from openpyxl import load_workbook
            wb = load_workbook(path, read_only=True, data_only=True)
            ws = wb[sheet]

            rows_iter = ws.iter_rows(values_only=True)
            headers_row = next(rows_iter, None) or []
            headers = [
                str(h) if h is not None else f"列{i+1}"
                for i, h in enumerate(headers_row)
            ]

            data_rows = list(rows_iter)
            total = len(data_rows)
            with self._batch_lock:
                self._batch_state["total"] = total

            review_rows = []  # 每行含 原始 cells + 候选列表 + selected_idx
            for idx, row in enumerate(data_rows):
                with self._batch_lock:
                    if self._batch_state["cancelled"]:
                        break

                cells = list(row)
                table = cells[table_col] if table_col < len(cells) else ""
                field = cells[field_col] if field_col < len(cells) else ""
                table = "" if table is None else str(table).strip()
                field = "" if field is None else str(field).strip()

                query = f"{table}.{field}" if table else field

                with self._batch_lock:
                    self._batch_state["current"] = query
                    self._batch_state["done"] = idx

                candidates = []
                status = "ok"
                if not field:
                    status = "空字段"
                else:
                    try:
                        matches = classifier.classify(query)
                        for m in matches:
                            candidates.append({
                                "item": m.item,
                                "score": m.score,
                                "match_type": m.match_type,
                            })
                        if not candidates:
                            status = "未匹配"
                    except Exception as ex:
                        status = f"错误: {ex}"

                review_rows.append({
                    "row_idx": idx,
                    "original_cells": [
                        "" if c is None else c for c in cells
                    ],
                    "table": table,
                    "field": field,
                    "query": query,
                    "candidates": candidates,
                    # 默认选第 1 个；若没候选则 -1
                    "selected_idx": 0 if candidates else -1,
                    "manual_item": None,  # 用户手动指定的分类项（覆盖 candidates）
                    "status": status,
                })

            wb.close()

            with self._batch_lock:
                self._batch_state["done"] = len(review_rows)
                self._batch_state["running"] = False
                self._batch_state["review_rows"] = review_rows
                self._batch_state["headers"] = headers
        except Exception as e:
            with self._batch_lock:
                self._batch_state["running"] = False
                self._batch_state["error"] = f"{e}\n{traceback.format_exc()}"

    def batch_status(self) -> Dict:
        """查询批量处理进度"""
        with self._batch_lock:
            s = self._batch_state
            return {
                "running": s["running"],
                "total": s["total"],
                "done": s["done"],
                "current": s["current"],
                "error": s["error"],
                "has_results": s["review_rows"] is not None,
                "cancelled": s["cancelled"],
            }

    def cancel_batch(self) -> Dict:
        with self._batch_lock:
            self._batch_state["cancelled"] = True
        return {"ok": True}

    # ---------- 人工复核 ----------

    def get_review_rows(self, offset: int = 0, limit: int = 100) -> Dict:
        """分页获取复核数据"""
        with self._batch_lock:
            rows = self._batch_state.get("review_rows") or []
            headers = self._batch_state.get("headers") or []
            sliced = rows[offset:offset + limit]
            # 统计信息
            total = len(rows)
            confirmed = sum(1 for r in rows
                            if r["selected_idx"] >= 0 or r["manual_item"])
            return {
                "ok": True,
                "headers": headers,
                "rows": sliced,
                "offset": offset,
                "total": total,
                "confirmed": confirmed,
            }

    def set_selected(self, row_idx: int, selected_idx: int) -> Dict:
        """修改某行的选定候选（-1 表示不采用任何）"""
        with self._batch_lock:
            rows = self._batch_state.get("review_rows") or []
            if 0 <= row_idx < len(rows):
                rows[row_idx]["selected_idx"] = int(selected_idx)
                # 选了候选就清掉手动项
                if selected_idx >= 0:
                    rows[row_idx]["manual_item"] = None
                return {"ok": True}
        return {"ok": False, "error": "row_idx 越界"}

    def set_manual_item(self, row_idx: int, item: Optional[Dict]) -> Dict:
        """手动指定某行的分类项（从检索结果里选）。item 为 None 表示清除"""
        with self._batch_lock:
            rows = self._batch_state.get("review_rows") or []
            if 0 <= row_idx < len(rows):
                rows[row_idx]["manual_item"] = item
                # 手动项优先，把 selected_idx 设为 -1 避免歧义
                if item is not None:
                    rows[row_idx]["selected_idx"] = -1
                return {"ok": True}
        return {"ok": False, "error": "row_idx 越界"}

    def export_batch(self, default_name: str = "分类结果.xlsx") -> Dict:
        """导出批量处理结果到 Excel，只输出每行选定的那条"""
        with self._batch_lock:
            review_rows = self._batch_state.get("review_rows")
            headers = self._batch_state.get("headers")
            if not review_rows:
                return {"ok": False, "error": "没有可导出的结果"}

        try:
            window = webview.active_window()
            save_path = window.create_file_dialog(
                webview.SAVE_DIALOG,
                save_filename=default_name,
                file_types=("Excel 文件 (*.xlsx)",),
            )
            if not save_path:
                return {"ok": False, "cancelled": True}
            if isinstance(save_path, (list, tuple)):
                save_path = save_path[0]

            extra_headers = [
                "一级分类", "二级分类", "三级分类", "四级分类",
                "最低安全级别", "匹配总分", "匹配原因", "确认方式",
            ]
            out_headers = headers + extra_headers

            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill
            wb = Workbook()
            ws = wb.active
            ws.title = "分类结果"

            ws.append(out_headers)
            header_font = Font(bold=True, color="FFFFFF")
            header_fill = PatternFill("solid", fgColor="0366D6")
            for cell in ws[1]:
                cell.font = header_font
                cell.fill = header_fill

            for r in review_rows:
                if r.get("manual_item"):
                    item = r["manual_item"]
                    score = ""
                    reason = "手动指定"
                    source = "手动指定"
                elif r["selected_idx"] >= 0 and r["candidates"]:
                    cand = r["candidates"][r["selected_idx"]]
                    item = cand["item"]
                    score = cand["score"]
                    reason = cand["match_type"]
                    source = f"候选#{r['selected_idx'] + 1}"
                else:
                    item = None
                    score = ""
                    reason = r.get("status", "未选择")
                    source = "跳过"

                if item:
                    extra_vals = [
                        item["一级分类"],
                        item["二级分类"],
                        item["三级分类"],
                        item["四级分类"],
                        item["最低安全级别"],
                        score,
                        reason,
                        source,
                    ]
                else:
                    extra_vals = ["", "", "", "", "", "", reason, source]

                ws.append(r["original_cells"] + extra_vals)

            # 自适应列宽
            for col_idx, col_cells in enumerate(ws.columns, 1):
                max_len = 0
                for c in col_cells:
                    v = "" if c.value is None else str(c.value)
                    w = sum(2 if ord(ch) > 127 else 1 for ch in v)
                    if w > max_len:
                        max_len = w
                ws.column_dimensions[
                    ws.cell(row=1, column=col_idx).column_letter
                ].width = min(max(max_len + 2, 10), 60)

            wb.save(save_path)
            return {"ok": True, "path": save_path, "rows": len(review_rows)}
        except Exception as e:
            return {"ok": False, "error": str(e), "trace": traceback.format_exc()}


def _match_to_dict(m) -> Dict:
    """把 Match 对象转成纯 dict（方便 JS 使用）"""
    return {
        "score": m.score,
        "match_type": m.match_type,
        "item": m.item,
        "breakdown": [
            {
                "name": sd.name,
                "got": sd.got,
                "full": sd.full,
                "detail": sd.detail,
            }
            for sd in m.breakdown
        ],
    }


def main():
    api = Api()
    html_path = resource_path(os.path.join("gui_web", "index.html"))
    webview.create_window(
        title="金融数据分级分类 · JR/T 0197—2020 · 国维皓",
        url=html_path,
        js_api=api,
        width=1280,
        height=820,
        min_size=(900, 600),
    )
    # 设置任务栏窗口图标（Windows 要求 .ico 格式）
    icon_path = resource_path("icon.ico")
    if os.path.exists(icon_path):
        try:
            webview.start(icon=icon_path)
        except Exception:
            # 后端不支持 icon 参数时退回默认
            webview.start()
    else:
        webview.start()


if __name__ == "__main__":
    main()
