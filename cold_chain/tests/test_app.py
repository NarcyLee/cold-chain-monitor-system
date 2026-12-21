"""应用入口单元测试：全局异常处理与页面路由注册。"""

import app as app_module
import pytest
from app import create_app

from common.exception import ValidationError


@pytest.fixture
def app(monkeypatch):
    """跳过配置文件读取，构造应用实例。"""
    monkeypatch.setattr(app_module, "load_config", lambda: None)
    monkeypatch.setattr(app_module, "validate_config", lambda: True)
    return create_app()


def test_business_error_handler(app):
    """业务异常按 code 与 http_status 返回统一结构。"""

    @app.route("/__test_business_error")
    def raise_business_error():
        raise ValidationError("参数错误")

    response = app.test_client().get("/__test_business_error")
    assert response.status_code == 400
    assert response.get_json()["code"] == 1001


def test_http_exception_404_maps_to_1004(app):
    """未匹配路径由 HTTPException 处理器映射为 1004。"""
    response = app.test_client().get("/__not_exist_path")
    assert response.status_code == 404
    assert response.get_json()["code"] == 1004


def test_unexpected_error_handler(app):
    """未捕获异常映射为 1005 / 500。"""

    @app.route("/__test_unexpected")
    def raise_unexpected():
        raise RuntimeError("boom")

    response = app.test_client().get("/__test_unexpected")
    assert response.status_code == 500
    assert response.get_json()["code"] == 1005


def test_page_routes_registered(app):
    """页面路由已注册，可渲染登录页。"""
    response = app.test_client().get("/login")
    assert response.status_code == 200
    assert b"login-form" in response.data


def test_blueprints_registered(app):
    """API 与页面蓝图全部注册到应用。"""
    endpoints = {rule.endpoint for rule in app.url_map.iter_rules()}
    assert "account.list_accounts" in endpoints
    assert "batch.list_batches" in endpoints
    assert "monitor.list_alarms" in endpoints
    assert "quality.submit_quality" in endpoints
    assert "page.login" in endpoints


def test_error_handlers_registered(app):
    """全局异常处理器挂载 BusinessError / HTTPException / Exception。"""
    from werkzeug.exceptions import HTTPException

    from common.exception import BusinessError

    handlers = set()
    for _blueprint, mapping in app.error_handler_spec.items():
        for _code, handler_map in mapping.items():
            handlers.update(handler_map.keys())

    assert BusinessError in handlers
    assert HTTPException in handlers
    assert Exception in handlers
