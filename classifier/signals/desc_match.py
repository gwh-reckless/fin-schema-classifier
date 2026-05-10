"""字段 vs 说明 匹配信号"""
import re
from dataclasses import dataclass
from typing import Dict
from .base import Signal, SignalResult
from ..text_utils import lcs_with_substring


@dataclass
class DescMatchConfig:
    """字段⇄说明匹配的分值配置"""
    max_score: float = 6
    field_in_desc: float = 6          # 字段 ⊂ 说明
    lcs_coefficient: float = 4        # LCS 比例 × 此系数
    min_lcs_length: int = 2


class DescMatchSignal(Signal):
    """字段名与说明文本的匹配度"""
    name = "field⇄说明"

    def __init__(self, config: DescMatchConfig = None):
        self.config = config or DescMatchConfig()

    def compute(self, item: Dict, doc_idx: int,
                field_name: str, table_name: str,
                context: Dict) -> SignalResult:
        cfg = self.config
        desc = item["说明"]
        if not field_name or not desc:
            return SignalResult(self.name, 0, cfg.max_score, "无")

        if field_name in desc:
            return SignalResult(self.name, cfg.field_in_desc, cfg.max_score,
                                f"字段\"{field_name}\" ⊂ 说明", "字段⊂说明")

        words = re.split(r'[，、。；：（）/\s,;:()]+', desc)
        best_lcs = 0
        best_word = ""
        best_sub = ""
        for w in words:
            w = w.strip()
            if len(w) < 2:
                continue
            lcs_len, lcs_str = lcs_with_substring(field_name, w)
            if lcs_len > best_lcs:
                best_lcs, best_word, best_sub = lcs_len, w, lcs_str

        if best_lcs >= cfg.min_lcs_length:
            ratio = best_lcs / max(len(field_name), len(best_word))
            s = round(ratio * cfg.lcs_coefficient, 2)
            return SignalResult(self.name, s, cfg.max_score,
                                f"字段⇄说明词\"{best_word}\" 公共\"{best_sub}\"({best_lcs}字) × {cfg.lcs_coefficient} = {s}",
                                "")
        return SignalResult(self.name, 0, cfg.max_score, "无")
