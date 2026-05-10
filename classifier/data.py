"""数据加载与索引构建"""
import json
from typing import List, Dict


def load_rules(json_path: str) -> list:
    """加载 JR/T 0197—2020 分级分类规则文件"""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["data"]


def build_index(rules: list) -> List[Dict]:
    """把嵌套的分类规则展平为数据项列表"""
    index = []
    for category in rules:
        level1 = category["一级分类"]
        level2 = category["二级分类"]
        level3 = category["三级分类"]
        for item in category["数据项"]:
            index.append({
                "一级分类": level1,
                "二级分类": level2,
                "三级分类": level3,
                "四级分类": item["名称"],
                "说明": item["说明"],
                "最低安全级别": item["最低安全级别"],
            })
    return index


def parse_input(input_str: str) -> tuple:
    """解析 '表名.字段名' 为 (table_name, field_name)"""
    parts = input_str.split(".", 1)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    return "", input_str.strip()


def get_security_level_label(level: int) -> str:
    """获取安全级别的中文标签"""
    labels = {
        1: "1级（公开）",
        2: "2级（内部）",
        3: "3级（秘密）",
        4: "4级（机密）",
    }
    return labels.get(level, f"{level}级")
