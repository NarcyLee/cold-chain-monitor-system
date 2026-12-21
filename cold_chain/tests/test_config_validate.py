"""启动配置校验单元测试：必填项、占位符、正数参数与阈值关系。"""

import pytest

from common.exception import ThresholdConfigError
from config import config as config_module

_BASE = {
    "db": {
        "host": "localhost",
        "port": 3306,
        "user": "root",
        "password": "real-secret",
        "database": "cold_chain_demo",
        "charset": "utf8mb4",
    },
    "sec": {"token_expire_hours": 2, "token_secret": "real-token-secret"},
    "sim": {"seed": 20261201, "interval_seconds": 5},
    "dash": {"series_limit": 20, "refresh_seconds": 3},
    "rate": {"login_max_attempts": 10, "login_window_seconds": 60},
    "th": {
        "cold_temp": (8.0, 6.0),
        "cold_humidity": (85.0, 80.0),
        "vehicle_temp": (8.0, 6.0),
        "vehicle_humidity": (85.0, 80.0),
    },
}


@pytest.fixture(autouse=True)
def stub_config(monkeypatch):
    """替换各配置读取函数，返回可变基线配置。"""
    state = {
        key: dict(value) if isinstance(value, dict) else value
        for key, value in _BASE.items()
    }
    monkeypatch.setattr(config_module, "get_database_config", lambda: state["db"])
    monkeypatch.setattr(config_module, "get_security_config", lambda: state["sec"])
    monkeypatch.setattr(config_module, "get_simulator_config", lambda: state["sim"])
    monkeypatch.setattr(config_module, "get_dashboard_config", lambda: state["dash"])
    monkeypatch.setattr(config_module, "get_rate_limit_config", lambda: state["rate"])
    monkeypatch.setattr(config_module, "get_threshold_defaults", lambda: state["th"])
    return state


def test_valid_config():
    """合法配置通过校验。"""
    assert config_module.validate_config() is True


def test_missing_db_field(stub_config):
    """数据库必填项缺失 → RuntimeError。"""
    stub_config["db"]["host"] = ""
    with pytest.raises(RuntimeError):
        config_module.validate_config()


def test_placeholder_password(stub_config):
    """数据库密码仍为占位符 → RuntimeError。"""
    stub_config["db"]["password"] = "changeme"
    with pytest.raises(RuntimeError):
        config_module.validate_config()


def test_placeholder_token_secret(stub_config):
    """token 密钥仍为占位符 → RuntimeError。"""
    stub_config["sec"]["token_secret"] = "TODO"
    with pytest.raises(RuntimeError):
        config_module.validate_config()


def test_non_positive_expire(stub_config):
    """token 有效期非正数 → RuntimeError。"""
    stub_config["sec"]["token_expire_hours"] = 0
    with pytest.raises(RuntimeError):
        config_module.validate_config()


def test_non_positive_interval(stub_config):
    """采样间隔非正数 → RuntimeError。"""
    stub_config["sim"]["interval_seconds"] = -1
    with pytest.raises(RuntimeError):
        config_module.validate_config()


def test_non_positive_dashboard(stub_config):
    """看板点数或刷新间隔非正数 → RuntimeError。"""
    stub_config["dash"]["series_limit"] = 0
    with pytest.raises(RuntimeError):
        config_module.validate_config()


def test_non_positive_rate_limit(stub_config):
    """登录限流参数非正数 → RuntimeError。"""
    stub_config["rate"]["login_max_attempts"] = 0
    with pytest.raises(RuntimeError):
        config_module.validate_config()


def test_invalid_threshold(stub_config):
    """阈值 L ≥ H → 3003 ThresholdConfigError。"""
    stub_config["th"]["cold_temp"] = (8.0, 8.0)
    with pytest.raises(ThresholdConfigError) as exc:
        config_module.validate_config()
    assert exc.value.code == 3003
