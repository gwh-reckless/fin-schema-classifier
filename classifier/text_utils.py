"""文本处理工具：LCS、表名清理、残余提取"""
from typing import Tuple


def longest_common_substring(s1: str, s2: str) -> int:
    """最长公共子串长度"""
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


def lcs_with_substring(s1: str, s2: str) -> Tuple[int, str]:
    """最长公共子串 (长度, 子串)"""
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
    return max_len, (s1[end_i - max_len:end_i] if max_len > 0 else "")


def clean_table_name(table_name: str) -> str:
    """清理表名后缀"""
    name = (table_name or "").strip()
    for suffix in ["信息表", "数据表", "明细表", "记录表", "信息", "表"]:
        if name.endswith(suffix) and len(name) > len(suffix):
            name = name[:-len(suffix)]
            break
    return name


def get_residual(source: str, matched: str) -> str:
    """从 source 中移除 matched 子串返回残余"""
    if not matched or matched not in source:
        return source
    return source.replace(matched, "", 1)
