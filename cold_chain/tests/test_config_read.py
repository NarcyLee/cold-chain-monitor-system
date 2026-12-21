"""配置读取层单元测试：类型解析、环境变量优先与各 get_xxx 取值。"""

import pytest

from config import config as config_module

# 模拟 ini 中的字符串取值
_VALUES = {
    "host": "127.0.0.1",
    "port": "3306",
    "user": "root",
    "password": "secret",
    "database": "cold_chain_demo",
    "charset": "utf8mb4",
    "cold_temp_upper": "8.00",
    "cold_temp_lower": "6.00",
    "cold_humidity_upper": "85.00",
    "cold_humidity_lower": "80.00",
    "vehicle_temp_upper": "8.00",
    "vehicle_temp_lower": "6.00",
    "vehicle_humidity_upper": "85.00",
    "vehicle_humidity_lower": "80.00",
    "seed": "20261201",
    "interval_seconds": "5",
    "series_limit": "20",
    "refresh_seconds": "3",
    "token_expire_hours": "2",
    "token_secret": "a-secret",
    "login_max_attempts": "10",
    "login_window_seconds": "60",
    "business_log_target": "mysql",
    "system_log_file": "./logs/system.log",
}


@pytest.fixture(autouse=True)
def stub_get(monkeypatch):
    """替换内部取值函数：环境变量优先的逻辑由各测试单独验证。"""
    monkeypatch.setattr(config_module, "_get", lambda section, key: _VALUES[key])
    monkeypatch.setattr(
        config_module,
        "_get_optional",
        lambda section, key, default: _VALUES.get(key, default),
    )


def test_database_config_types():
    """数据库配置中端口转为 int。"""
    cfg = config_module.get_database_config()
    assert cfg["port"] == 3306
    assert cfg["database"] == "cold_chain_demo"
    assert cfg["charset"] == "utf8mb4"


def test_threshold_defaults():
    """阈值默认值解析为浮点元组，温度/湿度各自独立。"""
    th = config_module.get_threshold_defaults()
    assert th["cold_temp"] == (8.0, 6.0)
    assert th["cold_humidity"] == (85.0, 80.0)
    assert th["vehicle_temp"] == (8.0, 6.0)


def test_simulator_config():
    """仿真参数：固定种子与采样间隔为 int。"""
    sim = config_module.get_simulator_config()
    assert sim == {"seed": 20261201, "interval_seconds": 5}


def test_dashboard_config():
    """看板参数：点数与刷新间隔为 int。"""
    assert config_module.get_dashboard_config() == {
        "series_limit": 20,
        "refresh_seconds": 3,
    }


def test_security_config():
    """安全参数：有效期为 int，密钥原样返回。"""
    sec = config_module.get_security_config()
    assert sec == {"token_expire_hours": 2, "token_secret": "a-secret"}


def test_log_config():
    """日志配置：业务日志目标与本地系统日志路径。"""
    log = config_module.get_log_config()
    assert log["business_log_target"] == "mysql"
    assert log["system_log_file"] == "./logs/system.log"


def test_rate_limit_config():
    """登录限流参数：尝试次数与窗口长度转为 int。"""
    assert config_module.get_rate_limit_config() == {
        "login_max_attempts": 10,
        "login_window_seconds": 60,
    }


def test_server_config_env_priority(monkeypatch):
    """服务器监听参数：环境变量优先于 ini。"""
    monkeypatch.setenv("FLASK_PORT", "9000")
    cfg = config_module.get_server_config()
    assert cfg["port"] == 9000
