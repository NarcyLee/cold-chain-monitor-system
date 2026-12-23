"""配置读取层：读取 ini 与环境变量，对外只暴露 get_xxx 函数。

禁止硬编码本机路径、数据库地址、阈值与密钥；敏感项无模板默认值，缺失即报错。
"""

import configparser
import os
from pathlib import Path

from common.constants import EPSILON
from common.exception import ThresholdConfigError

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
        "cold_temp": (
            float(_get("threshold", "cold_temp_upper")),
            float(_get("threshold", "cold_temp_lower")),
        ),
        "cold_humidity": (
            float(_get("threshold", "cold_humidity_upper")),
            float(_get("threshold", "cold_humidity_lower")),
        ),
        "vehicle_temp": (
            float(_get("threshold", "vehicle_temp_upper")),
            float(_get("threshold", "vehicle_temp_lower")),
        ),
        "vehicle_humidity": (
            float(_get("threshold", "vehicle_humidity_upper")),
            float(_get("threshold", "vehicle_humidity_lower")),
        ),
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


def _get_optional(section, key, default):
    """可选配置取值：缺失时返回默认值，保证旧版本配置文件仍可启动。"""
    if _config is None:
        load_config()
    env_value = os.getenv(key.upper())
    if env_value:
        return env_value
    return _config.get(section, key, fallback=str(default))


def get_rate_limit_config():
    """登录限流参数：窗口内最大尝试次数与窗口长度（秒）。"""
    return {
        "login_max_attempts": int(_get_optional("security", "login_max_attempts", 10)),
        "login_window_seconds": int(
            _get_optional("security", "login_window_seconds", 60)
        ),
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


# 质检照片上传默认值：目录相对项目根、单文件上限 1MB、类型白名单。
# 上限取 1MB 而非网关 max_content_length 的 2MB：留足 multipart 开销，使业务层
# 5007（文件过大）先于网关 9001（请求体超限）触发，错误语义更清晰。
_DEFAULT_PHOTO_DIR = "uploads/quality"
_DEFAULT_PHOTO_MAX_BYTES = 1 * 1024 * 1024
_DEFAULT_PHOTO_ALLOWED_EXT = ("jpg", "jpeg", "png", "gif", "webp")


def get_upload_config():
    """质检照片上传配置：均有默认值，旧版配置文件缺 [upload] 段也可启动。

    目录用相对项目根的路径，避免硬编码本机绝对路径；环境变量同名大写优先。
    """
    raw_ext = _get_optional(
        "upload", "allowed_ext", ",".join(_DEFAULT_PHOTO_ALLOWED_EXT)
    )
    allowed = tuple(
        ext.strip().lower() for ext in str(raw_ext).split(",") if ext.strip()
    )
    return {
        "photo_dir": _get_optional("upload", "photo_dir", _DEFAULT_PHOTO_DIR),
        "max_bytes": int(
            _get_optional("upload", "max_bytes", _DEFAULT_PHOTO_MAX_BYTES)
        ),
        "allowed_ext": allowed or _DEFAULT_PHOTO_ALLOWED_EXT,
    }


# 头像上传默认值（FR-23 个人中心）：目录相对项目根，单文件上限 1MB，类型白名单
_DEFAULT_AVATAR_DIR = "uploads/avatars"
_DEFAULT_AVATAR_MAX_BYTES = 1 * 1024 * 1024


def get_avatar_config():
    """头像上传配置：缺省走默认值，旧配置文件不新增键也可运行。"""
    raw_ext = _get_optional("upload", "avatar_allowed_ext", "jpg,jpeg,png,gif,webp")
    allowed = tuple(
        ext.strip().lower() for ext in str(raw_ext).split(",") if ext.strip()
    )
    return {
        "avatar_dir": _get_optional("upload", "avatar_dir", _DEFAULT_AVATAR_DIR),
        "max_bytes": int(
            _get_optional("upload", "avatar_max_bytes", _DEFAULT_AVATAR_MAX_BYTES)
        ),
        "allowed_ext": allowed or ("jpg", "jpeg", "png", "gif", "webp"),
    }


# 敏感项占位符：模板中的示例值未替换时视为未配置
_PLACEHOLDERS = {
    "changeme",
    "your_password",
    "your_password_here",
    "xxx",
    "todo",
    "replace_me",
}


def _require(value, label):
    """必填项校验：None 或纯空白视为缺失。"""
    if value is None or str(value).strip() == "":
        raise RuntimeError("启动校验失败：" + label + "不能为空")


def _reject_placeholder(value, label):
    """占位符校验：敏感项仍为示例值时拒绝启动。"""
    _require(value, label)
    if str(value).strip().lower() in _PLACEHOLDERS:
        raise RuntimeError("启动校验失败：" + label + "仍为占位符")


def validate_config():
    """启动校验：配置与数据库错误抛 RuntimeError；阈值关系非法抛 3003。

    本函数只做校验，不产生 HTTP 响应，服务不启动。阈值默认关系非法按
    error_spec.md 口径抛 ThresholdConfigError（3003）。
    """
    db = get_database_config()
    for key in ("host", "user", "password", "database"):
        _require(db.get(key), "数据库 " + key)
    _reject_placeholder(db["password"], "数据库密码")

    security = get_security_config()
    _reject_placeholder(security.get("token_secret"), "token 签名密钥")
    if security["token_expire_hours"] <= 0:
        raise RuntimeError("启动校验失败：token 有效期须为正数")

    simulator = get_simulator_config()
    if simulator["interval_seconds"] <= 0:
        raise RuntimeError("启动校验失败：采样间隔须为正数")

    dashboard = get_dashboard_config()
    if dashboard["series_limit"] <= 0 or dashboard["refresh_seconds"] <= 0:
        raise RuntimeError("启动校验失败：看板点数与刷新间隔须为正数")

    rate_limit = get_rate_limit_config()
    if rate_limit["login_max_attempts"] <= 0 or rate_limit["login_window_seconds"] <= 0:
        raise RuntimeError("启动校验失败：登录限流参数须为正数")

    thresholds = get_threshold_defaults()
    for upper, lower in (
        thresholds["cold_temp"],
        thresholds["cold_humidity"],
        thresholds["vehicle_temp"],
        thresholds["vehicle_humidity"],
    ):
        if upper - lower <= EPSILON:
            raise ThresholdConfigError()

    return True
