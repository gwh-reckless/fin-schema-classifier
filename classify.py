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


def longest_common_substring(s1: str, s2: str) -> int:
    """计算两个字符串的最长公共子串长度"""
    if not s1 or not s2:
        return 0
    n, m = len(s1), len(s2)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    max_len = 0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if s1[i - 1] == s2[j - 1]:
                dp[i][j] = dp[i - 1][j - 1] + 1
                if dp[i][j] > max_len:
                    max_len = dp[i][j]
    return max_len


def lcs_with_position(s1: str, s2: str) -> tuple:
    """计算最长公共子串，返回 (长度, 公共子串)"""
    if not s1 or not s2:
        return 0, ""
    n, m = len(s1), len(s2)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    max_len = 0
    end_i = 0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if s1[i - 1] == s2[j - 1]:
                dp[i][j] = dp[i - 1][j - 1] + 1
                if dp[i][j] > max_len:
                    max_len = dp[i][j]
                    end_i = i
    substr = s1[end_i - max_len:end_i] if max_len > 0 else ""
    return max_len, substr


def get_residual(source: str, matched: str) -> str:
    """从 source 中移除 matched 子串，返回残余部分"""
    if not matched or matched not in source:
        return source
    return source.replace(matched, "", 1)


def clean_table_name(table_name: str) -> str:
    """清理表名，去除常见后缀"""
    name = table_name.strip()
    # 去除常见后缀（按长度从长到短）
    for suffix in ["信息表", "数据表", "明细表", "记录表", "信息", "表"]:
        if name.endswith(suffix) and len(name) > len(suffix):
            name = name[: -len(suffix)]
            break
    return name


