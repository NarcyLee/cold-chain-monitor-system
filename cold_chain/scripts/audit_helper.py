"""审计辅助脚本：检查操作日志是否覆盖关键行为，统计越权拦截记录。

按需运行，不驻留；只读日志，不修改任何业务数据。越权访问（1003/3008/5005）
由后端写入 operation_type=forbidden_access 日志，本脚本负责汇总核查。
"""

import argparse
from collections import Counter

from model import log_model

# 必须留痕的关键操作类型（FR-01～FR-08）
REQUIRED_OPERATIONS = (
    "login",
    "create_batch",
    "inbound",
    "outbound",
    "confirm_alarm",
    "quality_check",
)


def collect_logs(page_size=500):
    """读取最近若干条操作日志。"""
    return log_model.query_logs({}, 1, page_size)


def count_by_type(logs):
    """按操作类型统计日志条数。"""
    return dict(Counter(row.get("operation_type") for row in logs))


def count_forbidden_access(logs):
    """统计越权拦截日志条数。"""
    return sum(1 for row in logs if row.get("operation_type") == "forbidden_access")


def missing_required_operations(logs, required=REQUIRED_OPERATIONS):
    """列出尚未留痕的关键操作类型。"""
    present = {row.get("operation_type") for row in logs}
    return [item for item in required if item not in present]


def build_report(logs, required=REQUIRED_OPERATIONS):
    """生成审计报告：总数、分类计数、越权数、缺失关键操作与完整标记。"""
    counts = count_by_type(logs)
    missing = missing_required_operations(logs, required)
    return {
        "total": len(logs),
        "operation_counts": counts,
        "forbidden_count": count_forbidden_access(logs),
        "missing_required": missing,
        "complete": not missing,
    }


def main(argv=None):
    """命令行入口：python -m scripts.audit_helper --page-size 500。"""
    parser = argparse.ArgumentParser(description="检查操作日志完整性")
    parser.add_argument("--page-size", type=int, default=500, help="读取日志条数")
    args = parser.parse_args(argv)

    report = build_report(collect_logs(args.page_size))
    print(
        "审计完成：日志 %d 条，越权拦截 %d 条，缺失关键操作 %s"
        % (report["total"], report["forbidden_count"], report["missing_required"])
    )
    return report


if __name__ == "__main__":
    main()
