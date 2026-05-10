"""字段 vs 四级分类 匹配信号"""
from dataclasses import dataclass
from typing import Dict
from .base import Signal, SignalResult
from ..text_utils import lcs_with_substring


@dataclass
class L4MatchConfig:
    """字段⇄四级分类匹配的分值配置"""
    max_score: float = 10           # 满分
    exact_score: float = 10          # 字段 = 四级分类
    field_in_l4: float = 7           # 字段 ⊂ 四级分类
    l4_in_field: float = 6           # 四级分类 ⊂ 字段
    lcs_coefficient: float = 4       # LCS 比例 × 此系数
    min_lcs_length: int = 2


class L4MatchSignal(Signal):
    """字段名与四级分类名的匹配度"""
    name = "field⇄四级分类"

    def __init__(self, config: L4MatchConfig = None):
        self.config = config or L4MatchConfig()

    def compute(self, item: Dict, doc_idx: int,
                field_name: str, table_name: str,
                context: Dict) -> SignalResult:
        cfg = self.config
        l4 = item["四级分类"]
        if not field_name or not l4:
            return SignalResult(self.name, 0, cfg.max_score, "无")

        if field_name == l4:
            return SignalResult(self.name, cfg.exact_score, cfg.max_score,
                                f"字段名 = 四级分类\"{l4}\"", "字段=四级分类")
        if field_name in l4:
            return SignalResult(self.name, cfg.field_in_l4, cfg.max_score,
                                f"字段\"{field_name}\" ⊂ 四级分类", "字段⊂四级分类")
        if l4 in field_name:
            return SignalResult(self.name, cfg.l4_in_field, cfg.max_score,
                                f"四级分类 ⊂ 字段\"{field_name}\"", "")
        lcs_len, lcs_str = lcs_with_substring(field_name, l4)
        if lcs_len >= cfg.min_lcs_length:
            ratio = lcs_len / min(len(field_name), len(l4))
            s = round(ratio * cfg.lcs_coefficient, 2)
            return SignalResult(self.name, s, cfg.max_score,
                                f"字段⇄四级分类 公共\"{lcs_str}\"({lcs_len}字) × {cfg.lcs_coefficient} = {s}",
                                "")
        return SignalResult(self.name, 0, cfg.max_score, "无")
