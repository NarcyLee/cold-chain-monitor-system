"""配置读取层：读取 ini 与环境变量，对外只暴露 get_xxx 函数。

禁止硬编码本机路径、数据库地址、阈值与密钥；敏感项无模板默认值，缺失即报错。
"""

import configparser
import os
from pathlib import Path

# 基于文件位置定位，不写死本机绝对路径
BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "config.ini"

_config = None


def load_config(path=None):
    """读取配置，返回配置字典；敏感环境变量优先。"""
    global _config
    target = Path(path) if path else CONFIG_PATH
    if not target.exists():
        raise RuntimeError("配置文件不存在，请复制 config.ini.example 为 config.ini")
    parser = configparser.ConfigParser()
    parser.read(target, encoding="utf-8")
    _config = parser
    return _config


def _get(section, key):
    """内部取值：先读环境变量，再读 ini。"""
    if _config is None:
        load_config()
    env_value = os.getenv(key.upper())
    if env_value:
        return env_value
    return _config.get(section, key)


def get_database_config():
    """数据库连接参数。"""
    return {
        "host": _get("database", "host"),
        "port": int(_get("database", "port")),
        "user": _get("database", "user"),
        "password": _get("database", "password"),
        "database": _get("database", "database"),
        "charset": _get("database", "charset"),
    }


def get_threshold_defaults():
    """阈值默认值：仅用于初始化档案，运行时判定从档案表读取。"""
    return {
        "cold_temp": (float(_get("threshold", "cold_temp_upper")),
                      float(_get("threshold", "cold_temp_lower"))),
        "cold_humidity": (float(_get("threshold", "cold_humidity_upper")),
                          float(_get("threshold", "cold_humidity_lower"))),
        "vehicle_temp": (float(_get("threshold", "vehicle_temp_upper")),
                         float(_get("threshold", "vehicle_temp_lower"))),
        "vehicle_humidity": (float(_get("threshold", "vehicle_humidity_upper")),
                             float(_get("threshold", "vehicle_humidity_lower"))),
    }


def get_simulator_config():
    """仿真参数：固定随机种子与采样间隔。"""
    return {
        "seed": int(_get("simulator", "seed")),
        "interval_seconds": int(_get("simulator", "interval_seconds")),
    }


def get_dashboard_config():
    """看板参数：返回条数与刷新间隔。"""
    return {
        "series_limit": int(_get("dashboard", "series_limit")),
        "refresh_seconds": int(_get("dashboard", "refresh_seconds")),
    }


def get_security_config():
    """安全参数：token 有效期与签名密钥。"""
    return {
        "token_expire_hours": int(_get("security", "token_expire_hours")),
        "token_secret": _get("security", "token_secret"),
    }


def get_log_config():
    """日志配置：业务日志入库，系统日志落本地相对路径。"""
    return {
        "business_log_target": _get("logging", "business_log_target"),
        "system_log_file": _get("logging", "system_log_file"),
    }


def get_server_config():
    """服务监听参数：环境变量优先，其余取自配置。"""
    return {
        "host": os.getenv("FLASK_HOST", _get("server", "host")),
        "port": int(os.getenv("FLASK_PORT", _get("server", "port"))),
    }


def validate_config():
    """启动校验：任一必填项缺失或非法即报错，服务不启动。"""
    # TODO: 校验数据库必填项、敏感项非占位符、阈值 L < H、仿真参数为正数
    return True