def score_item(item: dict, field_name: str, table_name: str) -> tuple:
    """
    对单个数据项打分，返回 (总分, 匹配方式描述, 打分明细)
    - 表名维度 (0~50): 表名与分类路径的 LCS 匹配
    - 字段维度 (0~50): 字段名与 四级分类 + 说明 的匹配
    - 协同奖励 (0 或 20): 双维度都命中时
    """
    match_reasons = []
    breakdown = []  # 打分明细

    # ========== 维度1: 表名匹配 (0~50分) ==========
    table_score = 0.0
    table_detail = ""
    matched_substr = ""  # 表名中与分类匹配的公共子串
    if table_name:
        clean_table = clean_table_name(table_name)
        level_weights = {
            "一级分类": 30,
            "二级分类": 45,
            "三级分类": 50,
            "四级分类": 40,
        }
        best_level = None
        for level, weight in level_weights.items():
            cls_name = item[level]
            if not clean_table or not cls_name:
                continue
            lcs_len, lcs_str = lcs_with_position(clean_table, cls_name)
            if lcs_len >= 2:
                ratio = lcs_len / min(len(clean_table), len(cls_name))
                level_score = ratio * weight
                if level_score > table_score:
                    table_score = level_score
                    best_level = (level, cls_name, lcs_len, ratio, weight, lcs_str)
        if best_level:
            level, cls_name, lcs_len, ratio, weight, lcs_str = best_level
            matched_substr = lcs_str
            match_reasons.append(f"表名⇄{level}")
            table_detail = (f"表名\"{clean_table}\" vs {level}\"{cls_name}\": "
                            f"公共子串\"{lcs_str}\"({lcs_len}字), 比例{ratio:.2f} × 权重{weight} = {table_score:.1f}")
        else:
            table_detail = f"表名\"{clean_table}\" 未匹配任何分类"
    else:
        table_score = 15
        table_detail = "未提供表名，给中性分"
    breakdown.append(("表名维度", round(table_score, 1), 50, table_detail))

    # ========== 维度2: 字段名匹配 (0~50分) ==========
    # 2a. 与四级分类的匹配 (0~25分)
    l4 = item["四级分类"]
    l4_score = 0
    l4_detail = ""
    if field_name == l4:
        l4_score = 25
        l4_detail = f"字段名 = 四级分类\"{l4}\""
        match_reasons.append("字段=四级分类")
    elif field_name in l4:
        l4_score = 20
        l4_detail = f"字段\"{field_name}\" ⊂ 四级分类\"{l4}\""
        match_reasons.append("字段⊂四级分类")
    elif l4 in field_name:
        l4_score = 18
        l4_detail = f"四级分类\"{l4}\" ⊂ 字段\"{field_name}\""
        match_reasons.append("四级分类⊂字段")
    else:
        lcs = longest_common_substring(field_name, l4)
        if lcs >= 2:
            ratio = lcs / min(len(field_name), len(l4))
            l4_score = ratio * 15
            l4_detail = f"字段\"{field_name}\" vs 四级分类\"{l4}\": 公共{lcs}字, 比例{ratio:.2f} × 15 = {l4_score:.1f}"
            match_reasons.append(f"字段⇄四级分类(共{lcs}字)")
        else:
            l4_detail = f"字段\"{field_name}\" 与四级分类\"{l4}\"无公共子串"
    breakdown.append(("字段⇄四级分类", round(l4_score, 1), 25, l4_detail))

    # 2b. 与说明的匹配 (0~25分)
    desc = item["说明"]
    desc_score = 0
    desc_detail = ""
    if field_name in desc:
        desc_score = 25
        desc_detail = f"字段\"{field_name}\" ⊂ 说明"
        match_reasons.append("字段⊂说明")
    else:
        tokens = split_description(desc)
        best = None  # (score, detail, reason)
        for token in tokens:
            if token in field_name:
                ratio = len(token) / len(field_name)
                s = ratio * 22
                if not best or s > best[0]:
                    best = (s,
                            f"说明词\"{token}\" ⊂ 字段\"{field_name}\": 比例{ratio:.2f} × 22 = {s:.1f}",
                            f"说明词\"{token}\"⊂字段")
            elif field_name in token:
                ratio = len(field_name) / len(token)
                s = ratio * 22
                if not best or s > best[0]:
                    best = (s,
                            f"字段\"{field_name}\" ⊂ 说明词\"{token}\": 比例{ratio:.2f} × 22 = {s:.1f}",
                            f"字段⊂说明词\"{token}\"")
            else:
                lcs = longest_common_substring(token, field_name)
                if lcs >= 2:
                    ratio = lcs / max(len(token), len(field_name))
                    s = ratio * 15
                    if not best or s > best[0]:
                        best = (s,
                                f"字段\"{field_name}\" vs 说明词\"{token}\": 公共{lcs}字, 比例{ratio:.2f} × 15 = {s:.1f}",
                                f"字段⇄\"{token}\"(共{lcs}字)")
        if best:
            desc_score, desc_detail, reason = best
            match_reasons.append(reason)
        else:
            desc_detail = f"字段\"{field_name}\" 与说明任何词均无公共子串"
    breakdown.append(("字段⇄说明", round(desc_score, 1), 25, desc_detail))

    field_score = l4_score + desc_score

    # ========== 维度3: 表名残余辅助匹配 (0~15分) ==========
    # 将表名中未被分类吃掉的部分（残余）拿出来匹配四级分类和说明
    residual_score = 0
    residual_detail = ""
    residual = ""
    if table_name and matched_substr:
        clean_table = clean_table_name(table_name)
        residual = get_residual(clean_table, matched_substr)
        if len(residual) >= 2:
            # 残余部分与说明/四级分类匹配
            best_residual = None  # (score, detail)

            # 检查残余 vs 四级分类
            if residual in l4 or l4 in residual:
                s = 10
                best_residual = (s, f"表名残余\"{residual}\" ⊂ 四级分类\"{l4}\" 得{s}分")
            else:
                lcs_len, lcs_str = lcs_with_position(residual, l4)
                if lcs_len >= 2:
                    ratio = lcs_len / min(len(residual), len(l4))
                    s = ratio * 8
                    if not best_residual or s > best_residual[0]:
                        best_residual = (s, f"表名残余\"{residual}\" ⇄ 四级分类\"{l4}\": 公共\"{lcs_str}\" × 8 = {s:.1f}")

            # 检查残余 vs 说明
            if residual in desc:
                s = 15
                if not best_residual or s > best_residual[0]:
                    best_residual = (s, f"表名残余\"{residual}\" ⊂ 说明 得{s}分")
            else:
                desc_tokens = split_description(desc)
                for token in desc_tokens:
                    if residual == token:
                        s = 15
                        if not best_residual or s > best_residual[0]:
                            best_residual = (s, f"表名残余\"{residual}\" = 说明词\"{token}\" 得{s}分")
                    elif residual in token or token in residual:
                        s = 12
                        if not best_residual or s > best_residual[0]:
                            best_residual = (s, f"表名残余\"{residual}\" ⇄ 说明词\"{token}\" 得{s}分")
                    else:
                        lcs_len, lcs_str = lcs_with_position(residual, token)
                        if lcs_len >= 2:
                            ratio = lcs_len / max(len(residual), len(token))
                            s = ratio * 10
                            if not best_residual or s > best_residual[0]:
                                best_residual = (s, f"表名残余\"{residual}\" ⇄ 说明词\"{token}\": 公共\"{lcs_str}\" × 10 = {s:.1f}")

            if best_residual:
                residual_score, residual_detail = best_residual
                match_reasons.append(f"表名残余\"{residual}\"参与匹配")
            else:
                residual_detail = f"表名残余\"{residual}\" 未匹配四级分类和说明"
        else:
            residual_detail = "表名被分类完全吃掉，无残余"
    elif table_name and not matched_substr:
        residual_detail = "表名未匹配任何分类，跳过残余计算"
    else:
        residual_detail = "未提供表名"
    breakdown.append(("表名残余匹配", round(residual_score, 1), 15, residual_detail))

    # ========== 协同奖励: 双维度命中 +20 ==========
    synergy_bonus = 0
    synergy_detail = ""
    if table_name and table_score >= 10 and (field_score + residual_score) >= 5:
        synergy_bonus = 20
        synergy_detail = f"表名维度{table_score:.1f} ≥ 10 且 字段+残余维度{field_score + residual_score:.1f} ≥ 5"
        match_reasons.append("双维度命中+20")
    elif table_name:
        synergy_detail = f"表名维度{table_score:.1f} 或 字段+残余维度{field_score + residual_score:.1f} 未达标"
    breakdown.append(("双维度协同", synergy_bonus, 20, synergy_detail))

    total = round(table_score + field_score + residual_score + synergy_bonus, 1)
    reason_str = " + ".join(match_reasons) if match_reasons else "无直接匹配"
    return total, reason_str, breakdown


