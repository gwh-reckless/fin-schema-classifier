"""
匹配信号 (Signals) 模块
每个 Signal 代表一个独立的评分维度，可以被 CompositeScorer 加权组合
"""
from .base import Signal, SignalResult
from .bm25_signal import Bm25Signal
from .l4_match import L4MatchSignal
from .desc_match import DescMatchSignal
from .table_match import TableMatchSignal
from .residual_match import ResidualMatchSignal
from .substring import SubstringSignal
from .field_overlap import FieldOverlapSignal

__all__ = [
    "Signal",
    "SignalResult",
    "Bm25Signal",
    "L4MatchSignal",
    "DescMatchSignal",
    "TableMatchSignal",
    "ResidualMatchSignal",
    "SubstringSignal",
    "FieldOverlapSignal",
]
