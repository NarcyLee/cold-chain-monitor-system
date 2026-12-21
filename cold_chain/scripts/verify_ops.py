"""运维校验脚本：检查配置、表结构与种子数据完整性，输出校验报告。

按需运行、只读校验，不修改数据、不启动服务、不驻留。任何失败项以 ok=False
返回，便于部署后人工确认。
"""

import argparse

from config.config import validate_config
from model.db import execute_query

# 数据库设计文档表 2 定义的 11 张表
EXPECTED_TABLES = (
    "t_user",
    "t_operation_log",
    "t_cold_storage",
    "t_vehicle",
    "t_batch",
    "t_transfer_record",
    "t_env_data",
    "t_alarm",
    "t_quality_check",
    "t_transport_route",
    "t_notification",
)


def check_config():
    """调用启动校验，返回配置检查结果。"""
    try:
        validate_config()
        return {"name": "config", "ok": True, "message": "配置校验通过"}
    except Exception as exc:  # 启动校验失败不产生 HTTP 响应，这里仅记录
        return {"name": "config", "ok": False, "message": str(exc)}


def check_schema(expected=EXPECTED_TABLES):
    """对比 information_schema 中的表，列出缺失表。"""
    try:
        rows = execute_query(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = DATABASE()"
        )
        present = {row.get("table_name") for row in rows}
        missing = [table for table in expected if table not in present]
        return {
            "name": "schema",
            "ok": not missing,
            "message": "表结构完整" if not missing else "缺失数据表",
            "missing": missing,
        }
    except Exception as exc:
        return {"name": "schema", "ok": False, "message": str(exc), "missing": []}


def check_seed_data():
    """检查账号、冷库、车辆三类种子数据是否存在。"""
    try:
        users = execute_query("SELECT COUNT(*) AS n FROM t_user")
        colds = execute_query("SELECT COUNT(*) AS n FROM t_cold_storage")
        vehicles = execute_query("SELECT COUNT(*) AS n FROM t_vehicle")
        counts = {
            "users": users[0]["n"] if users else 0,
            "cold_storages": colds[0]["n"] if colds else 0,
            "vehicles": vehicles[0]["n"] if vehicles else 0,
        }
        ok = all(value > 0 for value in counts.values())
        return {
            "name": "seed_data",
            "ok": ok,
            "message": "种子数据完整" if ok else "种子数据缺失",
            "counts": counts,
        }
    except Exception as exc:
        return {"name": "seed_data", "ok": False, "message": str(exc), "counts": {}}


def build_report():
    """汇总三项检查，all_ok 为真表示全部通过。"""
    checks = [check_config(), check_schema(), check_seed_data()]
    return {"checks": checks, "all_ok": all(item["ok"] for item in checks)}


def main(argv=None):
    """命令行入口：python -m scripts.verify_ops。"""
    parser = argparse.ArgumentParser(description="校验运行环境")
    parser.parse_args(argv)
    report = build_report()
    for item in report["checks"]:
        print(
            "[%s] %s：%s"
            % ("OK" if item["ok"] else "FAIL", item["name"], item["message"])
        )
    return report


if __name__ == "__main__":
    main()
