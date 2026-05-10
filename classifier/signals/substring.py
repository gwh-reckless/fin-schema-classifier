"""V1 风格的简单子串信号"""
from dataclasses import dataclass
from typing import Dict
from .base import Signal, SignalResult


@dataclass
class SubstringConfig:
    max_score: float = 100
    exact_l4: float = 100        # 字段 = 四级分类
    field_in_desc: float = 70    # 字段 ⊂ 说明
    l4_fuzzy: float = 40         # 字段与四级分类互相包含


class SubstringSignal(Signal):
    """V1 风格：硬子串命中层级打分"""
    name = "子串匹配"

    def __init__(self, config: SubstringConfig = None):
        self.config = config or SubstringConfig()

    def compute(self, item: Dict, doc_idx: int,
                field_name: str, table_name: str,
                context: Dict) -> SignalResult:
        cfg = self.config
        l4 = item["四级分类"]
        desc = item["说明"]

        if not field_name:
            return SignalResult(self.name, 0, cfg.max_score, "无字段")
        if field_name == l4:
            return SignalResult(self.name, cfg.exact_l4, cfg.max_score,
                                f"字段 = 四级分类\"{l4}\"", "字段=四级")
        if field_name in desc:
            return SignalResult(self.name, cfg.field_in_desc, cfg.max_score,
                                "字段⊂说明", "字段⊂说明")
        if field_name in l4 or l4 in field_name:
            return SignalResult(self.name, cfg.l4_fuzzy, cfg.max_score,
                                f"字段⇄四级分类\"{l4}\"", "字段⇄四级")
        return SignalResult(self.name, 0, cfg.max_score, "未命中")
