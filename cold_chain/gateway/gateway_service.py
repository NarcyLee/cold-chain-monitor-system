"""网关管理服务：状态查询与访问日志分页。

网关状态来自 gateway_config 的当前配置（fail-open 读取）；访问日志走
gateway_model 参数化查询。两项均为管理员只读，不改动任何业务数据。
"""

from gateway import gateway_model
from gateway.gateway_config import get_gateway_config


def gateway_status():
    """返回网关当前生效配置与拦截能力概览（脱敏，不含密钥）。"""
    config = get_gateway_config()
    return {
        "enabled": config.get("enabled"),
        "request_id_header": config.get("request_id_header"),
        "rate_limit_enabled": config.get("rate_limit_enabled"),
        "rate_limit_max": config.get("rate_limit_max"),
        "rate_limit_window_seconds": config.get("rate_limit_window_seconds"),
        "max_content_length": config.get("max_content_length"),
        "security_headers_enabled": config.get("security_headers_enabled"),
        "access_log_enabled": config.get("access_log_enabled"),
        "access_log_target": config.get("access_log_target"),
        "blacklist_size": len(
            [p for p in str(config.get("ip_blacklist", "")).split(",") if p.strip()]
        ),
    }


def list_access_logs(page, page_size, ip=None, status_code=None):
    """分页返回网关访问日志，结构与其他列表接口一致。"""
    total = gateway_model.count_access_logs(ip, status_code)
    items = gateway_model.list_access_logs(page, page_size, ip, status_code)
    return {
        "list": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }
