"""
JSON 配置加载器
允许用户通过 JSON 文件声明式组装 CompositeScorer

配置文件 schema:
{
  "name": "my-custom",
  "description": "自定义方案",
  "tokenizer": "jieba" | "bigram",  // 供 BM25 信号共用
  "min_score": 0,                    // 可选: 过滤低分结果
  "signals": [
    {
      "type": "bm25",                // 信号类型
      "weight": 1.0,                 // 权重
      "show_in_reason": true,        // 可选: 是否在 match_type 展示
      "config": {                    // 可选: 信号自己的配置
        "field_weight": 2,
        "table_weight": 1,
        "k1": 1.5,
        "b": 0.75,
        "doc_weights": {"四级分类": 4, "三级分类": 2, ...}
      }
    },
    { "type": "l4_match", "weight": 1.0, "config": {"max_score": 10, ...} },
    { "type": "desc_match", "weight": 1.0 },
    { "type": "table_match", "weight": 1.0 },
    { "type": "residual_match", "weight": 1.0 },
    { "type": "substring", "weight": 1.0 },
    { "type": "field_overlap", "weight": 1.0 }
  ]
}
"""
import json
from typing import Dict, List
from .scorers.composite import CompositeScorer, WeightedSignal
from .signals import (
    Bm25Signal, L4MatchSignal, DescMatchSignal,
    TableMatchSignal, ResidualMatchSignal,
    SubstringSignal, FieldOverlapSignal,
)
from .signals.l4_match import L4MatchConfig
from .signals.desc_match import DescMatchConfig
from .signals.table_match import TableMatchConfig
from .signals.residual_match import ResidualMatchConfig
from .signals.substring import SubstringConfig
from .signals.field_overlap import FieldOverlapConfig
from .tokenizer import JiebaTokenizer, CharBigramTokenizer


# 信号类型 -> (Signal类, Config类 或 None)
SIGNAL_REGISTRY = {
    "bm25":           (Bm25Signal, None),              # bm25 构造参数直接放 config
    "l4_match":       (L4MatchSignal, L4MatchConfig),
    "desc_match":     (DescMatchSignal, DescMatchConfig),
    "table_match":    (TableMatchSignal, TableMatchConfig),
    "residual_match": (ResidualMatchSignal, ResidualMatchConfig),
    "substring":      (SubstringSignal, SubstringConfig),
    "field_overlap":  (FieldOverlapSignal, FieldOverlapConfig),
}


def _build_tokenizer(name: str, index: List[Dict]):
    if name == "jieba":
        tok = JiebaTokenizer()
        tok.load_dict_from_index(index)
        return tok
    if name == "bigram":
        return CharBigramTokenizer()
    raise ValueError(f"未知 tokenizer: {name}，可选: jieba, bigram")


def _build_signal(spec: Dict, tokenizer, index: List[Dict]):
    """根据单条 signal 配置构造 Signal 实例"""
    sig_type = spec.get("type")
    if not sig_type:
        raise ValueError(f"signal 配置缺少 type 字段: {spec}")
    if sig_type not in SIGNAL_REGISTRY:
        raise ValueError(
            f"未知 signal 类型: {sig_type}，可选: {list(SIGNAL_REGISTRY.keys())}"
        )

    signal_cls, config_cls = SIGNAL_REGISTRY[sig_type]
    config_dict = spec.get("config", {}) or {}

    # bm25 信号参数直接展开传入，需要 tokenizer 和 index
    if sig_type == "bm25":
        return signal_cls(index=index, tokenizer=tokenizer, **config_dict)

    # 其他信号：如果声明了 Config 类就包装，否则直接实例化
    if config_cls is not None and config_dict:
        return signal_cls(config=config_cls(**config_dict))
    return signal_cls()


def load_scorer_from_config(config_path: str, index: List[Dict]) -> CompositeScorer:
    """从 JSON 配置文件构造 CompositeScorer"""
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    return build_scorer_from_dict(cfg, index)


def build_scorer_from_dict(cfg: Dict, index: List[Dict]) -> CompositeScorer:
    """从字典构造 CompositeScorer（方便在代码里直接用 dict 配置）"""
    signals_spec = cfg.get("signals", [])
    if not signals_spec:
        raise ValueError("配置中 signals 数组不能为空")

    tokenizer_name = cfg.get("tokenizer", "jieba")

    # 只有实际用到 bm25 才构建 tokenizer（避免无 jieba 环境报错）
    tokenizer = None
    if any(s.get("type") == "bm25" for s in signals_spec):
        tokenizer = _build_tokenizer(tokenizer_name, index)

    weighted_signals = []
    for spec in signals_spec:
        signal = _build_signal(spec, tokenizer, index)
        weighted_signals.append(WeightedSignal(
            signal=signal,
            weight=float(spec.get("weight", 1.0)),
            show_in_reason=bool(spec.get("show_in_reason", True)),
        ))

    return CompositeScorer(
        signals=weighted_signals,
        name=cfg.get("name", "custom"),
        description=cfg.get("description", "Loaded from JSON config"),
        default_min_score=float(cfg.get("min_score", 0.0)),
    )
