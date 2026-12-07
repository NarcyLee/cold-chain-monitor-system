"""一键初始化脚本：虚拟环境提示、建库、导入初始数据。

异常口径遵循 error_spec.md：配置与数据库错误属于启动校验失败（不产生 HTTP
响应）；默认阈值关系非法抛 ThresholdConfigError（3003）。建表只针对演示库，
由人工运行本脚本触发，不自动启动服务。
"""

import os
import subprocess
import sys
from pathlib import Path

import pymysql
from pymysql.err import MySQLError

from common.constants import EPSILON, ROLE_ADMIN, ROLE_OPERATOR, STATUS_USER_ENABLED
from common.exception import ThresholdConfigError
from config.config import (
    get_database_config,
    get_threshold_defaults,
    load_config,
    validate_config,
)
from model import archive_model, user_model
from service.auth_service import hash_password

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "db" / "schema.sql"

# 预置账号：初始密码可用环境变量覆盖，不把敏感值写死在代码中
SEED_ACCOUNTS = (
    ("admin", ROLE_ADMIN, os.getenv("SEED_ADMIN_PASSWORD", "admin")),
    ("operator01", ROLE_OPERATOR, os.getenv("SEED_OPERATOR_PASSWORD", "operator01")),
)

# 演示档案标识（种子数据；四类阈值均取自 config 默认值，不在此处写死）
COLD_STORAGE_CODE = "CS001"
VEHICLE_PLATE_NO = "沪A00001"


def ensure_venv():
    """检查虚拟环境，未激活时给出提示但不阻断（便于沙箱/演示环境运行）。"""
    if sys.prefix == sys.base_prefix:
        print("提示：当前未检测到激活的虚拟环境，建议先激活 venv 后运行。")
        return False
    return True


def install_dependencies():
    """按 requirements.txt 精确版本安装依赖。"""
    return subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", str(BASE_DIR / "requirements.txt")],
        check=False,
    )


def _assert_demo_database(database):
    """安全护栏：只允许对演示库执行删表重建，避免误删生产数据。"""
    if "demo" not in database.lower() and "test" not in database.lower():
        raise RuntimeError(
            f"拒绝初始化：数据库 '{database}' 不是演示库（名称需含 demo 或 test）"
        )
    if not database.replace("_", "").isalnum():
        raise RuntimeError(f"拒绝初始化：数据库名 '{database}' 含非法字符")


def _split_sql(script):
    """去掉整行注释后按分号拆分为可执行语句（schema.sql 先删后建）。"""
    lines = []
    for raw in script.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("--"):
            continue
        lines.append(stripped)
    cleaned = "\n".join(lines)
    return [item.strip() for item in cleaned.split(";") if item.strip()]


def init_database():
    """读取配置与 schema.sql：先确保演示库存在，再逐条执行建表 SQL。"""
    cfg = get_database_config()
    _assert_demo_database(cfg["database"])

    # 第一步：连接 MySQL 服务（不指定库），确保演示库存在
    server = pymysql.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        charset=cfg["charset"],
    )
    try:
        with server.cursor() as cursor:
            cursor.execute(
                "CREATE DATABASE IF NOT EXISTS `%s` DEFAULT CHARACTER SET %s"
                % (cfg["database"], cfg["charset"])
            )
    finally:
        server.close()

    # 第二步：连接演示库，逐条执行 schema.sql（支持重复执行）
    conn = pymysql.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        database=cfg["database"],
        charset=cfg["charset"],
    )
    try:
        sql_text = SCHEMA_PATH.read_text(encoding="utf-8")
        with conn.cursor() as cursor:
            for statement in _split_sql(sql_text):
                cursor.execute(statement)
        conn.commit()
    finally:
        conn.close()
    return cfg["database"]


def _validate_thresholds(thresholds):
    """写入档案前校验每组阈值 L < H（config.md 5.2），浮点比较用 epsilon。"""
    for upper, lower in (
        thresholds["cold_temp"],
        thresholds["cold_humidity"],
        thresholds["vehicle_temp"],
        thresholds["vehicle_humidity"],
    ):
        if upper - lower <= EPSILON:
            raise ThresholdConfigError()


def seed_initial_data():
    """预置管理员/操作员账号，并把 config 默认阈值写入冷库与车辆档案。"""
    thresholds = get_threshold_defaults()
    _validate_thresholds(thresholds)

    # 1. 账号：密码经带盐哈希后入库，不存明文；重复执行按用户名判重
    for username, role, password in SEED_ACCOUNTS:
        if user_model.get_user_by_username(username):
            continue
        user_model.insert_user({
            "username": username,
            "password_hash": hash_password(password),
            "role": role,
            "status": STATUS_USER_ENABLED,
        })

    # 2. 冷库档案（仓储段阈值来源）
    cold_t_upper, cold_t_lower = thresholds["cold_temp"]
    cold_h_upper, cold_h_lower = thresholds["cold_humidity"]
    if not archive_model.get_cold_storage_by_code(COLD_STORAGE_CODE):
        archive_model.insert_cold_storage({
            "code": COLD_STORAGE_CODE,
            "name": "演示冷库",
            "category": "生鲜",
            "alarm_upper": cold_t_upper,
            "hysteresis_lower": cold_t_lower,
            "humidity_upper": cold_h_upper,
            "humidity_lower": cold_h_lower,
            "remark": "init_env 预置，阈值取自 config 默认值",
        })

    # 3. 冷链车辆档案（转运段阈值来源）
    vehicle_t_upper, vehicle_t_lower = thresholds["vehicle_temp"]
    vehicle_h_upper, vehicle_h_lower = thresholds["vehicle_humidity"]
    if not archive_model.get_vehicle_by_plate(VEHICLE_PLATE_NO):
        archive_model.insert_vehicle({
            "plate_no": VEHICLE_PLATE_NO,
            "carrier": "演示承运商",
            "vehicle_type": "冷藏车",
            "alarm_upper": vehicle_t_upper,
            "hysteresis_lower": vehicle_t_lower,
            "humidity_upper": vehicle_h_upper,
            "humidity_lower": vehicle_h_lower,
            "remark": "init_env 预置，阈值取自 config 默认值",
        })
    return thresholds


def main():
    """入口：启动校验 -> 依赖 -> 建库 -> 初始数据 -> 输出完成提示。"""
    try:
        load_config()
        validate_config()
        ensure_venv()
        install_dependencies()
        database = init_database()
        seed_initial_data()
    except ThresholdConfigError as exc:
        print(f"[启动失败] {exc.code} {exc.message}")
        return exc.to_response()
    except (RuntimeError, MySQLError) as exc:
        print(f"[启动失败] {exc}")
        return {"code": 1005, "message": str(exc), "data": None}

    print(
        f"初始化完成：数据库 '{database}' 已建表，"
        f"已预置 {len(SEED_ACCOUNTS)} 个账号（管理员/操作员），"
        "冷库与车辆默认阈值已写入档案。"
    )
    return {"code": 0, "message": "初始化完成", "data": {"database": database}}


if __name__ == "__main__":
    main()
