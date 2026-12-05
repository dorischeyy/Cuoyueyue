"""读取一份中文任务单，检查依赖并列出可认领的工作。需要 Python 3.9+。"""

import argparse
from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
import sys


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def checked_tasks(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("任务单应是一份至少包含一项任务的列表。")
    tasks = {}
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"第{number}项应为一条任务记录。")
        for field in ("编号", "任务", "状态"):
            if not has_text(row.get(field)):
                raise ValueError(f"第{number}项缺少{field}。")
        code = row["编号"]
        if code in tasks:
            raise ValueError(f"编号重复：{code}")
        deps = row.get("依赖")
        if not isinstance(deps, list) or not all(has_text(dep) for dep in deps):
            raise ValueError(f"{code} 的依赖应填编号列表，无依赖时填 []。")
        if len(deps) != len(set(deps)):
            raise ValueError(f"{code} 的依赖中出现重复编号。")
        status = row["状态"]
        if status not in ("待认领", "进行中", "待验收", "已验收"):
            raise ValueError(f"{code} 的状态无法识别：{status}")
        if status == "进行中" and not has_text(row.get("负责人")):
            raise ValueError(f"{code} 已开始，请补负责人。")
        if status == "已验收" and not has_text(row.get("凭据")):
            raise ValueError(f"{code} 已验收，请补验收凭据。")
        tasks[code] = row

    for code, row in tasks.items():
        for dep in row["依赖"]:
            if dep not in tasks:
                raise ValueError(f"{code} 指向不存在的依赖：{dep}")
    try:
        TopologicalSorter({code: row["依赖"] for code, row in tasks.items()}).prepare()
    except CycleError as error:
        raise ValueError("有循环依赖：" + " → ".join(error.args[1])) from error
    return tasks


def classify(tasks):
    lines = []
    for code, row in tasks.items():
        waiting = [dep for dep in row["依赖"] if tasks[dep]["状态"] != "已验收"]
        status = row["状态"]
        if waiting and status != "待认领":
            raise ValueError(f"{code} 为{status}，上游尚未验收：{'、'.join(waiting)}")
        if waiting:
            label = "等待 " + "、".join(waiting)
        elif status == "待认领":
            label = "可认领"
        elif status == "进行中":
            label = "进行中，负责人 " + row["负责人"]
        else:
            label = status
        lines.append(f"{code} {row['任务']}　{label}")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("任务单", type=Path)
    path = parser.parse_args().任务单
    try:
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
        lines = classify(checked_tasks(rows))
    except (OSError, ValueError) as error:
        print(f"检查失败：{error}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
