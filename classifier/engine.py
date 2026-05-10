"""Classifier 主控：协调数据、评分器和格式化输出"""
from typing import List, Optional, Union
from .data import load_rules, build_index, parse_input, get_security_level_label
from .scorers import (
    build_preset, DEFAULT_PRESET, PRESET_DESCRIPTIONS,
    Scorer, Match, CompositeScorer,
)
from .config_loader import load_scorer_from_config
from .formatter import ResultFormatter


class Classifier:
    """
    金融数据分级分类器
    支持三种方式指定 scorer:
      1. preset 名称字符串 (如 "hybrid-jieba")
      2. Scorer 实例
      3. JSON 配置文件路径 (以 .json 结尾的字符串)
    """

    def __init__(self, json_path: str,
                 scorer: Union[str, Scorer] = DEFAULT_PRESET,
                 top_n: int = 5):
        self.json_path = json_path
        self.top_n = top_n
        self.rules = load_rules(json_path)
        self.index = build_index(self.rules)
        self.scorer: Scorer = self._resolve_scorer(scorer)
        self.formatter = ResultFormatter()

    def _resolve_scorer(self, scorer: Union[str, Scorer]) -> Scorer:
        if isinstance(scorer, Scorer):
            return scorer
        if isinstance(scorer, str):
            # 以 .json 结尾 → 视为配置文件路径
            if scorer.endswith(".json"):
                return load_scorer_from_config(scorer, self.index)
            return build_preset(scorer, self.index)
        raise TypeError(
            f"scorer 必须是 preset 名称、.json 路径或 Scorer 实例，收到: {type(scorer)}"
        )

    @property
    def scorer_name(self) -> str:
        return getattr(self.scorer, "name", "custom")

    def switch_scorer(self, scorer: Union[str, Scorer]) -> None:
        """切换评分策略"""
        self.scorer = self._resolve_scorer(scorer)

    def classify(self, input_str: str) -> List[Match]:
        table_name, field_name = parse_input(input_str)
        return self.scorer.match(
            field_name=field_name,
            table_name=table_name,
            index=self.index,
            top_n=self.top_n,
        )

    def classify_and_print(self, input_str: str) -> None:
        table_name, field_name = parse_input(input_str)
        print(self.formatter.format_header(
            input_str, table_name, field_name, self.scorer_name
        ))
        matches = self.classify(input_str)
        print(self.formatter.format_results(matches))

    def list_all(self) -> None:
        l1 = l2 = l3 = ""
        print(f"\n金融业数据分级分类参考表 (JR/T 0197—2020)")
        print("=" * 60)
        for item in self.index:
            if item["一级分类"] != l1:
                l1 = item["一级分类"]
                print(f"\n【{l1}】")
                l2 = l3 = ""
            if item["二级分类"] != l2:
                l2 = item["二级分类"]
                print(f"  ├── {l2}")
                l3 = ""
            if item["三级分类"] != l3:
                l3 = item["三级分类"]
                print(f"  │   ├── {l3}")
            level_label = get_security_level_label(item["最低安全级别"])
            print(f"  │   │   ├── {item['四级分类']} [{level_label}]")

    def search(self, keyword: str) -> None:
        results = [
            item for item in self.index
            if keyword in item["四级分类"]
            or keyword in item["说明"]
            or keyword in item["三级分类"]
        ]
        print(f"\n搜索关键词: \"{keyword}\"")
        print(f"找到 {len(results)} 条结果:\n")
        for item in results:
            level_label = get_security_level_label(item["最低安全级别"])
            path = f"{item['一级分类']} > {item['二级分类']} > {item['三级分类']} > {item['四级分类']}"
            print(f"  • {path}")
            print(f"    安全级别: {level_label} | 说明: {item['说明']}")
            print()
