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
import math
from collections import Counter
from typing import Optional


# 停用词：高频通用词，不参与打分
STOPWORDS = {
    "信息", "数据", "表", "字段", "管理", "业务", "类型",
    "基本", "相关", "一般", "综合", "普通", "主要", "包括",
    "以及", "其他", "等等",
}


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


def tokenize(text: str) -> list:
    """
    中文字符级 bigram 分词
    例如 "反洗钱可疑交易" → ["反洗", "洗钱", "钱可", "可疑", "疑交", "交易"]
    过滤标点和空白
    """
    if not text:
        return []
    # 只保留中文、英文、数字
    clean = re.sub(r'[^\u4e00-\u9fff\w]+', '', text)
    if len(clean) < 2:
        return [clean] if clean else []
    tokens = []
    # bigram
    for i in range(len(clean) - 1):
        tokens.append(clean[i:i + 2])
    # 单字也保留一份（给短查询兜底），但权重由 IDF 自动调节
    return tokens


def build_bm25_index(index: list) -> dict:
    """
    为所有数据项构建 BM25 文档索引
    每条数据项作为一个文档，文档内容 = 四级分类(权重3) + 三级分类 + 二级分类 + 一级分类 + 说明(权重2)
    返回:
      - docs: 每个文档的词频 Counter
      - df:   每个词的文档频率
      - N:    文档总数
      - avgdl:平均文档长度
    """
    docs = []
    df = Counter()
    for item in index:
        # 加权拼接：四级分类最重要，重复3次；说明重复2次
        text = (
            (item["四级分类"] + " ") * 3 +
            item["三级分类"] + " " +
            item["二级分类"] + " " +
            item["一级分类"] + " " +
            (item["说明"] + " ") * 2
        )
        tokens = tokenize(text)
        tf = Counter(tokens)
        docs.append(tf)
        for term in tf.keys():
            df[term] += 1

    N = len(docs)
    avgdl = sum(sum(d.values()) for d in docs) / max(N, 1)

    return {
        "docs": docs,
        "df": df,
        "N": N,
        "avgdl": avgdl,
    }


def compute_idf(term: str, bm25_idx: dict) -> float:
    """
    计算词的 IDF (Inverse Document Frequency)
    使用 BM25 的 IDF 公式: ln((N - df + 0.5) / (df + 0.5) + 1)
    df 越小，IDF 越大，稀有词权重越高
    """
    df = bm25_idx["df"].get(term, 0)
    N = bm25_idx["N"]
    return math.log((N - df + 0.5) / (df + 0.5) + 1)


def bm25_score(query_tokens: list, doc_idx: int, bm25_idx: dict,
               k1: float = 1.5, b: float = 0.75) -> tuple:
    """
    计算查询与第 doc_idx 个文档的 BM25 分数
    返回 (总分, 每个词的贡献明细)
    """
    tf = bm25_idx["docs"][doc_idx]
    dl = sum(tf.values())
    avgdl = bm25_idx["avgdl"]

    score = 0.0
    contributions = []  # [(term, idf, tf_in_doc, contribution)]
    # 查询词去重但保留各词独立贡献
    seen_terms = set()
    for term in query_tokens:
        if term in seen_terms:
            continue
        seen_terms.add(term)
        if term in STOPWORDS:
            continue
        idf = compute_idf(term, bm25_idx)
        f = tf.get(term, 0)
        if f == 0:
            continue
        # BM25 核心公式
        contrib = idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * dl / avgdl))
        score += contrib
        contributions.append((term, round(idf, 2), f, round(contrib, 2)))

    # 按贡献排序，展示时更直观
    contributions.sort(key=lambda x: x[3], reverse=True)
    return score, contributions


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


