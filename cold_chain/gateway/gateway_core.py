"""网关前置拦截核心逻辑：请求追踪、全局限流、请求体检查、安全响应头、访问日志。

本模块只提供纯函数，接收 flask.request / flask.g 与配置字典，不直接注册
钩子（注册在 gateway.middleware），便于单元测试逐一验证每个拦截分支。
"""

import logging
import time
import uuid

from flask import g, request

from common.exception import GatewayBlockedError, GatewayPayloadTooLargeError
from common.rate_limit import check_rate_limit
from gateway.constants import G_REQUEST_ID, G_START_TIME, RATE_LIMIT_SCOPE
from gateway.gateway_config import parse_ip_blacklist

# 网关访问日志器：写本地日志文件（相对路径，由 config 指定），不写业务表
_logger = logging.getLogger("gateway.access")


def assign_request_id(header_name):
    """生成或透传请求追踪 ID，写入 flask.g，返回该 ID。"""
    incoming = request.headers.get(header_name)
    request_id = incoming or uuid.uuid4().hex
    setattr(g, G_REQUEST_ID, request_id)
    setattr(g, G_START_TIME, time.monotonic())
    return request_id


def get_request_id():
    """读取当前请求的追踪 ID（未分配时返回空串）。"""
    return getattr(g, G_REQUEST_ID, "")


def check_ip_allowed(ip, ip_blacklist_raw):
    """IP 黑名单校验：命中抛 9002；黑名单为空时一律放行。"""
    if ip in parse_ip_blacklist(ip_blacklist_raw):
        raise GatewayBlockedError()
    return True


def check_global_rate_limit(ip, config):
    """全局限流：开关关闭时直接放行；开启时按单 IP 固定窗口计数。

    复用 common.rate_limit.check_rate_limit，超限抛其内部的 RateLimitError
    （1006 / 429），与登录限流口径一致，不新增错误码。
    """
    if not config.get("rate_limit_enabled"):
        return True
    check_rate_limit(
        RATE_LIMIT_SCOPE,
        ip,
        config.get("rate_limit_max"),
        config.get("rate_limit_window_seconds"),
    )
    return True


def check_content_length(config):
    """请求体大小检查：超过 max_content_length 抛 9001。"""
    length = request.content_length
    limit = config.get("max_content_length")
    if length is not None and limit and length > limit:
        raise GatewayPayloadTooLargeError()
    return True


def apply_security_headers(response, config):
    """回写追踪 ID 与安全响应头（开关关闭时仅回写追踪 ID）。"""
    if config.get("request_id_header"):
        response.headers[config["request_id_header"]] = get_request_id()
    if config.get("security_headers_enabled"):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


def elapsed_ms():
    """返回当前请求自网关介入起的耗时（毫秒），未记录时返回 0。"""
    start = getattr(g, G_START_TIME, None)
    if start is None:
        return 0
    return int((time.monotonic() - start) * 1000)


def write_access_log(ip, status_code, config):
    """写网关访问日志到本地日志器；开关关闭时不做任何事。

    仅记录元数据（方法/路径/IP/状态码/耗时/追踪 ID），不记录请求体与
    token，避免敏感信息落盘。访问日志默认关闭，不产生数据库写入。
    """
    if not config.get("access_log_enabled"):
        return False
    _logger.info(
        "request_id=%s method=%s path=%s ip=%s status=%s cost_ms=%s",
        get_request_id(),
        request.method,
        request.path,
        ip,
        status_code,
        elapsed_ms(),
    )
    return True
