"""API 网关层自动化测试（FR-19）。

分层覆盖：
1. gateway_config：容错读取与 fail-open、黑名单解析；
2. gateway_core：追踪 ID、IP 黑名单、全局限流、请求体检查、安全响应头、访问日志；
3. gateway_service/gateway_model：状态汇总、访问日志分页与参数化查询；
4. gateway_bp：接口 67/68 的角色白名单、参数校验与异常映射；
5. middleware：前置/后置钩子对 /api 生效、非 /api 放行、网关异常 fail-open。

全程 monkeypatch 隔离配置与数据库，不连真实 MySQL、不签发真实 JWT。
"""

import flask
import pytest
from flask import Flask

from common.exception import (
    BusinessError,
    GatewayBlockedError,
    GatewayPayloadTooLargeError,
    RateLimitError,
)
from common.resp import fail
from gateway import gateway_core, gateway_model, gateway_service, middleware
from gateway.constants import DEFAULT_GATEWAY_CONFIG, G_START_TIME
from gateway.gateway_config import get_gateway_config, parse_ip_blacklist

# ===================================================================
# 1. 配置层：容错 fail-open 与黑名单解析
# ===================================================================


def test_default_config_is_fail_open(monkeypatch):
    """配置读取抛异常时回退内置默认配置，且默认限流/日志关闭。"""
    monkeypatch.setattr(
        "gateway.gateway_config.config_module._get_optional",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("无配置")),
    )
    config = get_gateway_config()
    assert config == DEFAULT_GATEWAY_CONFIG
    assert config["rate_limit_enabled"] is False
    assert config["access_log_enabled"] is False


def test_config_enabled_overrides(monkeypatch):
    """网关配置段覆盖默认值，布尔与整型正确转换。"""
    values = {
        "enabled": "false",
        "rate_limit_enabled": "true",
        "rate_limit_max": "50",
        "max_content_length": "1024",
        "access_log_enabled": "yes",
        "access_log_target": "database",
    }
    monkeypatch.setattr(
        "gateway.gateway_config.config_module._get_optional",
        lambda section, key, default: values.get(key, default),
    )
    config = get_gateway_config()
    assert config["enabled"] is False
    assert config["rate_limit_enabled"] is True
    assert config["rate_limit_max"] == 50
    assert config["max_content_length"] == 1024
    assert config["access_log_enabled"] is True
    assert config["access_log_target"] == "database"


def test_parse_ip_blacklist():
    """黑名单解析：逗号分隔、去空白、忽略空项。"""
    assert parse_ip_blacklist("1.2.3.4, 5.6.7.8,, 9.9.9.9 ") == {
        "1.2.3.4",
        "5.6.7.8",
        "9.9.9.9",
    }
    assert parse_ip_blacklist("") == set()
    assert parse_ip_blacklist(None) == set()


# ===================================================================
# 2. 核心拦截逻辑（在请求上下文中测试）
# ===================================================================


def _request_context(
    path="/api/batches", method="GET", headers=None, content_length=None
):
    """创建 Flask 请求上下文，便于测试依赖 flask.request/g 的纯函数。"""
    app = Flask(__name__)
    environ = {"REQUEST_METHOD": method, "PATH_INFO": path}
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
    if content_length is not None:
        environ["CONTENT_LENGTH"] = str(content_length)
    return app.test_request_context(environ_overrides=environ)


def test_assign_request_id_and_get(monkeypatch):
    """生成追踪 ID 写入 g；已存在追踪 ID 时透传。"""
    with _request_context():
        rid = gateway_core.assign_request_id("X-Request-ID")
        assert rid and gateway_core.get_request_id() == rid
        assert getattr(flask.g, G_START_TIME) is not None

    with _request_context(headers={"X-Request-ID": "external-123"}):
        rid = gateway_core.assign_request_id("X-Request-ID")
        assert rid == "external-123"


def test_check_ip_allowed():
    """IP 黑名单：命中抛 9002，未命中放行。"""
    assert gateway_core.check_ip_allowed("1.1.1.1", "2.2.2.2") is True
    with pytest.raises(GatewayBlockedError):
        gateway_core.check_ip_allowed("1.1.1.1", "1.1.1.1, 3.3.3.3")


def test_check_global_rate_limit(monkeypatch):
    """全局限流：开关关闭放行；开启时超限抛 1006。"""
    called = {}

    def fake_check(scope, identity, limit, window):
        called["args"] = (scope, identity, limit, window)
        raise RateLimitError(30)

    monkeypatch.setattr("gateway.gateway_core.check_rate_limit", fake_check)
    assert (
        gateway_core.check_global_rate_limit("1.1.1.1", {"rate_limit_enabled": False})
        is True
    )
    assert called == {}
    with pytest.raises(RateLimitError):
        gateway_core.check_global_rate_limit(
            "1.1.1.1",
            {
                "rate_limit_enabled": True,
                "rate_limit_max": 5,
                "rate_limit_window_seconds": 60,
            },
        )
    assert called["args"][0] == "gateway_global"


