"""核对同一会话、币种和口径的一份逐笔明细。"""

import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation


def load_ledger(path):
    fields = "会话 币种 口径 记录类型 交互 编号 时间 金额".split()
    scope = None
    calls = {}
    snapshots = {}
    with open(path, encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != fields:
            raise ValueError("表头应与示例的八列一致")
        for row in reader:
            row_no = reader.line_num
            if None in row or None in row.values():
                raise ValueError(f"第 {row_no} 行的列数与表头不符")
            row = {key: value.strip() for key, value in row.items()}
            group = (row["会话"], row["币种"], row["口径"])
            if not all(group) or group[2] not in ("估算", "实扣"):
                raise ValueError(f"第 {row_no} 行须有会话、币种和明确的估算或实扣口径")
            if scope is not None and group != scope:
                raise ValueError("会话、币种或费用口径不同，请分开对账")
            scope = group
            try:
                at = datetime.fromisoformat(row["时间"].replace("Z", "+00:00"))
                if at.utcoffset() is None:
                    raise ValueError("缺时区")
                amount = Decimal(row["金额"]) if row["金额"] else None
                if amount is not None and (not amount.is_finite() or amount < 0):
                    raise ValueError("金额无效")
            except (ValueError, InvalidOperation) as exc:
                raise ValueError(f"第 {row_no} 行需填写带时区的时间和有效非负金额，未知金额留空") from exc
            record = row["编号"]
            if not record:
                raise ValueError(f"第 {row_no} 行缺编号")
            kind = row["记录类型"]
            if kind == "逐笔":
                item = (row["交互"], at, amount)
                if record in calls and item != calls[record]:
                    raise ValueError(f"编号 {record} 的两份逐笔记录冲突")
                calls[record] = item
            elif kind == "累计" and amount is not None and not row["交互"]:
                item = (at, amount)
                if record in snapshots and item != snapshots[record]:
                    raise ValueError(f"编号 {record} 的两份快照冲突")
                snapshots[record] = item
            else:
                raise ValueError(f"第 {row_no} 行须为逐笔，或为有金额且不指定交互的累计")
    if scope is None:
        raise ValueError("文件没有记录")
    return scope, calls, snapshots


def checked_snapshots(snapshots, opening):
    if opening is not None and opening not in snapshots:
        raise ValueError(f"找不到起点快照 {opening}，请核对编号")
    start = snapshots[opening][0] if opening is not None else None
    at_amount = {}
    for at, amount in snapshots.values():
        if start is not None and at < start:
            continue
        if at in at_amount and amount != at_amount[at]:
            raise ValueError(f"同一时刻快照金额冲突（{at.isoformat()}），请核对来源")
        at_amount[at] = amount
    points = sorted(at_amount.items())
    for previous, current in zip(points, points[1:]):
        if current[1] < previous[1]:
            raise ValueError(f"累计金额倒退（{current[0].isoformat()}），请核对重置或调整原因后分段")
    if opening is not None and len(points) < 2:
        raise ValueError("指定的起点没有更晚的快照，无法结算该区间")
    return points


def report(scope, calls, snapshots, opening=None):
    points = checked_snapshots(snapshots, opening)
    print("会话、币种及口径", *scope)
    if opening is not None:
        start_at, start_amount = points[0]
        end_at, _ = points[-1]
        print("开窗快照", opening, start_at.isoformat(), start_amount)
        calls = {
            record: item for record, item in calls.items()
            if start_at < item[1] <= end_at
        }
    by_request = defaultdict(dict)
    for record, (request, _, amount) in calls.items():
        by_request[request or "（待归属）"][record] = amount
    for request, records in by_request.items():
        known = [n for n in records.values() if n is not None]
        missing = [k for k, n in records.items() if n is None]
        print(request, "已知", sum(known) if known else "无金额证据", "缺项", "、".join(missing) or "无")
    if not snapshots:
        print("没有同口径快照，无法对账。")
        return
    latest, total = points[-1]
    print("最新快照", latest.isoformat(), total)
    target = total
    if opening is not None:
        target -= start_amount
        print("区间累计增量", target)
    covered = {k: amount for k, (_, at, amount) in calls.items() if at <= latest}
    known = [n for n in covered.values() if n is not None]
    if not known:
        if covered:
            print("截至快照有调用，但没有逐笔金额证据，差额待核。")
        else:
            print("截至快照没有逐笔金额证据，差额待核。")
        if opening is not None and target == 0:
            print("该区间累计净增为零，逐笔费用和调用情况仍应按记录判断。")
        return
    subtotal = sum(known)
    print("截至快照逐笔已知合计", subtotal, "差额", target - subtotal)
    if None in covered.values():
        print("快照范围内仍有缺价调用，差额归属待核。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", metavar="明细.csv")
    parser.add_argument("--起点快照", dest="opening", metavar="编号", help="开窗时的累计快照编号；末端取最后一份快照")
    args = parser.parse_args()
    try:
        report(*load_ledger(args.file), opening=args.opening)
    except (OSError, ValueError, csv.Error) as exc:
        sys.exit(str(exc))
