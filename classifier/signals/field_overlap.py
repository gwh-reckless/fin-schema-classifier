"""V3 风格的字段重合度信号（比例打分）"""
from dataclasses import dataclass
from typing import Dict
from .base import Signal, SignalResult
from ..tokenizer import split_description


@dataclass
class FieldOverlapConfig:
    max_score: float = 30
    exact_l4_ratio: float = 1.0
    field_in_desc_bonus: float = 0.5   # 字段 ⊂ 说明 时的比例加成


class FieldOverlapSignal(Signal):
    """
    字段与说明/四级分类的重合度（V3 风格）
    score = overlap_ratio × max_score
    """
    name = "field重合度"

    def __init__(self, config: FieldOverlapConfig = None):
        self.config = config or FieldOverlapConfig()

    def compute(self, item: Dict, doc_idx: int,
                field_name: str, table_name: str,
                context: Dict) -> SignalResult:
        cfg = self.config
        l4 = item["四级分类"]
        desc = item["说明"]
        if not field_name:
            return SignalResult(self.name, 0, cfg.max_score, "无字段")

        if field_name == l4:
            s = cfg.exact_l4_ratio * cfg.max_score
            return SignalResult(self.name, round(s, 2), cfg.max_score,
                                f"字段 = 四级分类\"{l4}\"", "字段=四级")
        if field_name in desc:
            ratio = min(1.0, len(field_name) / max(len(desc), 1) + cfg.field_in_desc_bonus)
            s = ratio * cfg.max_score
            return SignalResult(self.name, round(s, 2), cfg.max_score,
                                "字段⊂说明", "字段⊂说明")

        best_ratio = 0.0
        best_detail = ""
        for tok in split_description(desc):
            if tok in field_name:
                r = len(tok) / len(field_name)
                if r > best_ratio:
                    best_ratio, best_detail = r, f"说明词\"{tok}\" ⊂ 字段"
            elif field_name in tok:
                r = len(field_name) / len(tok)
                if r > best_ratio:
                    best_ratio, best_detail = r, f"字段 ⊂ 说明词\"{tok}\""
        if best_ratio > 0:
            s = best_ratio * cfg.max_score
            return SignalResult(self.name, round(s, 2), cfg.max_score,
                                best_detail, "字段⇄说明词")
        return SignalResult(self.name, 0, cfg.max_score, "无重合")
