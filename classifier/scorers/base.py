"""Scorer 抽象基类与公共数据结构"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Optional

# 重新导出文本工具（向后兼容）
from ..text_utils import (
    longest_common_substring,
    lcs_with_substring,
    clean_table_name,
    get_residual,
)


@dataclass
class ScoreDetail:
    """单个打分维度的明细"""
    name: str
    got: float
    full: Optional[float]
    detail: str = ""


@dataclass
class Match:
    """一条匹配结果"""
    item: Dict
    score: float
    match_type: str
    breakdown: List[ScoreDetail] = field(default_factory=list)


class Scorer(ABC):
    """评分器基类"""

    name: str = "base"
    description: str = "Abstract scorer"
    default_min_score: float = 0.0

    @abstractmethod
    def score_item(self, item: Dict, doc_idx: int,
                   field_name: str, table_name: str) -> Match:
        ...

    def match(self, field_name: str, table_name: str,
              index: List[Dict], top_n: int = 5,
              min_score: float = None) -> List[Match]:
        if min_score is None:
            min_score = self.default_min_score
        results = []
        for i, item in enumerate(index):
            m = self.score_item(item, i, field_name, table_name)
            if m.score > min_score:
                results.append(m)
        results.sort(key=lambda m: m.score, reverse=True)
        return results[:top_n]


__all__ = [
    "Scorer",
    "Match",
    "ScoreDetail",
    "longest_common_substring",
    "lcs_with_substring",
    "clean_table_name",
    "get_residual",
]
