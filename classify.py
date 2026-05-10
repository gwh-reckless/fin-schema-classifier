#!/usr/bin/env python3
"""
金融业数据分级分类命令行工具
基于 JR/T 0197—2020 附录A

用法:
    python classify.py <表名.字段名>
    python classify.py --scorer v4-lcs <表名.字段名>
    python classify.py --config my_scorer.json <表名.字段名>
    python classify.py --search <关键词>
    python classify.py --list
    python classify.py --scorers

示例:
    python classify.py 客户表.手机号
    python classify.py --scorer hybrid-bigram 客户表.手机号
    python classify.py --config scorers/bm25_heavy.json 客户表.手机号
    python classify.py --search 密码
"""
import os
import sys
import argparse

from classifier import Classifier, PRESET_DESCRIPTIONS, DEFAULT_PRESET


def print_available_scorers():
    print("\n可用的评分方案:")
    for name, desc in PRESET_DESCRIPTIONS.items():
        marker = " (默认)" if name == DEFAULT_PRESET else ""
        print(f"  {name:18}{marker:9}  — {desc}")
    print()
    print("说明:")
    print("  - 所有 scorer 都是由 Signal 组合而成")
    print("  - 可以在 Python 中 import CompositeScorer 自由组合自己的方案")


def interactive_mode(classifier: Classifier) -> None:
    print("\n" + "=" * 50)
    print("  金融业数据分级分类工具")
    print("  基于 JR/T 0197—2020 附录A")
    print(f"  当前评分方案: {classifier.scorer_name}")
    print("=" * 50)
    print("\n  输入格式: 表名.字段名 (如: 客户表.手机号)")
    print("  命令:")
    print("    search <关键词>   - 搜索数据项")
    print("    list              - 列出所有数据项")
    print("    use <scorer>      - 切换评分方案")
    print("    scorers           - 列出可用评分方案")
    print("    help              - 显示帮助")
    print("    quit/exit         - 退出")
    print()

    while True:
        try:
            user_input = input(f"  [{classifier.scorer_name}] > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  再见!")
            break

        if not user_input:
            continue

        lo = user_input.lower()
        if lo in ("quit", "exit", "q"):
            print("  再见!")
            break
        elif lo == "help":
            print("\n  输入格式: 表名.字段名 (如: 客户表.手机号)")
            print("  命令: search <关键词>, list, use <scorer>, scorers, quit\n")
        elif lo == "list":
            classifier.list_all()
        elif lo == "scorers":
            print_available_scorers()
        elif lo.startswith("use "):
            name = user_input[4:].strip()
            try:
                classifier.switch_scorer(name)
                print(f"  已切换到: {name}")
            except (ValueError, TypeError) as e:
                print(f"  ⚠ {e}")
        elif lo.startswith("search "):
            kw = user_input[7:].strip()
            if kw:
                classifier.search(kw)
        else:
            classifier.classify_and_print(user_input)


def main():
    parser = argparse.ArgumentParser(
        description="金融业数据分级分类工具 (JR/T 0197—2020)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例: python classify.py --scorer hybrid-bigram 客户表.手机号",
    )
    parser.add_argument("query", nargs="*", help="表名.字段名")
    parser.add_argument(
        "--scorer", default=DEFAULT_PRESET,
        choices=list(PRESET_DESCRIPTIONS.keys()),
        help=f"评分方案 (默认: {DEFAULT_PRESET})",
    )
    parser.add_argument(
        "--config", metavar="PATH",
        help="从 JSON 配置文件加载 scorer (优先于 --scorer)",
    )
    parser.add_argument("--top", type=int, default=5, help="返回前 N 条 (默认: 5)")
    parser.add_argument("--list", action="store_true", help="列出所有数据项")
    parser.add_argument("--search", metavar="KEYWORD", help="关键词搜索")
    parser.add_argument("--scorers", action="store_true", help="列出所有评分方案")

    args = parser.parse_args()

    if args.scorers:
        print_available_scorers()
        return

    json_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "level.json")
    if not os.path.exists(json_path):
        print(f"错误: 找不到规则文件 {json_path}")
        sys.exit(1)

    # --config 优先
    scorer_arg = args.config if args.config else args.scorer
    classifier = Classifier(json_path, scorer=scorer_arg, top_n=args.top)

    if args.list:
        classifier.list_all()
    elif args.search:
        classifier.search(args.search)
    elif args.query:
        classifier.classify_and_print(" ".join(args.query))
    else:
        interactive_mode(classifier)


if __name__ == "__main__":
    main()
