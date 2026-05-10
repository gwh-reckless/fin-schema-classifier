"""
评分器模块

架构:
- Signal: 单个评分维度（位于 classifier/signals/）
- CompositeScorer: 把多个 Signal 加权组合成一个 scorer
- presets: 预设好的 scorer 组合（v1/v3/v4/bm25/hybrid）

典型用法:
    # 使用预设
    from classifier.scorers import build_preset
    scorer = build_preset("hybrid-jieba", index)

    # 自定义组合
    from classifier.scorers import CompositeScorer, WeightedSignal
    from classifier.signals import Bm25Signal, L4MatchSignal
    scorer = CompositeScorer(
        name="my-scorer",
        signals=[
            WeightedSignal(Bm25Signal(index, tokenizer), weight=2.0),
            WeightedSignal(L4MatchSignal(), weight=1.0),
        ],
    )
"""
from .base import Scorer, Match, ScoreDetail
from .composite import CompositeScorer, WeightedSignal
from .presets import (
    build_preset,
    PRESETS,
    PRESET_DESCRIPTIONS,
    DEFAULT_PRESET,
    make_v1_substring,
    make_v3_weighted,
    make_v4_lcs,
    make_bm25,
    make_hybrid,
)


# 向后兼容的 AVAILABLE_SCORERS 别名
AVAILABLE_SCORERS = PRESET_DESCRIPTIONS


__all__ = [
    "Scorer",
    "Match",
    "ScoreDetail",
    "CompositeScorer",
    "WeightedSignal",
    "build_preset",
    "PRESETS",
    "PRESET_DESCRIPTIONS",
    "DEFAULT_PRESET",
    "AVAILABLE_SCORERS",
    "make_v1_substring",
    "make_v3_weighted",
    "make_v4_lcs",
    "make_bm25",
    "make_hybrid",
]
