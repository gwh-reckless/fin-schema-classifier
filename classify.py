#!/usr/bin/env python3
"""
金融业数据分级分类命令行工具
基于 JR/T 0197—2020 附录A

用法:
    python classify.py <表名.字段名>
    python classify.py --search <关键词>
    python classify.py --list

示例:
    python classify.py 客户表.手机号
    python classify.py 用户.身份证号码
    python classify.py --search 密码
    python classify.py --list
"""

import json
import sys
import os
import re
from typing import Optional


def load_rules(json_path: str) -> list:
    """加载分级分类规则数据"""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["data"]


def build_index(rules: list) -> list:
    """构建扁平化的数据项索引，方便检索"""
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


def get_security_level_label(level: int) -> str:
    """获取安全级别的中文标签"""
    labels = {
        1: "1级（公开）",
        2: "2级（内部）",
        3: "3级（秘密）",
        4: "4级（机密）",
    }
    return labels.get(level, f"{level}级")


def split_description(desc: str) -> list:
    """将说明字段按标点符号拆分为词列表"""
    # 按中英文标点拆分
    tokens = re.split(r'[，、。；：（）/\s,;:()]+', desc)
    return [t.strip() for t in tokens if t.strip() and len(t.strip()) >= 2]


def match_field(field_name: str, index: list) -> list:
    """
    根据字段名模糊匹配数据项
    匹配策略：
    1. 精确匹配四级分类名称
    2. 字段名出现在说明中（输入是说明的子串）
    3. 说明中的词出现在字段名中（说明词是输入的子串，反向包含）
    4. 字段名与四级分类名称部分匹配
    5. 关键词拆分匹配说明
    """
    results = []

    # 1. 精确匹配
    for item in index:
        if field_name == item["四级分类"]:
            results.append({"item": item, "match_type": "精确匹配"})

    if results:
        return results

    # 2. 字段名出现在说明中（输入是说明的子串）
    for item in index:
        if field_name in item["说明"]:
            results.append({"item": item, "match_type": "说明匹配"})

    if results:
        return results

    # 3. 说明中的词出现在字段名中（反向包含）
    # 例如: 输入"手机号" 包含说明中的词"手机"
    for item in index:
        tokens = split_description(item["说明"])
        for token in tokens:
            if token in field_name:
                results.append({"item": item, "match_type": f"反向匹配(说明词\"{token}\"⊂输入)"})
                break

    if results:
        return results

    # 4. 部分匹配四级分类名称
    for item in index:
        if field_name in item["四级分类"] or item["四级分类"] in field_name:
            results.append({"item": item, "match_type": "模糊匹配"})

    if results:
        return results

    # 5. 关键词拆分匹配说明
    # 对于较长的字段名，尝试拆分后匹配
    keywords = extract_keywords(field_name)
    for item in index:
        for kw in keywords:
            if len(kw) >= 2 and kw in item["说明"]:
                results.append({"item": item, "match_type": f"关键词匹配({kw})"})
                break

    return results


def extract_keywords(text: str) -> list:
    """从字段名中提取关键词"""
    # 去除常见的表名前缀/后缀
    noise_words = ["信息", "数据", "表", "字段", "编号", "号码", "类型", "状态"]
    keywords = []

    # 按常见分隔符拆分
    parts = re.split(r'[_\-\s]', text)
    for part in parts:
        if part and part not in noise_words and len(part) >= 2:
            keywords.append(part)

    # 如果没有分隔符，直接用原文
    if not keywords and len(text) >= 2:
        keywords.append(text)

    return keywords


def format_result(match: dict) -> str:
    """格式化单条匹配结果"""
    item = match["item"]
    level = item["最低安全级别"]
    level_label = get_security_level_label(level)

    lines = [
        f"  匹配方式: {match['match_type']}",
        f"  ┌─────────────────────────────────────────────",
        f"  │ 一级分类: {item['一级分类']}",
        f"  │ 二级分类: {item['二级分类']}",
        f"  │ 三级分类: {item['三级分类']}",
        f"  │ 四级分类: {item['四级分类']}",
        f"  ├─────────────────────────────────────────────",
        f"  │ 分类路径: {item['一级分类']} > {item['二级分类']} > {item['三级分类']} > {item['四级分类']}",
        f"  │ 最低安全级别: {level_label}",
        f"  │ 说明: {item['说明']}",
        f"  └─────────────────────────────────────────────",
    ]
    return "\n".join(lines)


