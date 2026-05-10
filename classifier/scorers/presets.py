"""
预设的评分方案 - 基于 CompositeScorer 的开箱即用组合

历史版本（V1/V3/V4）都通过 CompositeScorer 组合 Signal 实现
V5/V6 合并为单一 BM25 scorer，通过 tokenizer 参数切换分词方式
"""
from typing import List, Dict
from .composite import CompositeScorer, WeightedSignal
from ..signals import (
    Bm25Signal,
    L4MatchSignal, DescMatchSignal,
    TableMatchSignal, ResidualMatchSignal,
    SubstringSignal, FieldOverlapSignal,
)
from ..tokenizer import CharBigramTokenizer, JiebaTokenizer


# ========== V1: 子串匹配 ==========
def make_v1_substring() -> CompositeScorer:
    """V1 - 简单子串匹配（只有一个 SubstringSignal）"""
    return CompositeScorer(
        name="v1-substring",
        description="V1 - 简单子串匹配(精确/说明/四级分类)",
        signals=[WeightedSignal(SubstringSignal(), weight=1.0)],
        default_min_score=1,
    )


# ========== V3: 三维度加权 ==========
def make_v3_weighted() -> CompositeScorer:
    """V3 - 表名匹配 + 字段重合度 + 精确等级"""
    from ..signals.table_match import TableMatchConfig
    from ..signals.field_overlap import FieldOverlapConfig
    return CompositeScorer(
        name="v3-weighted",
        description="V3 - 表名匹配 + 字段重合度（子串+LCS）",
        signals=[
            WeightedSignal(
                TableMatchSignal(TableMatchConfig(
                    max_score=40,
                    level_weights={"一级分类": 40, "二级分类": 35, "三级分类": 30, "四级分类": 20},
                    ratio_denominator="min",
                )),
                weight=1.0,
            ),
            WeightedSignal(
                FieldOverlapSignal(FieldOverlapConfig(max_score=30)),
                weight=1.0,
            ),
        ],
    )


# ========== V4: LCS + 表名残余 ==========
def make_v4_lcs() -> CompositeScorer:
    """V4 - LCS 匹配 + 表名残余二次匹配"""
    from ..signals.l4_match import L4MatchConfig
    from ..signals.desc_match import DescMatchConfig
    from ..signals.table_match import TableMatchConfig
    from ..signals.residual_match import ResidualMatchConfig
    return CompositeScorer(
        name="v4-lcs",
        description="V4 - LCS + 表名残余二次匹配",
        signals=[
            WeightedSignal(
                TableMatchSignal(TableMatchConfig(
                    max_score=50,
                    level_weights={"一级分类": 30, "二级分类": 45, "三级分类": 50, "四级分类": 40},
                    ratio_denominator="min",
                )),
                weight=1.0,
            ),
            WeightedSignal(
                L4MatchSignal(L4MatchConfig(
                    max_score=25, exact_score=25, field_in_l4=20, l4_in_field=18,
                    lcs_coefficient=15,
                )),
                weight=1.0,
            ),
            WeightedSignal(
                DescMatchSignal(DescMatchConfig(
                    max_score=25, field_in_desc=25, lcs_coefficient=22,
                )),
                weight=1.0,
            ),
            WeightedSignal(
                ResidualMatchSignal(ResidualMatchConfig(
                    max_score=15, residual_in_desc=15, residual_in_l4=10, lcs_coefficient=10,
                )),
                weight=1.0,
            ),
        ],
    )


# ========== BM25 (统一 V5 和 V6) ==========
def make_bm25(index: List[Dict], tokenizer_name: str = "jieba") -> CompositeScorer:
    """
    BM25 纯语义评分
    tokenizer_name: "jieba" | "bigram"
    """
    tokenizer = _build_tokenizer(tokenizer_name, index)
    label = "jieba自然分词" if tokenizer_name == "jieba" else "字符bigram"
    return CompositeScorer(
        name=f"bm25-{tokenizer_name}",
        description=f"BM25 + {label}",
        signals=[
            WeightedSignal(Bm25Signal(index, tokenizer), weight=1.0),
        ],
    )


# ========== Hybrid: BM25 + 结构化加成 ==========
def make_hybrid(index: List[Dict], tokenizer_name: str = "jieba") -> CompositeScorer:
    """
    Hybrid 评分: BM25(主导) + 结构化信号(加成)
    这是原 V6 方案，现在允许切换 tokenizer
    """
    tokenizer = _build_tokenizer(tokenizer_name, index)
    label = "jieba" if tokenizer_name == "jieba" else "bigram"
    return CompositeScorer(
        name=f"hybrid-{tokenizer_name}",
        description=f"Hybrid: BM25({label}) + 结构化加成",
        signals=[
            WeightedSignal(Bm25Signal(index, tokenizer), weight=1.0),
            WeightedSignal(L4MatchSignal(), weight=1.0),
            WeightedSignal(DescMatchSignal(), weight=1.0),
            WeightedSignal(TableMatchSignal(), weight=1.0),
            WeightedSignal(ResidualMatchSignal(), weight=1.0),
        ],
    )


def _build_tokenizer(name: str, index: List[Dict]):
    if name == "jieba":
        tok = JiebaTokenizer()
        tok.load_dict_from_index(index)
        return tok
    elif name == "bigram":
        return CharBigramTokenizer()
    else:
        raise ValueError(f"未知的 tokenizer: {name}，可选: jieba, bigram")


# ========== 注册表 ==========
# preset_name -> (factory_function, needs_index)
PRESETS = {
    "v1-substring":   (lambda idx: make_v1_substring(), False),
    "v3-weighted":    (lambda idx: make_v3_weighted(), False),
    "v4-lcs":         (lambda idx: make_v4_lcs(), False),
    "bm25-jieba":     (lambda idx: make_bm25(idx, "jieba"), True),
    "bm25-bigram":    (lambda idx: make_bm25(idx, "bigram"), True),
    "hybrid-jieba":   (lambda idx: make_hybrid(idx, "jieba"), True),
    "hybrid-bigram":  (lambda idx: make_hybrid(idx, "bigram"), True),
}

PRESET_DESCRIPTIONS = {
    "v1-substring":   "V1 - 简单子串匹配",
    "v3-weighted":    "V3 - 表名+字段重合度加权",
    "v4-lcs":         "V4 - LCS + 表名残余",
    "bm25-jieba":     "BM25 + jieba 自然分词",
    "bm25-bigram":    "BM25 + 字符 bigram 分词",
    "hybrid-jieba":   "BM25(jieba) + 结构化加成 [推荐]",
    "hybrid-bigram":  "BM25(bigram) + 结构化加成",
}

DEFAULT_PRESET = "hybrid-jieba"


def build_preset(preset_name: str, index: List[Dict]) -> CompositeScorer:
    """根据 preset 名称构建 scorer"""
    if preset_name not in PRESETS:
        raise ValueError(
            f"未知的预设: {preset_name}。可选: {list(PRESETS.keys())}"
        )
    factory, _ = PRESETS[preset_name]
    return factory(index)
