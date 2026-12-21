"""初始化脚本单元测试：SQL 拆分、安全护栏、阈值校验与种子数据写入。"""

import init_env
import pytest

from common.exception import ThresholdConfigError

_THRESHOLDS = {
    "cold_temp": (8.0, 6.0),
    "cold_humidity": (85.0, 80.0),
    "vehicle_temp": (8.0, 6.0),
    "vehicle_humidity": (85.0, 80.0),
}


def test_split_sql():
    """去掉整行注释后按分号拆分。"""
    script = "-- 注释行\nCREATE TABLE a (id INT);\n-- 另一注释\nINSERT INTO a VALUES (1);"
    parts = init_env._split_sql(script)
    assert len(parts) == 2
    assert parts[0].startswith("CREATE TABLE")
    assert parts[1].startswith("INSERT INTO")


def test_assert_demo_database():
    """仅演示库允许删表重建，生产库拒绝。"""
    init_env._assert_demo_database("cold_chain_demo")
    init_env._assert_demo_database("test_db")
    with pytest.raises(RuntimeError):
        init_env._assert_demo_database("production_db")


def test_validate_thresholds():
    """阈值 L < H 通过，L >= H 抛 3003。"""
    init_env._validate_thresholds(_THRESHOLDS)
    bad = dict(_THRESHOLDS, cold_temp=(8.0, 8.0))
    with pytest.raises(ThresholdConfigError):
        init_env._validate_thresholds(bad)


def test_seed_initial_data(monkeypatch):
    """预置账号密码经带盐哈希写入，重复账号跳过。"""
    inserted_users = []
    inserted_colds = []
    inserted_vehicles = []

    monkeypatch.setattr(init_env, "get_threshold_defaults", lambda: _THRESHOLDS)
    monkeypatch.setattr("model.user_model.get_user_by_username", lambda username: None)
    monkeypatch.setattr(
        "model.user_model.insert_user", lambda data: inserted_users.append(data) or 1
    )
    monkeypatch.setattr(
        "model.archive_model.get_cold_storage_by_code", lambda code: None
    )
    monkeypatch.setattr(
        "model.archive_model.insert_cold_storage",
        lambda data: inserted_colds.append(data) or 1,
    )
    monkeypatch.setattr("model.archive_model.get_vehicle_by_plate", lambda plate: None)
    monkeypatch.setattr(
        "model.archive_model.insert_vehicle",
        lambda data: inserted_vehicles.append(data) or 1,
    )
    # 设备预置隔离：不连数据库
    monkeypatch.setattr(
        "model.equipment_model.get_equipment_by_code", lambda code: None
    )
    monkeypatch.setattr("model.equipment_model.insert_equipment", lambda data: 1)
    monkeypatch.setattr(
        init_env, "hash_password", lambda password: "hashed:" + password
    )

    init_env.seed_initial_data()

    assert len(inserted_users) == 3
    assert all(item["password_hash"].startswith("hashed:") for item in inserted_users)
    assert len(inserted_colds) == 1
    assert len(inserted_vehicles) == 1


def test_main_success(monkeypatch):
    """初始化流程成功返回 code=0。"""
    monkeypatch.setattr(init_env, "load_config", lambda: None)
    monkeypatch.setattr(init_env, "validate_config", lambda: True)
    monkeypatch.setattr(init_env, "ensure_venv", lambda: True)
    monkeypatch.setattr(init_env, "install_dependencies", lambda: None)
    monkeypatch.setattr(init_env, "init_database", lambda: "cold_chain_demo")
    monkeypatch.setattr(init_env, "seed_initial_data", lambda: _THRESHOLDS)

    result = init_env.main()
    assert result["code"] == 0
    assert result["data"]["database"] == "cold_chain_demo"


def test_main_threshold_error(monkeypatch):
    """阈值非法时初始化失败，返回 3003 响应。"""
    monkeypatch.setattr(init_env, "load_config", lambda: None)
    monkeypatch.setattr(init_env, "validate_config", lambda: True)
    monkeypatch.setattr(init_env, "ensure_venv", lambda: True)
    monkeypatch.setattr(init_env, "install_dependencies", lambda: None)
    monkeypatch.setattr(init_env, "init_database", lambda: "cold_chain_demo")
    monkeypatch.setattr(
        init_env,
        "seed_initial_data",
        lambda: (_ for _ in ()).throw(ThresholdConfigError()),
    )

    result = init_env.main()
    assert result["code"] == 3003


def test_seed_initial_data_idempotent(monkeypatch):
    """重复执行：账号与档案已存在时跳过写入，不产生脏数据。"""
    inserted = {"user": 0, "cold": 0, "vehicle": 0}
    monkeypatch.setattr(init_env, "get_threshold_defaults", lambda: _THRESHOLDS)
    monkeypatch.setattr(
        "model.user_model.get_user_by_username", lambda username: {"id": 1}
    )
    monkeypatch.setattr(
        "model.user_model.insert_user",
        lambda data: inserted.__setitem__("user", inserted["user"] + 1) or 1,
    )
    monkeypatch.setattr(
        "model.archive_model.get_cold_storage_by_code", lambda code: {"id": 1}
    )
    monkeypatch.setattr(
        "model.archive_model.insert_cold_storage",
        lambda data: inserted.__setitem__("cold", inserted["cold"] + 1) or 1,
    )
    monkeypatch.setattr(
        "model.archive_model.get_vehicle_by_plate", lambda plate: {"id": 1}
    )
    monkeypatch.setattr(
        "model.archive_model.insert_vehicle",
        lambda data: inserted.__setitem__("vehicle", inserted["vehicle"] + 1) or 1,
    )
    # 设备预置隔离：已存在时跳过，不连数据库
    monkeypatch.setattr(
        "model.equipment_model.get_equipment_by_code", lambda code: {"id": 1}
    )
    monkeypatch.setattr("model.equipment_model.insert_equipment", lambda data: 1)
    monkeypatch.setattr(init_env, "hash_password", lambda password: "h")

    init_env.seed_initial_data()

    assert inserted == {"user": 0, "cold": 0, "vehicle": 0}


def test_main_db_error(monkeypatch):
    """数据库异常时初始化失败，返回 1005 响应。"""
    from pymysql.err import MySQLError

    monkeypatch.setattr(init_env, "load_config", lambda: None)
    monkeypatch.setattr(init_env, "validate_config", lambda: True)
    monkeypatch.setattr(init_env, "ensure_venv", lambda: True)
    monkeypatch.setattr(init_env, "install_dependencies", lambda: None)

    def boom():
        raise MySQLError("connection refused")

    monkeypatch.setattr(init_env, "init_database", boom)

    result = init_env.main()
    assert result["code"] == 1005
