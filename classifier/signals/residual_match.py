"""表名残余 vs 说明 匹配信号"""
import re
from dataclasses import dataclass
from typing import Dict
from .base import Signal, SignalResult
from ..text_utils import get_residual, lcs_with_substring


@dataclass
class ResidualMatchConfig:
    max_score: float = 4
    residual_in_desc: float = 4          # 残余 ⊂ 说明
    residual_in_l4: float = 3            # 残余 ⇄ 四级分类
    lcs_coefficient: float = 3           # 与说明词 LCS 的比例 × 此系数
    min_residual_length: int = 2
    min_lcs_length: int = 2


class ResidualMatchSignal(Signal):
    """
    表名残余信号
    表名中未被分类吃掉的剩余部分，与说明做二次匹配
    必须配合 TableMatchSignal 使用（依赖 context['matched_substr']）
    """
    name = "table残余⇄说明"

    def __init__(self, config: ResidualMatchConfig = None):
        self.config = config or ResidualMatchConfig()

    def compute(self, item: Dict, doc_idx: int,
                field_name: str, table_name: str,
                context: Dict) -> SignalResult:
        cfg = self.config
        ct = context.get("clean_table", "")
        matched = context.get("matched_substr", "")
        if not ct or not matched:
            return SignalResult(self.name, 0, cfg.max_score, "跳过(表名未匹配分类)")

        residual = get_residual(ct, matched)
        if len(residual) < cfg.min_residual_length:
            return SignalResult(self.name, 0, cfg.max_score, "表名被完全吃掉")

        desc = item["说明"]
        l4 = item["四级分类"]

        if residual in desc:
            return SignalResult(self.name, cfg.residual_in_desc, cfg.max_score,
                                f"表名残余\"{residual}\" ⊂ 说明",
                                f"残余\"{residual}\"⊂说明")
        if residual in l4 or l4 in residual:
            return SignalResult(self.name, cfg.residual_in_l4, cfg.max_score,
                                f"表名残余\"{residual}\" ⇄ 四级分类", "")

        words = re.split(r'[，、。；：（）/\s,;:()]+', desc)
        best = None
        for w in words:
            w = w.strip()
            if len(w) < 2:
                continue
            lcs_len, _ = lcs_with_substring(residual, w)
            if not best or lcs_len > best[0]:
                best = (lcs_len, w)
        if best and best[0] >= cfg.min_lcs_length:
            ratio = best[0] / max(len(residual), len(best[1]))
            s = round(ratio * cfg.lcs_coefficient, 2)
            return SignalResult(self.name, s, cfg.max_score,
                                f"表名残余\"{residual}\" ⇄ 说明词\"{best[1]}\" × {cfg.lcs_coefficient} = {s}",
                                "")
        return SignalResult(self.name, 0, cfg.max_score, f"残余\"{residual}\" 无匹配")
