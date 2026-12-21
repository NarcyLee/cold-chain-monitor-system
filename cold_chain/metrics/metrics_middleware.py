"""Prometheus 指标钩子注册：非侵入接入 Flask 应用。

init_metrics(app) 只做三件事：
1. 注册 before_request：记录开始时间、进行中请求数 +1；
2. 注册 after_request：进行中请求数 -1、请求量与耗时入指标；
3. 注册 /metrics 运维端点（非 /api 前缀，不计入业务接口）。

全程 fail-open：任何埋点异常都记系统日志后忽略，绝不改变业务请求的响应。
"""

import logging
import time

from flask import Response, g, request

from metrics.metrics_registry import (
    dec_in_flight,
    inc_in_flight,
    is_available,
    observe_request,
    render_metrics,
)

_logger = logging.getLogger("metrics")

# flask.g 上存放埋点状态的属性名
_G_START = "metrics_start_time"
_G_IN_FLIGHT = "metrics_in_flight_marked"

# /metrics 端点路径：运维可观测端点，非 /api 业务接口
METRICS_PATH = "/metrics"


def init_metrics(app):
    """注册指标钩子与 /metrics 端点，不改动任何业务路由。"""

    @app.before_request
    def metrics_before_request():
        """请求开始：记录起点并增加进行中计数（含所有路径，便于全局观测）。"""
        try:
            setattr(g, _G_START, time.perf_counter())
            inc_in_flight()
            setattr(g, _G_IN_FLIGHT, True)
        except Exception as exc:  # noqa: BLE001 - 埋点异常不得阻断业务
            _logger.exception("指标前置钩子异常（已忽略）：%s", exc)
        return None

    @app.after_request
    def metrics_after_request(response):
        """请求结束：进行中计数 -1，并按 method/endpoint/status 记录请求量与耗时。"""
        try:
            if getattr(g, _G_IN_FLIGHT, False):
                dec_in_flight()
                setattr(g, _G_IN_FLIGHT, False)
            start = getattr(g, _G_START, None)
            if start is not None:
                duration = time.perf_counter() - start
                endpoint = request.endpoint or "unknown"
                observe_request(
                    request.method, endpoint, response.status_code, duration
                )
        except Exception as exc:  # noqa: BLE001
            _logger.exception("指标后置钩子异常（已忽略）：%s", exc)
        return response

    @app.teardown_request
    def metrics_teardown_request(exception=None):
        """兜底：异常路径下 after_request 可能未执行，确保进行中计数归零。"""
        try:
            if getattr(g, _G_IN_FLIGHT, False):
                dec_in_flight()
                setattr(g, _G_IN_FLIGHT, False)
        except Exception as exc:  # noqa: BLE001
            _logger.exception("指标清理钩子异常（已忽略）：%s", exc)

    @app.get(METRICS_PATH)
    def metrics_endpoint():
        """Prometheus 文本格式指标端点（运维用，非 /api 业务接口）。"""
        content, content_type = render_metrics()
        return Response(content, mimetype=content_type)


def metrics_status():
    """返回指标模块状态（供运维页/报告展示，不含敏感信息）。"""
    return {
        "prometheus_available": is_available(),
        "metrics_path": METRICS_PATH,
    }
