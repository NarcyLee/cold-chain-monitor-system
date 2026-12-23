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

from common.constants import (
    EPSILON,
    EQUIPMENT_STATUS_ACTIVE,
    ROLE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
    STATUS_USER_ENABLED,
)
from common.exception import ThresholdConfigError
from config.config import (
    get_database_config,
    get_threshold_defaults,
    load_config,
    validate_config,
)
from model import archive_model, config_model, dict_model, equipment_model, user_model
from service.auth_service import hash_password

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "db" / "schema.sql"

# 预置账号：初始密码可用环境变量覆盖，不把敏感值写死在代码中
SEED_ACCOUNTS = (
    ("admin", ROLE_ADMIN, os.getenv("SEED_ADMIN_PASSWORD", "admin")),
    ("operator01", ROLE_OPERATOR, os.getenv("SEED_OPERATOR_PASSWORD", "operator01")),
    (
        "inspector01",
        ROLE_INSPECTOR,
        os.getenv("SEED_INSPECTOR_PASSWORD", "inspector01"),
    ),
)

# 演示档案标识（种子数据；四类阈值均取自 config 默认值，不在此处写死）
COLD_STORAGE_CODE = "CS001"
VEHICLE_PLATE_NO = "沪A00001"

# 预置设备台账：仓储段与转运段各一台采集设备，编号唯一
_SEED_EQUIPMENT = (
    ("EQ001", "仓储温湿度采集器1号", "sensor", "冷库A区货架1"),
    ("EQ002", "车载温湿度终端1号", "sensor", "冷链车辆"),
)

# 预置数据字典（FR-18）：业务枚举的中文说明，仅展示用，不改变判定逻辑
_SEED_DATA_DICTS = (
    ("role", "admin", "系统管理员", "账号、档案、参数维护与全局日志查看", 1),
    ("role", "operator", "仓库操作员", "批次新建、入库出库、告警确认", 2),
    ("role", "inspector", "质检员", "质检提交与批次溯源查询", 3),
    ("batch_status", "new", "新建", "批次已创建，尚未入库", 1),
    ("batch_status", "in_storage", "在库", "已入库，仓储段监测中", 2),
    ("batch_status", "in_transit", "转运中", "已出库并绑定车辆，转运段监测中", 3),
    ("alarm_type", "temp", "温度告警", "温度采集值超过告警上限触发", 1),
    ("alarm_type", "humidity", "湿度告警", "湿度采集值超过告警上限触发", 2),
    ("alarm_status", "pending", "未处理", "告警已触发，尚未确认处理", 1),
    ("alarm_status", "confirmed", "已确认", "告警已由操作员或管理员确认", 2),
    ("quality_result", "pass", "合格", "质检判定合格", 1),
    ("quality_result", "fail", "不合格", "质检判定不合格", 2),
    ("transfer_type", "inbound", "入库", "批次进入冷库仓储段", 1),
    ("transfer_type", "outbound", "出库", "批次出库转运并绑定车辆", 2),
)

# 预置系统参数（FR-18）：config.ini 键的展示副本，均为只读展示，不接入业务判定
_SEED_CONFIGS = (
    ("simulator.seed", "20261201", "simulator", "温湿度仿真固定随机种子", "int"),
    ("simulator.interval_seconds", "5", "simulator", "仿真采样间隔（秒）", "int"),
    ("dashboard.series_limit", "20", "dashboard", "看板一次返回的时序点数", "int"),
    ("dashboard.refresh_seconds", "3", "dashboard", "前端看板刷新间隔（秒）", "int"),
    ("security.token_expire_hours", "2", "security", "token 有效期（小时）", "int"),
    ("security.login_max_attempts", "10", "security", "登录窗口内最大尝试次数", "int"),
    ("security.login_window_seconds", "60", "security", "登录限流窗口长度（秒）", "int"),
)


def ensure_venv():
    """检查虚拟环境，未激活时给出提示但不阻断（便于沙箱/演示环境运行）。"""
    if sys.prefix == sys.base_prefix:
        print("提示：当前未检测到激活的虚拟环境，建议先激活 venv 后运行。")
        return False
    return True


def install_dependencies():
    """按 requirements.txt 精确版本安装依赖。"""
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "-r",
            str(BASE_DIR / "requirements.txt"),
        ],
        check=False,
    )


