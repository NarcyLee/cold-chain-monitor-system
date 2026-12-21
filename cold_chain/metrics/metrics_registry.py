"""Prometheus 指标定义：模块级单例，避免重复注册。

指标分层：
1. http_requests_total（Counter）：按 method/endpoint/status 统计请求量；
2. http_request_duration_seconds（Histogram）：按 method/endpoint 记录响应耗时；
3. http_requests_in_flight（Gauge）：当前进行中的请求数；
4. business_errors_total（Counter）：按 error_code 统计业务错误发生次数。

标签使用 request.endpoint（服务端路由名）而非原始 path，避免 URL 参数导致的
高基数问题。prometheus_client 缺失时全部降级为 no-op 对象，保证业务不受影响。
"""

import logging

try:
    from prometheus_client import (
        CollectorRegistry,
        Counter,
        Gauge,
        Histogram,
        generate_latest,
    )

    _PROMETHEUS_AVAILABLE = True
except ImportError:  # pragma: no cover - 仅在未安装依赖时触发
    _PROMETHEUS_AVAILABLE = False
    CollectorRegistry = None  # type: ignore
    Counter = Gauge = Histogram = None  # type: ignore
    generate_latest = None  # type: ignore

_logger = logging.getLogger("metrics")

# 独立注册表：不与 prometheus_client 默认 REGISTRY 的进程指标冲突，便于测试隔离
REGISTRY = CollectorRegistry() if _PROMETHEUS_AVAILABLE else None

# 请求量直方图桶（秒）：覆盖毫秒级到数秒的接口响应
_DURATION_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


class _NoopMetric:
    """降级指标：任何调用都是空操作，保证埋点代码无需分支判断。"""

    def labels(self, *args, **kwargs):
        return self

    def inc(self, *args, **kwargs):
        return None

    def dec(self, *args, **kwargs):
        return None

    def observe(self, *args, **kwargs):
        return None


def _build_metrics():
    """构建指标对象；依赖不可用时返回 no-op 对象。"""
    if not _PROMETHEUS_AVAILABLE:
        noop = _NoopMetric()
        return {
            "http_requests_total": noop,
            "http_request_duration_seconds": noop,
            "http_requests_in_flight": noop,
            "business_errors_total": noop,
        }
    return {
        "http_requests_total": Counter(
            "coldchain_http_requests_total",
            "HTTP 请求总数",
            ["method", "endpoint", "status"],
            registry=REGISTRY,
        ),
        "http_request_duration_seconds": Histogram(
            "coldchain_http_request_duration_seconds",
            "HTTP 请求处理耗时（秒）",
            ["method", "endpoint"],
            buckets=_DURATION_BUCKETS,
            registry=REGISTRY,
        ),
        "http_requests_in_flight": Gauge(
            "coldchain_http_requests_in_flight",
            "当前进行中的 HTTP 请求数",
            registry=REGISTRY,
        ),
        "business_errors_total": Counter(
            "coldchain_business_errors_total",
            "业务错误发生总数",
            ["error_code"],
            registry=REGISTRY,
        ),
    }


METRICS = _build_metrics()


def is_available():
    """返回 prometheus_client 是否可用（供测试与状态展示）。"""
    return _PROMETHEUS_AVAILABLE


def render_metrics():
    """按 Prometheus 文本格式导出当前注册表快照。"""
    if not _PROMETHEUS_AVAILABLE:
        return b"", "text/plain; version=0.0.4"
    from prometheus_client import CONTENT_TYPE_LATEST

    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST


def observe_request(method, endpoint, status, duration_seconds):
    """记录一次请求：请求量 +1、耗时入桶。异常时 fail-open。"""
    try:
        METRICS["http_requests_total"].labels(method, endpoint, str(status)).inc()
        METRICS["http_request_duration_seconds"].labels(method, endpoint).observe(
            duration_seconds
        )
    except Exception as exc:  # noqa: BLE001 - 埋点异常不得影响业务
        _logger.exception("请求指标埋点失败（已忽略）：%s", exc)


def inc_in_flight():
    """进行中请求数 +1。"""
    try:
        METRICS["http_requests_in_flight"].inc()
    except Exception as exc:  # noqa: BLE001
        _logger.exception("in_flight 指标埋点失败（已忽略）：%s", exc)


def dec_in_flight():
    """进行中请求数 -1。"""
    try:
        METRICS["http_requests_in_flight"].dec()
    except Exception as exc:  # noqa: BLE001
        _logger.exception("in_flight 指标埋点失败（已忽略）：%s", exc)


def observe_business_error(error_code):
    """记录一次业务错误（按错误码），供异常处理器调用。"""
    try:
        METRICS["business_errors_total"].labels(str(error_code)).inc()
    except Exception as exc:  # noqa: BLE001
        _logger.exception("业务错误指标埋点失败（已忽略）：%s", exc)
