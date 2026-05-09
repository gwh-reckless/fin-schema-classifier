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

import jieba
# 关闭 jieba 初始化日志
jieba.setLogLevel(60)


# 停用词：高频通用词，不参与打分
STOPWORDS = {
    "信息", "数据", "表", "字段", "管理", "业务", "类型",
    "基本", "相关", "一般", "综合", "普通", "主要", "包括",
    "以及", "其他", "等等", "等",
    # 单字噪声
    "的", "和", "与", "及", "或", "等", "号", "日", "月", "年",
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


def load_custom_dict(index: list) -> None:
    """
    从 level.json 提取专有词汇，加入 jieba 自定义词典
    注意：只加短的专有名词（2-4字），避免长复合词阻止子词匹配
    """
    custom_terms = set()

    for item in index:
        # 从说明中抽取短词作为候选
        desc = item.get("说明", "")
        for token in re.split(r'[，、；。：（）/\s,;:()]+', desc):
            token = token.strip()
            # 只收 2-4 字的短词，且不以"等"结尾
            if 2 <= len(token) <= 4 and not token.endswith("等"):
                custom_terms.add(token)

    # 手工加入业务高频专有名词（2-4字）
    domain_terms = [
        "反洗钱", "可疑交易", "黑名单", "白名单", "风险偏好",
        "信用卡", "借记卡", "准备金", "再贷款", "再贴现",
        "最低还款", "账户余额", "交易流水", "交易对手",
        "身份证", "身份鉴别", "生物特征",
        "指纹", "虹膜", "人脸", "声纹",
        "个人信贷", "企业信贷",
        "国库", "金银", "钞票",
        "代理人", "代收代付", "委托贷款",
        "托管业务", "投资银行",
        "再保险", "理赔", "核保", "保全",
        "信托产品", "信托合同",
    ]
    for t in domain_terms:
        custom_terms.add(t)

    for term in custom_terms:
        if term not in STOPWORDS:
            jieba.add_word(term, freq=10000)


def tokenize(text: str) -> list:
    """
    使用 jieba 分词；对过长的未登录词回退到 bigram
    例如:
      "反洗钱可疑交易表.黑名单类型" → ["反洗钱", "可疑交易", "黑名单", "类型"]
      (若 jieba 切不出来，则 bigram 兜底)
    """
    if not text:
        return []
    # 只保留中文、字母、数字
    clean = re.sub(r'[^\u4e00-\u9fff\w]+', '', text)
    if not clean:
        return []

    tokens = []
    for word in jieba.lcut(clean):
        word = word.strip()
        if not word:
            continue
        # 单字词：保留（IDF 会自行调节）
        if len(word) == 1:
            tokens.append(word)
        # 多字词：保留原词
        elif len(word) <= 6:
            tokens.append(word)
        else:
            # 超长未登录词回退 bigram
            for i in range(len(word) - 1):
                tokens.append(word[i:i + 2])
    return tokens


def build_bm25_index(index: list) -> dict:
    """
    为所有数据项构建 BM25 文档索引
    权重策略（通过重复次数放大主题词的 TF）:
      - 四级分类 × 4  (最具体，权重最大)
      - 三级分类 × 2  (主题继承)
      - 二级分类 × 1
      - 一级分类 × 1
      - 说明    × 2  (实际业务语义)
    返回:
      - docs: 每个文档的词频 Counter
      - df:   每个词的文档频率
      - N:    文档总数
      - avgdl:平均文档长度
    """
    docs = []
    df = Counter()
    for item in index:
        text = (
            (item["四级分类"] + " ") * 4 +
            (item["三级分类"] + " ") * 2 +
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
    混合打分: BM25(语义相关) + 结构化匹配(精确位置)
    - BM25 主导相关度排序（覆盖广度）
    - 结构化信号作为加权修正（覆盖精度）
    返回 (总分, 匹配方式描述, 打分明细)
    """
    match_reasons = []
    breakdown = []

    clean_table = clean_table_name(table_name) if table_name else ""

    # ========== 核心1: BM25 语义分 ==========
    field_tokens = tokenize(field_name)
    table_tokens = tokenize(clean_table) if clean_table else []
    # 字段名权重2倍，表名权重1倍
    query_tokens = field_tokens + field_tokens + table_tokens

    bm25, contributions = bm25_score(query_tokens, doc_idx, bm25_idx)

    # 查询词 IDF 展示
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
    idf_desc = "; ".join([f"\"{t}\"({src},IDF={idf})" for t, idf, src in query_terms_idf[:6]])
    breakdown.append(("查询词IDF(越高越稀有)", "-", "-", idf_desc or "无有效查询词"))

    if contributions:
        hit_desc = "; ".join([f"\"{t}\"(IDF={idf},TF={tf})→{contrib:.2f}分"
                              for t, idf, tf, contrib in contributions[:5]])
        breakdown.append(("BM25命中词贡献", round(bm25, 2), "-", hit_desc))
        top_terms = [c[0] for c in contributions[:3]]
        match_reasons.append(f"命中稀有词: {', '.join(top_terms)}")
    else:
        breakdown.append(("BM25命中词贡献", 0, "-", "未命中任何查询词"))

    l4 = item["四级分类"]
    desc = item["说明"]

    # ========== 结构化信号1: 字段 vs 四级分类 (最多+10) ==========
    l4_bonus = 0
    l4_detail = ""
    if field_name and l4:
        if field_name == l4:
            l4_bonus = 10
            l4_detail = f"字段名 = 四级分类\"{l4}\""
            match_reasons.append("字段=四级分类")
        elif field_name in l4:
            l4_bonus = 7
            l4_detail = f"字段\"{field_name}\" ⊂ 四级分类\"{l4}\""
            match_reasons.append("字段⊂四级分类")
        elif l4 in field_name:
            l4_bonus = 6
            l4_detail = f"四级分类\"{l4}\" ⊂ 字段\"{field_name}\""
        else:
            lcs_len, lcs_str = lcs_with_position(field_name, l4)
            if lcs_len >= 2:
                ratio = lcs_len / min(len(field_name), len(l4))
                l4_bonus = round(ratio * 4, 2)
                l4_detail = f"字段⇄四级分类 公共\"{lcs_str}\"({lcs_len}字) × 4 = {l4_bonus}"
    breakdown.append(("字段⇄四级分类加成", l4_bonus, 10, l4_detail or "无"))

    # ========== 结构化信号2: 字段 vs 说明 (最多+6) ==========
    desc_bonus = 0
    desc_detail = ""
    if field_name and desc:
        if field_name in desc:
            desc_bonus = 6
            desc_detail = f"字段\"{field_name}\" ⊂ 说明"
            match_reasons.append("字段⊂说明")
        else:
            desc_words = re.split(r'[，、。；：（）/\s,;:()]+', desc)
            best_lcs = 0
            best_word = ""
            best_str = ""
            for w in desc_words:
                w = w.strip()
                if len(w) < 2:
                    continue
                lcs_len, lcs_str = lcs_with_position(field_name, w)
                if lcs_len > best_lcs:
                    best_lcs = lcs_len
                    best_word = w
                    best_str = lcs_str
            if best_lcs >= 2:
                ratio = best_lcs / max(len(field_name), len(best_word))
                desc_bonus = round(ratio * 4, 2)
                desc_detail = f"字段⇄说明词\"{best_word}\" 公共\"{best_str}\"({best_lcs}字) × 4 = {desc_bonus}"
    breakdown.append(("字段⇄说明加成", desc_bonus, 6, desc_detail or "无"))

    # ========== 结构化信号3: 表名 vs 分类路径 LCS (最多+5) ==========
    table_bonus = 0
    table_detail = ""
    matched_substr = ""
    if clean_table:
        level_weights = {
            "一级分类": 2.5,
            "二级分类": 4.0,
            "三级分类": 5.0,
            "四级分类": 3.5,
        }
        best = None
        for level, weight in level_weights.items():
            cls_name = item[level]
            if not cls_name:
                continue
            lcs_len, lcs_str = lcs_with_position(clean_table, cls_name)
            if lcs_len >= 2:
                # 比例 = 公共长度 / max(表名,分类名长度)
                # 这样"客户=客户"得1.0分；"客户⊂客户服务信息"只得0.33
                ratio = lcs_len / max(len(clean_table), len(cls_name))
                s = ratio * weight
                if not best or s > best[0]:
                    best = (s, level, cls_name, lcs_len, lcs_str, weight, ratio)
        if best:
            table_bonus = round(best[0], 2)
            matched_substr = best[4]
            table_detail = (f"表名\"{clean_table}\" ⇄ {best[1]}\"{best[2]}\" "
                            f"公共\"{best[4]}\"({best[3]}字), 比例{best[6]:.2f} × {best[5]} = {table_bonus}")
            match_reasons.append(f"表名⇄{best[1]}")
    breakdown.append(("表名⇄分类加成", table_bonus, 5, table_detail or "无"))

    # ========== 结构化信号4: 表名残余 vs 说明 (最多+4) ==========
    residual_bonus = 0
    residual_detail = ""
    if clean_table and matched_substr:
        residual = get_residual(clean_table, matched_substr)
        if len(residual) >= 2:
            if residual in desc:
                residual_bonus = 4
                residual_detail = f"表名残余\"{residual}\" ⊂ 说明"
                match_reasons.append(f"残余\"{residual}\"⊂说明")
            elif residual in l4 or l4 in residual:
                residual_bonus = 3
                residual_detail = f"表名残余\"{residual}\" ⇄ 四级分类"
            else:
                desc_words = re.split(r'[，、。；：（）/\s,;:()]+', desc)
                best_r = 0
                best_rw = ""
                for w in desc_words:
                    w = w.strip()
                    if len(w) < 2:
                        continue
                    lcs_len, lcs_str = lcs_with_position(residual, w)
                    if lcs_len > best_r:
                        best_r = lcs_len
                        best_rw = w
                if best_r >= 2:
                    ratio = best_r / max(len(residual), len(best_rw))
                    residual_bonus = round(ratio * 3, 2)
                    residual_detail = f"表名残余\"{residual}\" ⇄ 说明词\"{best_rw}\" × 3 = {residual_bonus}"
    breakdown.append(("表名残余⇄说明加成", residual_bonus, 4, residual_detail or "无"))

    # ========== 汇总 ==========
    structural = l4_bonus + desc_bonus + table_bonus + residual_bonus
    total = round(bm25 + structural, 2)
    breakdown.append(("结构化加成合计", round(structural, 2), 25, f"BM25({bm25:.2f}) + 结构化({structural:.2f})"))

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
    # 先加载自定义词典，再构建 BM25 索引（保证分词一致）
    load_custom_dict(index)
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