def classify(input_str: str, index: list) -> None:
    """对输入进行分类"""
    # 解析输入: 表名.字段名
    parts = input_str.split(".", 1)
    if len(parts) == 2:
        table_name, field_name = parts[0].strip(), parts[1].strip()
    else:
        table_name = ""
        field_name = input_str.strip()

    print(f"\n{'='*50}")
    if table_name:
        print(f"  输入: {table_name}.{field_name}")
        print(f"  表名: {table_name}")
        print(f"  字段: {field_name}")
    else:
        print(f"  输入: {field_name}")
    print(f"{'='*50}")

    results = match_field(field_name, index)

    if not results:
        print(f"\n  ⚠ 未找到与 \"{field_name}\" 匹配的数据分类")
        print(f"  建议:")
        print(f"    - 尝试使用更通用的名称，如：个人基本概况信息、传统鉴别信息")
        print(f"    - 使用 --search <关键词> 进行搜索")
        print(f"    - 使用 --list 查看所有可用的数据项")
        return

    print(f"\n  找到 {len(results)} 条匹配结果:\n")
    for i, match in enumerate(results, 1):
        print(f"  [{i}]")
        print(format_result(match))
        print()


def search_items(keyword: str, index: list) -> None:
    """搜索数据项"""
    results = []
    for item in index:
        if (keyword in item["四级分类"] or
            keyword in item["说明"] or
            keyword in item["三级分类"]):
            results.append(item)

    print(f"\n搜索关键词: \"{keyword}\"")
    print(f"找到 {len(results)} 条结果:\n")

    for item in results:
        level_label = get_security_level_label(item["最低安全级别"])
        path = f"{item['一级分类']} > {item['二级分类']} > {item['三级分类']} > {item['四级分类']}"
        print(f"  • {path}")
        print(f"    安全级别: {level_label} | 说明: {item['说明']}")
        print()


def list_all(index: list) -> None:
    """列出所有数据项"""
    current_l1 = ""
    current_l2 = ""
    current_l3 = ""

    print(f"\n金融业数据分级分类参考表 (JR/T 0197—2020)")
    print(f"{'='*60}\n")

    for item in index:
        if item["一级分类"] != current_l1:
            current_l1 = item["一级分类"]
            print(f"\n【{current_l1}】")
            current_l2 = ""
            current_l3 = ""

        if item["二级分类"] != current_l2:
            current_l2 = item["二级分类"]
            print(f"  ├── {current_l2}")
            current_l3 = ""

        if item["三级分类"] != current_l3:
            current_l3 = item["三级分类"]
            print(f"  │   ├── {current_l3}")

        level_label = get_security_level_label(item["最低安全级别"])
        print(f"  │   │   ├── {item['四级分类']} [{level_label}]")


def interactive_mode(index: list) -> None:
    """交互模式"""
    print("\n" + "="*50)
    print("  金融业数据分级分类工具")
    print("  基于 JR/T 0197—2020 附录A")
    print("="*50)
    print("\n  输入格式: 表名.字段名 (如: 客户表.手机号)")
    print("  命令:")
    print("    search <关键词>  - 搜索数据项")
    print("    list             - 列出所有数据项")
    print("    help             - 显示帮助")
    print("    quit/exit        - 退出")
    print()

    while True:
        try:
            user_input = input("  > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  再见！")
            break

        if not user_input:
            continue

        if user_input.lower() in ("quit", "exit", "q"):
            print("  再见！")
            break
        elif user_input.lower() == "help":
            print("\n  输入格式: 表名.字段名")
            print("  示例: 客户表.手机号, 用户.身份证号码, 账户.余额")
            print("  命令: search <关键词>, list, quit\n")
        elif user_input.lower() == "list":
            list_all(index)
        elif user_input.lower().startswith("search "):
            keyword = user_input[7:].strip()
            if keyword:
                search_items(keyword, index)
        else:
            classify(user_input, index)


def main():
    # 确定 level.json 路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(script_dir, "level.json")

    if not os.path.exists(json_path):
        print(f"错误: 找不到规则文件 {json_path}")
        sys.exit(1)

    rules = load_rules(json_path)
    index = build_index(rules)

    # 命令行参数处理
    if len(sys.argv) == 1:
        # 无参数，进入交互模式
        interactive_mode(index)
    elif sys.argv[1] == "--search" and len(sys.argv) >= 3:
        keyword = " ".join(sys.argv[2:])
        search_items(keyword, index)
    elif sys.argv[1] == "--list":
        list_all(index)
    elif sys.argv[1] in ("--help", "-h"):
        print(__doc__)
    else:
        # 直接分类
        input_str = " ".join(sys.argv[1:])
        classify(input_str, index)


if __name__ == "__main__":
    main()