def score_item(item: dict, doc_idx: int, field_name: str, table_name: str,
               bm25_idx: dict) -> tuple:
    """
    基于 BM25 的相关度打分
    查询构造: 字段名 + 表名(去后缀)，字段名权重更高（重复2次）
    返回 (总分, 匹配方式描述, 打分明细)
    """
    match_reasons = []
    breakdown = []

    clean_table = clean_table_name(table_name) if table_name else ""

    # 构造查询 tokens：字段名贡献2倍，表名贡献1倍
    field_tokens = tokenize(field_name)
    table_tokens = tokenize(clean_table) if clean_table else []
    # 字段名重复一次，加强字段权重
    query_tokens = field_tokens + field_tokens + table_tokens

    # 核心: BM25 分数
    bm25, contributions = bm25_score(query_tokens, doc_idx, bm25_idx)

    # 展示查询词的 IDF（让用户看到哪些词是"稀有"词）
    query_terms_idf = []
    seen = set()
    for t in field_tokens + table_tokens:
        if t in seen or t in STOPWORDS:
            continue
        seen.add(t)
        idf = compute_idf(t, bm25_idx)
        source = "字段" if t in field_tokens else "表名"
        query_terms_idf.append((t, round(idf, 2), source))
    query_terms_idf.sort(key=lambda x: x[1], reverse=True)

    # breakdown: 查询词 IDF 分布
    idf_desc = "; ".join([f"\"{t}\"({src},IDF={idf})" for t, idf, src in query_terms_idf[:6]])
    breakdown.append(("查询词IDF(越高越稀有)", "-", "-", idf_desc or "无有效查询词"))

    # breakdown: 命中词贡献
    if contributions:
        hit_desc = "; ".join([f"\"{t}\"(IDF={idf},TF={tf})→{contrib:.2f}分"
                              for t, idf, tf, contrib in contributions[:5]])
        breakdown.append(("BM25命中词贡献", round(bm25, 2), "-", hit_desc))
        # 把贡献最大的词放进 match_reasons
        top_terms = [c[0] for c in contributions[:3]]
        match_reasons.append(f"命中稀有词: {', '.join(top_terms)}")
    else:
        breakdown.append(("BM25命中词贡献", 0, "-", "未命中任何查询词"))

    # 加成1: 字段名 = 四级分类 (精确匹配，直接奖励)
    exact_bonus = 0
    exact_detail = ""
    l4 = item["四级分类"]
    if field_name == l4:
        exact_bonus = 5.0
        exact_detail = f"字段名 = 四级分类\"{l4}\" +5"
        match_reasons.append("字段=四级分类")
    elif field_name and field_name in l4:
        exact_bonus = 2.0
        exact_detail = f"字段 ⊂ 四级分类\"{l4}\" +2"
    elif l4 and l4 in field_name:
        exact_bonus = 1.5
        exact_detail = f"四级分类\"{l4}\" ⊂ 字段 +1.5"
    breakdown.append(("精确匹配加成", exact_bonus, 5, exact_detail or "无"))

    total = round(bm25 + exact_bonus, 2)
    reason_str = " + ".join(match_reasons) if match_reasons else "BM25低分"
    return total, reason_str, breakdown


def match_field(field_name: str, table_name: str, index: list, bm25_idx: dict) -> list:
    """
    BM25 打分并排序，返回 Top-N
    """
    MIN_SCORE = 0.5

    scored = []
    for i, item in enumerate(index):
        score, reason, breakdown = score_item(item, i, field_name, table_name, bm25_idx)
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
            if full == "-":
                lines.append(f"     • {name}: {got}")
            else:
                lines.append(f"     • {name}: {got}/{full}分")
            if detail:
                lines.append(f"       └ {detail}")
        lines.append(f"     ─────────────────")
        lines.append(f"     BM25总分: {score}")

    return "\n".join(lines)


def classify(input_str: str, index: list, bm25_idx: dict) -> None:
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

    results = match_field(field_name, table_name, index, bm25_idx)

    if not results:
        print(f"\n  ⚠ 未找到与 \"{field_name}\" 匹配的数据分类")
        print(f"  建议:")
        print(f"    - 尝试使用更通用的名称，如：个人基本概况信息、传统鉴别信息")
        print(f"    - 使用 --search <关键词> 进行搜索")
        print(f"    - 使用 --list 查看所有可用的数据项")
        return

    print(f"\n  找到 {len(results)} 条匹配结果（BM25相关度排序）:\n")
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


def interactive_mode(index: list, bm25_idx: dict) -> None:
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
            classify(user_input, index, bm25_idx)


def main():
    # 确定 level.json 路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(script_dir, "level.json")

    if not os.path.exists(json_path):
        print(f"错误: 找不到规则文件 {json_path}")
        sys.exit(1)

    rules = load_rules(json_path)
    index = build_index(rules)
    bm25_idx = build_bm25_index(index)

    # 命令行参数处理
    if len(sys.argv) == 1:
        # 无参数，进入交互模式
        interactive_mode(index, bm25_idx)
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
        classify(input_str, index, bm25_idx)


if __name__ == "__main__":
    main()