def match_field(field_name: str, table_name: str, index: list) -> list:
    """
    对所有数据项打分并排序，返回超过阈值的候选
    """
    MIN_SCORE = 20

    scored = []
    for item in index:
        score, reason, breakdown = score_item(item, field_name, table_name)
        if score >= MIN_SCORE:
            scored.append({
                "item": item,
                "score": score,
                "match_type": reason,
                "breakdown": breakdown,
            })

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:5]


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


def format_result(match: dict, rank: int) -> str:
    """格式化单条匹配结果"""
    item = match["item"]
    level = item["最低安全级别"]
    level_label = get_security_level_label(level)
    score = match.get("score", 0)
    breakdown = match.get("breakdown", [])

    lines = [
        f"  匹配方式: {match['match_type']}  |  总分: {score}分",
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

    # 打分明细
    if breakdown:
        lines.append(f"  📊 打分明细:")
        for name, got, full, detail in breakdown:
            lines.append(f"     • {name}: {got}/{full}分")
            if detail:
                lines.append(f"       └ {detail}")
        total = sum(b[1] for b in breakdown)
        lines.append(f"     ─────────────────")
        lines.append(f"     合计: {total}分")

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

    results = match_field(field_name, table_name, index)

    if not results:
        print(f"\n  ⚠ 未找到与 \"{field_name}\" 匹配的数据分类")
        print(f"  建议:")
        print(f"    - 尝试使用更通用的名称，如：个人基本概况信息、传统鉴别信息")
        print(f"    - 使用 --search <关键词> 进行搜索")
        print(f"    - 使用 --list 查看所有可用的数据项")
        return

    print(f"\n  找到 {len(results)} 条匹配结果（按相关度排序）:\n")
    for i, match in enumerate(results, 1):
        print(f"  [{i}]")
        print(format_result(match, i))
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
