"""汇总同题、同检查项、同轮的技能对照记录。只读输入文件，输出到终端。"""

import argparse
import csv
from collections import Counter, defaultdict


HEADERS = ["题目", "检查项", "轮次", "未启用", "启用"]
OUTCOMES = {
    ("通过", "通过"): "两组都过",
    ("未通过", "通过"): "只启用后通过",
    ("通过", "未通过"): "只未启用时通过",
    ("未通过", "未通过"): "两组都失败",
}
CATEGORIES = [*OUTCOMES.values(), "不完整"]
STATUSES = {"通过", "未通过", "待验", "未执行"}


def summarize(rows):
    seen = set()
    results = defaultdict(Counter)
    for line, values in enumerate(rows, start=2):
        if len(values) != len(HEADERS):
            raise ValueError(f"第 {line} 行应有五列")
        task, criterion, trial, baseline, with_skill = (v.strip() for v in values)
        if not task or not criterion or not trial:
            raise ValueError(f"第 {line} 行缺少题目、检查项或轮次")
        key = (task, criterion, trial)
        if key in seen:
            raise ValueError(f"第 {line} 行的题目、检查项和轮次重复")
        seen.add(key)
        if baseline not in STATUSES or with_skill not in STATUSES:
            raise ValueError(f"第 {line} 行判断无效，请填通过、未通过、待验或未执行")
        category = OUTCOMES.get((baseline, with_skill), "不完整")
        results[(task, criterion)][category] += 1
    if not results:
        raise ValueError("表中没有数据行")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", metavar="记录文件")
    args = parser.parse_args()
    try:
        with open(args.file, newline="", encoding="utf-8-sig") as source:
            rows = csv.reader(source, strict=True)
            if next(rows, None) != HEADERS:
                raise ValueError("请使用示例文件的五列表头")
            results = summarize(rows)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f"无法汇总：{error}\n")

    print("\t".join(["题目", "检查项", *CATEGORIES]))
    for (task, criterion), counts in results.items():
        print("\t".join([task, criterion, *(str(counts[c]) for c in CATEGORIES)]))


if __name__ == "__main__":
    main()
