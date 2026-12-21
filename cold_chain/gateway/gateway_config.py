"""网关配置读取：容错 fail-open。

读取 config.ini 的 [gateway] 段覆盖内置默认配置；配置文件缺失、段落不存在
或任意读取异常时，一律回退到 gateway.constants.DEFAULT_GATEWAY_CONFIG，
绝不向调用方抛出异常——这是网关"不阻断业务"的硬约束。
"""

from config import config as config_module
from gateway.constants import DEFAULT_GATEWAY_CONFIG

# 布尔型配置项
_BOOL_KEYS = {
    "enabled",
    "rate_limit_enabled",
    "security_headers_enabled",
    "access_log_enabled",
}
# 整型配置项
_INT_KEYS = {"rate_limit_max", "rate_limit_window_seconds", "max_content_length"}


def get_gateway_config():
    """返回网关配置字典（默认配置 + [gateway] 段覆盖），异常时回退默认值。

    仅读取，不修改 config 模块状态；使用 _get_optional 的带默认值语义，
    保证旧版本 config.ini（无 [gateway] 段）也能正常启动。
    """
    result = dict(DEFAULT_GATEWAY_CONFIG)
    try:
        section = "gateway"
        for key in DEFAULT_GATEWAY_CONFIG:
            raw = config_module._get_optional(section, key, DEFAULT_GATEWAY_CONFIG[key])
            if key in _BOOL_KEYS:
                result[key] = str(raw).strip().lower() in ("1", "true", "yes", "on")
            elif key in _INT_KEYS:
                result[key] = int(raw)
            else:
                result[key] = raw
    except Exception:
        # fail-open：任何配置异常都回退到内置默认值，不阻断请求
        return dict(DEFAULT_GATEWAY_CONFIG)
    return result


def parse_ip_blacklist(raw):
    """把逗号分隔的黑名单字符串解析为集合，忽略空白项。"""
    if not raw:
        return set()
    return {part.strip() for part in str(raw).split(",") if part.strip()}