def test_check_content_length():
    """请求体超上限抛 9001，未超限放行。"""
    with _request_context(method="POST", content_length=2048):
        assert gateway_core.check_content_length({"max_content_length": 4096}) is True
        with pytest.raises(GatewayPayloadTooLargeError):
            gateway_core.check_content_length({"max_content_length": 1024})


def test_apply_security_headers():
    """安全响应头与追踪 ID 回写，开关关闭时不加安全头。"""
    with _request_context():
        gateway_core.assign_request_id("X-Request-ID")
        response = flask.Response("ok")
        gateway_core.apply_security_headers(
            response,
            {"request_id_header": "X-Request-ID", "security_headers_enabled": True},
        )
        assert response.headers["X-Request-ID"] == gateway_core.get_request_id()
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"

    with _request_context():
        response = flask.Response("ok")
        gateway_core.apply_security_headers(
            response,
            {"request_id_header": "X-Request-ID", "security_headers_enabled": False},
        )
        assert "X-Content-Type-Options" not in response.headers


def test_write_access_log(monkeypatch):
    """访问日志开关关闭时不写；开启时调用日志器且只记元数据。"""
    seen = []
    monkeypatch.setattr(
        "gateway.gateway_core._logger.info", lambda msg, *args: seen.append(msg)
    )
    with _request_context(path="/api/login?password=secret"):
        assert (
            gateway_core.write_access_log("1.1.1.1", 200, {"access_log_enabled": False})
            is False
        )
        assert seen == []
        assert (
            gateway_core.write_access_log("1.1.1.1", 200, {"access_log_enabled": True})
            is True
        )
        assert len(seen) == 1
        assert "password" not in seen[0]


# ===================================================================
# 3. service / model 层
# ===================================================================


def test_gateway_status_masks_secrets():
    """状态汇总返回配置项、不含敏感值；黑名单只给数量。"""
    status = gateway_service.gateway_status()
    assert "enabled" in status
    assert "rate_limit_enabled" in status
    assert "blacklist_size" in status
    assert "token_secret" not in status


def test_list_access_logs_pagination(monkeypatch):
    """访问日志分页：总数与列表来自 model，参数透传。"""
    seen = {}
    monkeypatch.setattr(
        "gateway.gateway_model.count_access_logs",
        lambda ip=None, status_code=None: seen.update(ip=ip, status=status_code) or 7,
    )
    monkeypatch.setattr(
        "gateway.gateway_model.list_access_logs",
        lambda page, page_size, ip=None, status_code=None: [{"id": 1}],
    )
    result = gateway_service.list_access_logs(2, 10, "1.1.1.1", 200)
    assert result["total"] == 7
    assert result["list"] == [{"id": 1}]
    assert result["page"] == 2 and result["page_size"] == 10
    assert seen["ip"] == "1.1.1.1" and seen["status"] == 200


def test_model_insert_parameterized(monkeypatch):
    """访问日志写入使用参数化，值进入 params 不拼进 SQL。"""
    captured = {}
    monkeypatch.setattr(
        "gateway.gateway_model.execute_update",
        lambda sql, params=(): captured.update(sql=sql, params=params) or 1,
    )
    gateway_model.insert_access_log(
        {"request_id": "r1", "method": "GET", "path": "/api/x"}
    )
    assert "%s" in captured["sql"]
    assert "r1" not in captured["sql"]
    assert "r1" in captured["params"]


def test_model_list_offset_computed_server_side(monkeypatch):
    """分页 OFFSET 由服务端计算（第 2 页每页 10 → offset 10）。"""
    captured = {}
    monkeypatch.setattr(
        "gateway.gateway_model.execute_query",
        lambda sql, params=(): captured.update(sql=sql, params=params) or [],
    )
    gateway_model.list_access_logs(2, 10, ip="1.1.1.1", status_code=200)
    assert "LIMIT %s OFFSET %s" in captured["sql"]
    assert captured["params"] == ("1.1.1.1", 200, 10, 10)


# ===================================================================
# 4. 网关管理接口（接口 67/68）
# ===================================================================


@pytest.fixture
def gateway_client(monkeypatch):
    """构造注册 gateway_bp 的轻量应用，mock 权限与 service。"""
    app = Flask(__name__)
    app.register_blueprint(gateway_bp_module().gateway_bp)
    _install_error_handler(app)
    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, roles: {"username": "admin", "role": "admin", "user_id": 1},
    )
    return app.test_client()


def gateway_bp_module():
    """延迟导入，避免模块级循环依赖。"""
    from gateway import gateway_bp as mod

    return mod


def _install_error_handler(app):
    """给测试应用注册与真实 app 一致的 BusinessError 处理器。"""

    @app.errorhandler(BusinessError)
    def handle(error):
        return flask.jsonify(fail(error.code, error.message)), error.http_status


