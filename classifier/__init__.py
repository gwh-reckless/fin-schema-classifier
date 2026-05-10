"""
金融业数据分级分类工具

核心概念:
- Signal: 单个评分维度（BM25 / L4Match / DescMatch / TableMatch / ...）
- CompositeScorer: 把多个 Signal 按权重组合
- presets: 预设好的 Signal 组合（v1/v3/v4/bm25/hybrid）
- Classifier: 顶层门面

快速开始:
    from classifier import Classifier
    c = Classifier("level.json", scorer="hybrid-jieba")
    c.classify_and_print("客户表.手机号")

自定义 scorer:
    from classifier import Classifier, CompositeScorer, WeightedSignal
    from classifier.signals import Bm25Signal, L4MatchSignal
    from classifier.tokenizer import JiebaTokenizer

    tok = JiebaTokenizer()
    tok.load_dict_from_index(index)
    my_scorer = CompositeScorer(
        name="bm25-heavy",
        signals=[
            WeightedSignal(Bm25Signal(index, tok), weight=2.0),   # BM25 双倍权重
            WeightedSignal(L4MatchSignal(), weight=0.5),          # 结构化减半
        ],
    )
    c = Classifier("level.json", scorer=my_scorer)
"""
from .engine import Classifier
from .data import load_rules, build_index
from .config_loader import load_scorer_from_config, build_scorer_from_dict
from .scorers import (
    Scorer, Match, ScoreDetail,
    CompositeScorer, WeightedSignal,
    build_preset, PRESETS, PRESET_DESCRIPTIONS, DEFAULT_PRESET,
    AVAILABLE_SCORERS,
    make_v1_substring, make_v3_weighted, make_v4_lcs,
    make_bm25, make_hybrid,
)

__all__ = [
    "Classifier",
    "load_rules",
    "build_index",
    "load_scorer_from_config",
    "build_scorer_from_dict",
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
