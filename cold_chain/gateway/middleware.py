"""网关钩子注册：把前置/后置拦截逻辑挂到 Flask 应用。

init_gateway(app) 由 app.py 在注册蓝图时一并调用，仅新增两个钩子函数，
不修改、不移动、不删除任何现有蓝图路由或业务接口。两个钩子全程 fail-open：
网关内部异常一律吞掉（记系统日志），绝不因网关自身问题阻断业务请求。
"""

import logging

from flask import request

from common.exception import BusinessError
from gateway import gateway_model
from gateway.constants import GATEWAY_PATH_PREFIX
from gateway.gateway_config import get_gateway_config
from gateway.gateway_core import (
    apply_security_headers,
    assign_request_id,
    check_content_length,
    check_global_rate_limit,
    check_ip_allowed,
    write_access_log,
)

_logger = logging.getLogger("gateway")


def init_gateway(app):
    """注册网关前置/后置拦截钩子，仅对 /api 前缀请求生效。"""

    @app.before_request
    def gateway_before_request():
        """前置拦截：追踪 ID → IP 黑名单 → 全局限流 → 请求体检查。

        仅拦截 /api/*；网关总开关关闭或非 /api 请求直接放行。业务异常
        （BusinessError）抛给 app 的全局异常处理器，其他异常 fail-open。
        """
        if not request.path.startswith(GATEWAY_PATH_PREFIX):
            return None
        try:
            config = get_gateway_config()
            if not config.get("enabled"):
                return None
            assign_request_id(config.get("request_id_header"))
            ip = request.remote_addr or "unknown"
            check_ip_allowed(ip, config.get("ip_blacklist"))
            check_global_rate_limit(ip, config)
            check_content_length(config)
        except BusinessError:
            # 网关主动拦截（9001/9002/1006）交给全局异常处理器统一响应
            raise
        except Exception as exc:
            # fail-open：网关内部异常不阻断业务
            _logger.exception("网关前置拦截异常（已放行）：%s", exc)
        return None

    @app.after_request
    def gateway_after_request(response):
        """后置处理：回写追踪 ID 与安全响应头，按需写访问日志。"""
        if request.path.startswith(GATEWAY_PATH_PREFIX):
            try:
                config = get_gateway_config()
                # 总开关关闭时完全透明：不回写任何头、不写日志
                if not config.get("enabled"):
                    return response
                apply_security_headers(response, config)
                if config.get("enabled") and config.get("access_log_enabled"):
                    ip = request.remote_addr or "unknown"
                    write_access_log(ip, response.status_code, config)
                    target = str(config.get("access_log_target", "file")).lower()
                    if target in ("database", "both"):
                        try:
                            gateway_model.insert_access_log(
                                {
                                    "request_id": _safe_request_id(),
                                    "method": request.method,
                                    "path": request.path,
                                    "ip": ip,
                                    "status_code": response.status_code,
                                    "cost_ms": _safe_elapsed_ms(),
                                }
                            )
                        except Exception as exc:
                            _logger.exception("网关访问日志写库失败（已放行）：%s", exc)
            except Exception as exc:
                _logger.exception("网关后置处理异常（已放行）：%s", exc)
        return response


def _safe_request_id():
    """安全读取追踪 ID（后置钩子中 g 可能未设置）。"""
    from gateway.gateway_core import get_request_id

    try:
        return get_request_id()
    except Exception:
        return ""


def _safe_elapsed_ms():
    """安全读取耗时（后置钩子中 g 可能未设置）。"""
    from gateway.gateway_core import elapsed_ms

    try:
        return elapsed_ms()
    except Exception:
        return 0
