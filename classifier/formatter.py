"""输出格式化"""
from typing import List
from .scorers.base import Match
from .data import get_security_level_label


class ResultFormatter:
    """统一格式化匹配结果"""

    def format_header(self, input_str: str, table_name: str, field_name: str,
                      scorer_name: str) -> str:
        lines = ["=" * 50]
        if table_name:
            lines.append(f"  输入: {table_name}.{field_name}")
            lines.append(f"  表名: {table_name}  |  字段: {field_name}")
        else:
            lines.append(f"  输入: {field_name}")
        lines.append(f"  评分方案: {scorer_name}")
        lines.append("=" * 50)
        return "\n".join(lines)

    def format_match(self, match: Match, rank: int) -> str:
        item = match.item
        level_label = get_security_level_label(item["最低安全级别"])

        lines = [
            f"  [{rank}] 匹配方式: {match.match_type}  |  总分: {match.score}",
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

        if match.breakdown:
            lines.append("  📊 打分明细:")
            for sd in match.breakdown:
                if sd.full is None:
                    lines.append(f"     • {sd.name}: {sd.got}")
                else:
                    lines.append(f"     • {sd.name}: {sd.got}/{sd.full}")
                if sd.detail:
                    lines.append(f"       └ {sd.detail}")
            lines.append(f"     ─────────────────")
            lines.append(f"     总分: {match.score}")
        return "\n".join(lines)

    def format_results(self, matches: List[Match]) -> str:
        if not matches:
            return (
                "\n  ⚠ 未找到匹配的数据分类\n"
                "  建议: 尝试使用更通用的名称，或用 --list 查看所有可用数据项\n"
            )
        lines = [f"\n  找到 {len(matches)} 条匹配结果（按相关度排序）:\n"]
        for i, m in enumerate(matches, 1):
            lines.append(self.format_match(m, i))
            lines.append("")
        return "\n".join(lines)
