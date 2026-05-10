"""
CompositeScorer - 将多个 Signal 加权组合
用户可以自由组合任意 Signal，每个 Signal 分配权重，得到最终分数
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from .base import Scorer, Match, ScoreDetail
from ..signals.base import Signal, SignalResult


@dataclass
class WeightedSignal:
    """带权重的信号配置"""
    signal: Signal
    weight: float = 1.0
    # 是否在最终 reason 中展示（有些辅助信号可以隐藏）
    show_in_reason: bool = True


class CompositeScorer(Scorer):
    """
    组合评分器
    通过传入 [(signal, weight), ...] 列表自由组合评分策略

    用法:
        scorer = CompositeScorer(
            name="my-scorer",
            signals=[
                WeightedSignal(Bm25Signal(index, JiebaTokenizer()), weight=1.0),
                WeightedSignal(L4MatchSignal(), weight=1.0),
                WeightedSignal(DescMatchSignal(), weight=1.0),
            ],
            description="BM25 + 精确匹配",
        )
    """

    def __init__(self,
                 signals: List[WeightedSignal],
                 name: str = "composite",
                 description: str = "Composite scorer",
                 default_min_score: float = 0.0):
        if not signals:
            raise ValueError("至少需要提供一个 Signal")
        self.signals = signals
        self.name = name
        self.description = description
        self.default_min_score = default_min_score

    def score_item(self, item: Dict, doc_idx: int,
                   field_name: str, table_name: str) -> Match:
        breakdown = []
        reasons = []
        total = 0.0
        context: Dict = {}

        for ws in self.signals:
            result: SignalResult = ws.signal.compute(
                item, doc_idx, field_name, table_name, context
            )
            # 把 Signal 产生的 context 合并，供后续 Signal 使用
            if result.context:
                context.update(result.context)

            weighted_score = round(result.score * ws.weight, 2)
            total += weighted_score

            # 构造展示名：信号名称 + 权重（权重非1时显示）
            display_name = result.name
            if abs(ws.weight - 1.0) > 1e-6:
                display_name = f"{result.name} × {ws.weight}"

            detail = result.detail
            # 权重非1时在明细里也体现一下
            if abs(ws.weight - 1.0) > 1e-6 and result.score != 0:
                detail = f"{detail} | 加权后: {weighted_score}"

            breakdown.append(ScoreDetail(
                name=display_name,
                got=weighted_score,
                full=(round(result.max_score * ws.weight, 2)
                      if result.max_score is not None else None),
                detail=detail,
            ))
            if ws.show_in_reason and result.reason:
                reasons.append(result.reason)

        return Match(
            item=item,
            score=round(total, 2),
            match_type=" + ".join(reasons) if reasons else "无有效匹配",
            breakdown=breakdown,
        )
