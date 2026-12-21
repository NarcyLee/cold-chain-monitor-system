"""Prometheus 指标埋点自动化测试（路线 B 工程化加厚）。

分层覆盖：
1. metrics_registry：指标定义、单例、no-op 降级、埋点函数 fail-open；
2. metrics_middleware：before/after/teardown 钩子计数、/metrics 端点、状态展示。

全程不连数据库、不启动服务；用 Flask 轻量应用测试钩子，monkeypatch 隔离指标对象。
"""

import pytest
from flask import Flask

from metrics import metrics_middleware, metrics_registry
from metrics.metrics_registry import METRICS, REGISTRY, _NoopMetric

# ===================================================================
# 1. 指标注册表
# ===================================================================


def test_prometheus_available_and_registry():
    """prometheus_client 可用，独立注册表已建立。"""
    assert metrics_registry.is_available() is True
    assert REGISTRY is not None


def test_all_four_metrics_defined():
    """四个指标均已定义（请求量/耗时/进行中/业务错误）。"""
    for key in (
        "http_requests_total",
        "http_request_duration_seconds",
        "http_requests_in_flight",
        "business_errors_total",
    ):
        assert key in METRICS


def test_metric_names_and_labels():
    """指标采集包含预期名称与标签（method/endpoint/status）。"""
    content, content_type = metrics_registry.render_metrics()
    text = content.decode("utf-8")
    assert "coldchain_http_requests_total" in text
    assert "coldchain_http_request_duration_seconds" in text
    assert "coldchain_http_requests_in_flight" in text
    assert "coldchain_business_errors_total" in text
    assert "text/plain" in content_type


def test_observe_request_increments_counter(monkeypatch):
    """observe_request 调用 Counter.labels().inc() 与 Histogram.observe()。"""
    seen = []

    class FakeMetric:
        def labels(self, *args):
            seen.append(("labels", args))
            return self

        def inc(self, *args):
            seen.append(("inc", args))

        def observe(self, *args):
            seen.append(("observe", args))

    monkeypatch.setitem(METRICS, "http_requests_total", FakeMetric())
    monkeypatch.setitem(METRICS, "http_request_duration_seconds", FakeMetric())
    metrics_registry.observe_request("GET", "api.ping", 200, 0.123)
    assert ("labels", ("GET", "api.ping", "200")) in seen
    assert ("inc", ()) in seen
    assert any(op == "observe" for op, _ in seen)


def test_in_flight_and_business_error(monkeypatch):
    """进行中计数与业务错误埋点调用正确。"""
    calls = []

    class FakeMetric:
        def labels(self, *args):
            return self

        def inc(self, *args):
            calls.append("inc")

        def dec(self, *args):
            calls.append("dec")

    monkeypatch.setitem(METRICS, "http_requests_in_flight", FakeMetric())
    monkeypatch.setitem(METRICS, "business_errors_total", FakeMetric())
    metrics_registry.inc_in_flight()
    metrics_registry.dec_in_flight()
    metrics_registry.observe_business_error(1003)
    assert calls == ["inc", "dec", "inc"]


def test_metrics_functions_fail_open(monkeypatch):
    """埋点函数内部异常时 fail-open，不抛出。"""
    broken = _NoopMetric()

    def broken_labels(*args, **kwargs):
        raise RuntimeError("指标异常")

    broken.labels = broken_labels
    monkeypatch.setitem(METRICS, "http_requests_total", broken)
    # 不应抛出
    metrics_registry.observe_request("GET", "api.ping", 200, 0.1)
    metrics_registry.observe_business_error(1001)


# ===================================================================
# 2. 中间件钩子
# ===================================================================


@pytest.fixture
def metrics_app(monkeypatch):
    """构造挂载指标钩子的轻量应用，隔离指标对象。"""
    seen = []

    class FakeMetric:
        def labels(self, *args):
            return self

        def inc(self):
            seen.append("inc")

        def dec(self):
            seen.append("dec")

        def observe(self, *args):
            seen.append(("observe", args))

    monkeypatch.setitem(METRICS, "http_requests_total", FakeMetric())
    monkeypatch.setitem(METRICS, "http_request_duration_seconds", FakeMetric())
    monkeypatch.setitem(METRICS, "http_requests_in_flight", FakeMetric())

    app = Flask(__name__)

    @app.get("/api/ping")
    def ping():
        return {"code": 0}

    @app.get("/health")
    def health():
        return {"ok": True}

    metrics_middleware.init_metrics(app)
    return app, seen


def test_before_after_tracks_all_paths(metrics_app):
    """所有路径（含非 /api）都被指标钩子观测，请求量+1、耗时入桶。"""
    app, seen = metrics_app
    app.test_client().get("/api/ping")
    app.test_client().get("/health")
    assert "inc" in seen  # 请求量计数
    assert any(isinstance(x, tuple) and x[0] == "observe" for x in seen)  # 耗时观测


def test_in_flight_balanced(metrics_app):
    """正常请求：进行中计数 +1/-1 平衡（两个 inc：请求量与进行中；一个 dec）。"""
    app, seen = metrics_app
    app.test_client().get("/api/ping")
    # inc 出现两次：http_requests_total.inc 与 in_flight.inc；dec 一次：in_flight.dec
    assert seen.count("inc") == 2
    assert seen.count("dec") == 1


def test_metrics_endpoint_returns_prometheus_text(metrics_app):
    """/metrics 端点返回 Prometheus 文本格式（非 /api 业务接口）。"""
    app, _ = metrics_app
    resp = app.test_client().get("/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.mimetype
    assert "coldchain_http_requests_total" in resp.get_data(as_text=True)


def test_hook_exception_fail_open(metrics_app, monkeypatch):
    """指标钩子抛异常时业务请求仍成功（fail-open）。"""
    app, _ = metrics_app

    def boom(*args, **kwargs):
        raise RuntimeError("埋点异常")

    monkeypatch.setattr(metrics_middleware, "inc_in_flight", boom)
    resp = app.test_client().get("/api/ping")
    assert resp.status_code == 200
    assert resp.get_json()["code"] == 0


def test_metrics_status():
    """状态展示返回可用性与端点路径，不含敏感信息。"""
    status = metrics_middleware.metrics_status()
    assert status["prometheus_available"] is True
    assert status["metrics_path"] == "/metrics"