def test_status_endpoint(gateway_client, monkeypatch):
    """接口 67：返回网关状态，成功结构 code=0。"""
    monkeypatch.setattr(
        "gateway.gateway_service.gateway_status", lambda: {"enabled": True}
    )
    resp = gateway_client.get(
        "/api/gateway/status", headers={"Authorization": "Bearer t"}
    )
    assert resp.status_code == 200
    assert resp.get_json()["data"]["enabled"] is True


def test_access_logs_endpoint(gateway_client, monkeypatch):
    """接口 68：访问日志分页查询，参数透传。"""
    seen = {}
    monkeypatch.setattr(
        "gateway.gateway_service.list_access_logs",
        lambda page, page_size, ip, status_code: seen.update(
            page=page, size=page_size, ip=ip, status=status_code
        )
        or {"list": [], "total": 0, "page": page, "page_size": page_size},
    )
    resp = gateway_client.get(
        "/api/gateway/access-logs?ip=1.1.1.1&status_code=200&page=2&page_size=5",
        headers={"Authorization": "Bearer t"},
    )
    assert resp.status_code == 200
    assert seen == {"page": 2, "size": 5, "ip": "1.1.1.1", "status": 200}


def test_access_logs_invalid_status_maps_400(gateway_client):
    """接口 68：非法状态码 → 400 / 1001。"""
    resp = gateway_client.get(
        "/api/gateway/access-logs?status_code=999",
        headers={"Authorization": "Bearer t"},
    )
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 1001


def test_gateway_endpoints_require_admin(gateway_client, monkeypatch):
    """接口 67/68 均声明管理员白名单（allow_roles=[admin]）。"""
    seen = []

    def fake_check(token, roles):
        seen.append(roles)
        return {"username": "admin", "role": "admin", "user_id": 1}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    monkeypatch.setattr(
        "gateway.gateway_service.gateway_status", lambda: {"enabled": True}
    )
    gateway_client.get("/api/gateway/status", headers={"Authorization": "Bearer t"})
    gateway_client.get(
        "/api/gateway/access-logs", headers={"Authorization": "Bearer t"}
    )
    assert seen == [["admin"], ["admin"]]


# ===================================================================
# 5. 中间件钩子集成
# ===================================================================


def _gateway_app(monkeypatch, config):
    """构造挂载网关钩子的应用，mock 配置与写库。"""
    monkeypatch.setattr("gateway.middleware.get_gateway_config", lambda: config)
    monkeypatch.setattr(
        "gateway.middleware.gateway_model.insert_access_log", lambda row: 1
    )
    app = Flask(__name__)

    @app.get("/api/ping")
    def ping():
        return {"code": 0}

    @app.get("/health")
    def health():
        return {"ok": True}

    _install_error_handler(app)
    middleware.init_gateway(app)
    return app


def test_gateway_headers_on_api(monkeypatch):
    """网关对 /api 请求回写追踪 ID 与安全头。"""
    config = dict(DEFAULT_GATEWAY_CONFIG)
    client = _gateway_app(monkeypatch, config).test_client()
    resp = client.get("/api/ping")
    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID")
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"


def test_gateway_skips_non_api(monkeypatch):
    """非 /api 请求不挂追踪 ID（页面路由不受网关影响）。"""
    config = dict(DEFAULT_GATEWAY_CONFIG)
    client = _gateway_app(monkeypatch, config).test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert "X-Request-ID" not in resp.headers


def test_gateway_ip_blacklist_blocks(monkeypatch):
    """IP 黑名单命中 → 9002 / 403，请求不进入业务。"""
    config = dict(DEFAULT_GATEWAY_CONFIG)
    config["ip_blacklist"] = "127.0.0.1"
    client = _gateway_app(monkeypatch, config).test_client()
    resp = client.get("/api/ping")
    assert resp.status_code == 403


def test_gateway_payload_too_large(monkeypatch):
    """请求体超上限 → 9001 / 413。"""
    config = dict(DEFAULT_GATEWAY_CONFIG)
    config["max_content_length"] = 10
    client = _gateway_app(monkeypatch, config).test_client()
    resp = client.post("/api/ping", data="x" * 100)
    assert resp.status_code == 413


def test_gateway_internal_error_fail_open(monkeypatch):
    """网关内部异常（非 BusinessError）fail-open，业务请求仍成功。"""
    config = dict(DEFAULT_GATEWAY_CONFIG)
    monkeypatch.setattr(
        "gateway.middleware.check_ip_allowed",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("内部错误")),
    )
    client = _gateway_app(monkeypatch, config).test_client()
    resp = client.get("/api/ping")
    assert resp.status_code == 200
    assert resp.get_json()["code"] == 0


def test_gateway_disabled_passes_all(monkeypatch):
    """网关总开关关闭时不追踪、不拦截（完全透明）。"""
    config = dict(DEFAULT_GATEWAY_CONFIG)
    config["enabled"] = False
    client = _gateway_app(monkeypatch, config).test_client()
    resp = client.get("/api/ping")
    assert resp.status_code == 200
    assert "X-Request-ID" not in resp.headers
