"""表名 vs 分类路径 匹配信号"""
from dataclasses import dataclass, field
from typing import Dict
from .base import Signal, SignalResult
from ..text_utils import clean_table_name, lcs_with_substring


@dataclass
class TableMatchConfig:
    """表名⇄分类路径匹配的分值配置"""
    max_score: float = 5
    # 每个分类等级的权重（LCS比例 × weight = 该等级得分）
    level_weights: Dict[str, float] = field(default_factory=lambda: {
        "一级分类": 2.5,
        "二级分类": 4.0,
        "三级分类": 5.0,
        "四级分类": 3.5,
    })
    # LCS 比例的分母: "max" 或 "min"
    # max = lcs / max(len) 更严格，防止短表名"漂白"匹配长分类
    # min = lcs / min(len) 更宽松
    ratio_denominator: str = "max"
    min_lcs_length: int = 2


class TableMatchSignal(Signal):
    """
    表名与分类路径各级的匹配度
    会把匹配到的公共子串写入 context['matched_substr']，供 ResidualMatchSignal 使用
    """
    name = "table⇄分类"

    def __init__(self, config: TableMatchConfig = None):
        self.config = config or TableMatchConfig()

    def compute(self, item: Dict, doc_idx: int,
                field_name: str, table_name: str,
                context: Dict) -> SignalResult:
        cfg = self.config
        ct = clean_table_name(table_name) if table_name else ""
        if not ct:
            return SignalResult(self.name, 0, cfg.max_score, "未提供表名")

        best = None
        for level, w in cfg.level_weights.items():
            cls = item.get(level, "")
            if not cls:
                continue
            lcs_len, lcs_str = lcs_with_substring(ct, cls)
            if lcs_len >= cfg.min_lcs_length:
                denom = max(len(ct), len(cls)) if cfg.ratio_denominator == "max" \
                    else min(len(ct), len(cls))
                ratio = lcs_len / denom
                s = ratio * w
                if not best or s > best[0]:
                    best = (s, level, cls, lcs_len, lcs_str, w, ratio)

        if best:
            s, level, cls, lcs_len, lcs_str, w, ratio = best
            detail = (f"表名\"{ct}\" ⇄ {level}\"{cls}\" "
                      f"公共\"{lcs_str}\"({lcs_len}字), 比例{ratio:.2f} × {w} = {round(s, 2)}")
            # 把公共子串写入 context 供残余信号用
            return SignalResult(
                self.name, round(s, 2), cfg.max_score,
                detail, f"表名⇄{level}",
                context={"matched_substr": lcs_str, "clean_table": ct}
            )
        return SignalResult(self.name, 0, cfg.max_score, f"表名\"{ct}\" 未匹配任何分类",
                            context={"clean_table": ct})