def _assert_demo_database(database):
    """安全护栏：只允许对演示库执行删表重建，避免误删生产数据。"""
    if "demo" not in database.lower() and "test" not in database.lower():
        raise RuntimeError(f"拒绝初始化：数据库 '{database}' 不是演示库（名称需含 demo 或 test）")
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
        user_model.insert_user(
            {
                "username": username,
                "password_hash": hash_password(password),
                "role": role,
                "status": STATUS_USER_ENABLED,
            }
        )

    # 2. 冷库档案（仓储段阈值来源）
    cold_t_upper, cold_t_lower = thresholds["cold_temp"]
    cold_h_upper, cold_h_lower = thresholds["cold_humidity"]
    if not archive_model.get_cold_storage_by_code(COLD_STORAGE_CODE):
        archive_model.insert_cold_storage(
            {
                "code": COLD_STORAGE_CODE,
                "name": "演示冷库",
                "category": "生鲜",
                "alarm_upper": cold_t_upper,
                "hysteresis_lower": cold_t_lower,
                "humidity_upper": cold_h_upper,
                "humidity_lower": cold_h_lower,
                "remark": "init_env 预置，阈值取自 config 默认值",
            }
        )

    # 3. 冷链车辆档案（转运段阈值来源）
    vehicle_t_upper, vehicle_t_lower = thresholds["vehicle_temp"]
    vehicle_h_upper, vehicle_h_lower = thresholds["vehicle_humidity"]
    if not archive_model.get_vehicle_by_plate(VEHICLE_PLATE_NO):
        archive_model.insert_vehicle(
            {
                "plate_no": VEHICLE_PLATE_NO,
                "carrier": "演示承运商",
                "vehicle_type": "冷藏车",
                "alarm_upper": vehicle_t_upper,
                "hysteresis_lower": vehicle_t_lower,
                "humidity_upper": vehicle_h_upper,
                "humidity_lower": vehicle_h_lower,
                "remark": "init_env 预置，阈值取自 config 默认值",
            }
        )

    # 4. 设备台账：预置两台温湿度采集设备，重复执行按编号判重
    for code, name, device_type, location in _SEED_EQUIPMENT:
        if not equipment_model.get_equipment_by_code(code):
            equipment_model.insert_equipment(
                {
                    "code": code,
                    "name": name,
                    "device_type": device_type,
                    "location": location,
                    "zone": "冷库A区",
                    "supplier": "演示设备供应商",
                    "calibrate_cycle_days": 365,
                    "status": EQUIPMENT_STATUS_ACTIVE,
                    "remark": "init_env 预置设备",
                    "created_by": "admin",
                }
            )
    return thresholds


def seed_dictionary_config():
    """预置数据字典与系统参数（FR-18），重复执行按唯一键判重。

    独立函数：在 seed_initial_data 之后由 main 调用，避免影响原有账号/档案预置测试。
    """
    for dict_type, code, label, description, sort_order in _SEED_DATA_DICTS:
        if dict_model.get_by_type_code(dict_type, code):
            continue
        dict_model.insert_dict(
            {
                "dict_type": dict_type,
                "code": code,
                "label": label,
                "description": description,
                "sort_order": sort_order,
                "enabled": 1,
                "created_by": "admin",
            }
        )
    for (
        config_key,
        config_value,
        config_group,
        description,
        value_type,
    ) in _SEED_CONFIGS:
        if config_model.get_by_key(config_key):
            continue
        config_model.insert_config(
            {
                "config_key": config_key,
                "config_value": config_value,
                "config_group": config_group,
                "description": description,
                "value_type": value_type,
                "enabled": 1,
                "updated_by": "admin",
            }
        )


def main():
    """入口：启动校验 -> 依赖 -> 建库 -> 初始数据 -> 输出完成提示。"""
    try:
        load_config()
        validate_config()
        ensure_venv()
        install_dependencies()
        database = init_database()
        seed_initial_data()
        # 字典与配置为辅助展示数据，预置失败不阻断核心初始化
        try:
            seed_dictionary_config()
        except (RuntimeError, MySQLError) as exc:
            print(f"[提示] 字典/配置预置跳过：{exc}")
    except ThresholdConfigError as exc:
        print(f"[启动失败] {exc.code} {exc.message}")
        return exc.to_response()
    except (RuntimeError, MySQLError) as exc:
        print(f"[启动失败] {exc}")
        return {"code": 1005, "message": str(exc), "data": None}

    print(
        f"初始化完成：数据库 '{database}' 已建表，"
        f"已预置 {len(SEED_ACCOUNTS)} 个账号（管理员/操作员/质检员），"
        "冷库与车辆默认阈值已写入档案。"
    )
    return {"code": 0, "message": "初始化完成", "data": {"database": database}}


if __name__ == "__main__":
    main()
