"""Signal 抽象基类：单个评分维度"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class SignalResult:
    """单个 Signal 的计算结果"""
    name: str                          # 信号名称
    score: float                       # 原始分数 (0~max_score 或无上限)
    max_score: Optional[float] = None  # 满分 (None 表示无上限，如 BM25)
    detail: str = ""                   # 人类可读描述
    reason: str = ""                   # 简短 tag，用于 match_type 拼接
    # 附加上下文（传给后续 Signal 使用，如 TableMatchSignal 产生的 matched_substr）
    context: Dict = field(default_factory=dict)


class Signal(ABC):
    """
    单个评分维度的抽象基类
    每个 Signal 独立完成一次计算，返回 SignalResult
    """
    name: str = "signal"

    @abstractmethod
    def compute(self, item: Dict, doc_idx: int,
                field_name: str, table_name: str,
                context: Dict) -> SignalResult:
        """
        计算信号分数
        context 是跨 Signal 共享的上下文，先执行的 Signal 可通过 SignalResult.context 往里写
        """
        ...
