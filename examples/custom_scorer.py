"""
自定义评分器示例

演示如何组合 Signal 并调整权重，构造满足特定偏好的评分器。
"""
import os
import sys

# 让脚本无需安装即可 import 项目
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from classifier import (
    Classifier, CompositeScorer, WeightedSignal, build_index, load_rules,
)
from classifier.signals import (
    Bm25Signal, L4MatchSignal, DescMatchSignal,
    TableMatchSignal, ResidualMatchSignal,
)
from classifier.signals.l4_match import L4MatchConfig
from classifier.signals.table_match import TableMatchConfig
from classifier.tokenizer import JiebaTokenizer


def build_bm25_heavy(index):
    """BM25 权重加倍，让稀有词更主导排序"""
    tok = JiebaTokenizer()
    tok.load_dict_from_index(index)
    return CompositeScorer(
        name="bm25-heavy",
        description="BM25×2 + 结构化信号×0.5",
        signals=[
            WeightedSignal(Bm25Signal(index, tok), weight=2.0),
            WeightedSignal(L4MatchSignal(), weight=0.5),
            WeightedSignal(DescMatchSignal(), weight=0.5),
            WeightedSignal(TableMatchSignal(), weight=0.5),
        ],
    )


def build_struct_heavy(index):
    """结构化信号加倍，弱化 BM25，适合字段名和分类名高度对齐的场景"""
    tok = JiebaTokenizer()
    tok.load_dict_from_index(index)
    return CompositeScorer(
        name="struct-heavy",
        description="BM25×0.5 + 结构化信号×2",
        signals=[
            WeightedSignal(Bm25Signal(index, tok), weight=0.5),
            WeightedSignal(
                L4MatchSignal(L4MatchConfig(
                    max_score=15, exact_score=15, field_in_l4=12,
                )),
                weight=2.0,
            ),
            WeightedSignal(DescMatchSignal(), weight=2.0),
            WeightedSignal(
                TableMatchSignal(TableMatchConfig(
                    max_score=10,
                    level_weights={"一级分类": 5, "二级分类": 7, "三级分类": 10, "四级分类": 7},
                )),
                weight=2.0,
            ),
        ],
    )


def build_no_table(index):
    """不使用表名信息，只看字段名本身。适合表名噪声大的场景"""
    tok = JiebaTokenizer()
    tok.load_dict_from_index(index)
    return CompositeScorer(
        name="field-only",
        description="仅字段匹配，忽略表名",
        signals=[
            WeightedSignal(Bm25Signal(index, tok, table_weight=0), weight=1.0),
            WeightedSignal(L4MatchSignal(), weight=1.0),
            WeightedSignal(DescMatchSignal(), weight=1.0),
        ],
    )


def main():
    json_path = os.path.join(os.path.dirname(__file__), "..", "level.json")
    classifier = Classifier(json_path)
    index = classifier.index

    test_cases = [
        "客户表.手机号",
        "反洗钱可疑交易表.黑名单类型",
        "信用卡信息表.最低还款额",
    ]

    for scorer_builder in [build_bm25_heavy, build_struct_heavy, build_no_table]:
        print(f"\n\n{'#' * 60}")
        scorer = scorer_builder(index)
        print(f"# {scorer.name}: {scorer.description}")
        print(f"{'#' * 60}")
        classifier.switch_scorer(scorer)
        for case in test_cases:
            matches = classifier.classify(case)
            print(f"\n[{case}]")
            for i, m in enumerate(matches[:3], 1):
                path = f"{m.item['一级分类']}>{m.item['二级分类']}>{m.item['三级分类']}>{m.item['四级分类']}"
                print(f"  {i}. [{m.score:6.2f}] {path}")


if __name__ == "__main__":
    main()
