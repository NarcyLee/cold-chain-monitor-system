"""数据字典与参数配置（FR-18）单元测试：model → service → dto → route 四层。

分层覆盖：
1. model 层：参数化 WHERE、user_id 无关但类型/分组筛选、唯一性查询、白名单更新；
2. service 层：必填校验、重复 8001、不存在 8002、白名单字段更新；
3. dto 层：启用状态白名单、关键字/类型筛选；
4. route 层：接口 60～66 查询全员只读、维护仅管理员、错误映射。

全程 monkeypatch model 层与权限校验，不连数据库、不签发 JWT；
不改动任何业务规则、原数据表与现有 59 接口。
"""

import pytest
from flask import Flask, jsonify

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.exception import (
    BusinessError,
    ConfigKeyExistsError,
    ConfigNotFoundError,
    DictEntryExistsError,
    DictEntryNotFoundError,
    ValidationError,
)
from dto.config_dto import ConfigQueryDTO
from dto.dict_dto import DictQueryDTO
from route import config_bp, dict_bp
from service import config_service, dict_service

# -------------------- model 层 --------------------


def test_model_dict_where_parameterized(monkeypatch):
    """字典筛选参数化、类型+编码+启用+关键字均进入 params。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr("model.dict_model.execute_query", fake_execute)
    from model import dict_model

    dict_model.list_dicts(
        {"dict_type": "role", "code": "admin", "enabled": "1", "keyword": "管理"}, 1, 20
    )
    assert "dict_type = %s" in captured["sql"]
    assert "code = %s" in captured["sql"]
    assert "LIKE" in captured["sql"]
    assert "role" in captured["params"] and "admin" in captured["params"]


def test_model_dict_by_type_code(monkeypatch):
    """按类型+编码查询唯一条目，供重复校验。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["params"] = params
        return [{"id": 1, "label": "系统管理员"}]

    monkeypatch.setattr("model.dict_model.execute_query", fake_execute)
    from model import dict_model

    row = dict_model.get_by_type_code("role", "admin")
    assert row["label"] == "系统管理员"
    assert captured["params"] == ("role", "admin")


def test_model_dict_update_whitelist(monkeypatch):
    """字典更新仅含白名单字段，非空才发 UPDATE。"""
    captured = {}

    def fake_update(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return 1

    monkeypatch.setattr("model.dict_model.execute_update", fake_update)
    from model import dict_model

    assert dict_model.update_dict(1, {"label": "新名称", "id": 99}) == 1
    assert "label = %s" in captured["sql"]
    # id 仅作为 WHERE 主键条件出现，不能出现在 SET 子句（即不能设 id=99）
    assert "SET id = %s" not in captured["sql"]
    assert 99 not in captured["params"]
    assert captured["params"] == ("新名称", 1)
    assert dict_model.update_dict(1, {}) == 0


def test_model_config_where_parameterized(monkeypatch):
    """参数配置筛选参数化，分组/启用/关键字进入 params。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr("model.config_model.execute_query", fake_execute)
    from model import config_model

    config_model.list_configs(
        {"config_group": "dashboard", "enabled": "1", "keyword": "刷新"}, 1, 20
    )
    assert "config_group = %s" in captured["sql"]
    assert "dashboard" in captured["params"]


def test_model_config_update_whitelist(monkeypatch):
    """参数更新仅含白名单字段。"""
    captured = {}

    def fake_update(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return 1

    monkeypatch.setattr("model.config_model.execute_update", fake_update)
    from model import config_model

    config_model.update_config(2, {"config_value": "5", "config_key": "evil"})
    assert "config_value = %s" in captured["sql"]
    assert "config_key" not in captured["sql"]
    assert captured["params"] == ("5", 2)


# -------------------- service 层 --------------------


def _stub_dict(monkeypatch, exists=None, affected=1):
    monkeypatch.setattr(
        "model.dict_model.get_by_type_code",
        lambda t, c: None if exists is None else {"id": 1, "label": "已存在"},
    )
    monkeypatch.setattr("model.dict_model.insert_dict", lambda d: 1)
    monkeypatch.setattr("model.dict_model.update_dict", lambda i, f: affected)
    monkeypatch.setattr("model.dict_model.delete_dict", lambda i: affected)


def test_service_create_dict_duplicate_8001(monkeypatch):
    """重复字典条目（类型+编码）抛 8001。"""
    _stub_dict(monkeypatch, exists={"id": 1})
    with pytest.raises(DictEntryExistsError):
        dict_service.create_dict(
            {"dict_type": "role", "code": "admin", "label": "管理员"}, "admin"
        )


def test_service_create_dict_success(monkeypatch):
    """合法字典条目创建成功，created_by 记录操作人。"""
    _stub_dict(monkeypatch)
    result = dict_service.create_dict(
        {"dict_type": "role", "code": "admin", "label": "系统管理员"}, "admin"
    )
    assert result["created_by"] == "admin"
    assert result["enabled"] == 1


def test_service_create_dict_invalid_enabled(monkeypatch):
    """启用状态非法抛 1001。"""
    _stub_dict(monkeypatch)
    with pytest.raises(ValidationError):
        dict_service.create_dict(
            {"dict_type": "role", "code": "x", "label": "X", "enabled": 9}, "admin"
        )


def test_service_update_dict_not_found_8002(monkeypatch):
    """修改不存在字典条目抛 8002。"""
    _stub_dict(monkeypatch, affected=0)
    with pytest.raises(DictEntryNotFoundError):
        dict_service.update_dict(99, {"label": "X"})


def test_service_delete_dict_not_found_8002(monkeypatch):
    """删除不存在字典条目抛 8002。"""
    _stub_dict(monkeypatch, affected=0)
    with pytest.raises(DictEntryNotFoundError):
        dict_service.delete_dict(99)


def _stub_config(monkeypatch, exists=False, affected=1):
    monkeypatch.setattr(
        "model.config_model.get_by_key", lambda k: {"id": 1} if exists else None
    )
    monkeypatch.setattr("model.config_model.insert_config", lambda d: 1)
    monkeypatch.setattr("model.config_model.update_config", lambda i, f: affected)


def test_service_create_config_duplicate_8001(monkeypatch):
    """重复参数键抛 8001。"""
    _stub_config(monkeypatch, exists=True)
    with pytest.raises(ConfigKeyExistsError):
        config_service.create_config(
            {
                "config_key": "dashboard.refresh_seconds",
                "config_value": "3",
                "config_group": "dashboard",
            },
            "admin",
        )


def test_service_create_config_bad_value_type(monkeypatch):
    """值类型非法抛 1001。"""
    _stub_config(monkeypatch)
    with pytest.raises(ValidationError):
        config_service.create_config(
            {
                "config_key": "k",
                "config_value": "v",
                "config_group": "g",
                "value_type": "evil",
            },
            "admin",
        )


def test_service_update_config_not_found_8002(monkeypatch):
    """修改不存在参数抛 8002。"""
    _stub_config(monkeypatch, affected=0)
    with pytest.raises(ConfigNotFoundError):
        config_service.update_config(99, {"config_value": "5"})


# -------------------- dto 层 --------------------


def test_dto_dict_enabled_whitelist():
    """启用状态只允许 0/1，非法抛 1001。"""
    assert DictQueryDTO.from_dict({"enabled": "1"}).enabled == "1"
    with pytest.raises(ValidationError):
        DictQueryDTO.from_dict({"enabled": "2"})


def test_dto_config_filters():
    """参数配置筛选字段正确解析。"""
    dto = ConfigQueryDTO.from_dict({"config_group": "dashboard", "keyword": "刷新"})
    assert dto.to_filters() == {
        "config_group": "dashboard",
        "enabled": None,
        "keyword": "刷新",
    }


# -------------------- route 层 --------------------


@pytest.fixture
def client():
    app = Flask(__name__)
    app.register_blueprint(dict_bp.dict_bp)
    app.register_blueprint(config_bp.config_bp)

    @app.errorhandler(BusinessError)
    def handle(error):
        return jsonify(error.to_response()), error.http_status

    return app.test_client()


def _login(monkeypatch, role=ROLE_ADMIN, calls=None):
    def fake_check(token, allow_roles):
        if calls is not None:
            calls.append(list(allow_roles))
        return {"username": "u", "role": role, "user_id": 1}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)


_HEADER = {"Authorization": "Bearer T"}


@pytest.mark.parametrize("role", [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR])
def test_list_endpoints_readonly_for_all_roles(client, monkeypatch, role):
    """字典/参数列表对三角色只读开放。"""
    _login(monkeypatch, role)
    monkeypatch.setattr("service.dict_service.list_dicts", lambda *a: [])
    monkeypatch.setattr("service.dict_service.list_dicts_total", lambda *a: 0)
    monkeypatch.setattr("service.config_service.list_configs", lambda *a: [])
    monkeypatch.setattr("service.config_service.list_configs_total", lambda *a: 0)
    assert client.get("/api/data-dicts", headers=_HEADER).status_code == 200
    assert client.get("/api/system-configs", headers=_HEADER).status_code == 200


def test_dict_write_requires_admin(client, monkeypatch):
    """字典新增/修改/删除仅管理员，越权 1003。"""

    def deny(token, allow_roles):
        from common.exception import ForbiddenError

        raise ForbiddenError()

    monkeypatch.setattr("service.auth_service.check_permission", deny)
    assert (
        client.post("/api/data-dicts", json={}, headers=_HEADER).get_json()["code"]
        == 1003
    )
    assert (
        client.put("/api/data-dicts/1", json={}, headers=_HEADER).get_json()["code"]
        == 1003
    )
    assert (
        client.delete("/api/data-dicts/1", headers=_HEADER).get_json()["code"] == 1003
    )


def test_config_write_requires_admin(client, monkeypatch):
    """参数新增/修改仅管理员，越权 1003。"""

    def deny(token, allow_roles):
        from common.exception import ForbiddenError

        raise ForbiddenError()

    monkeypatch.setattr("service.auth_service.check_permission", deny)
    assert (
        client.post("/api/system-configs", json={}, headers=_HEADER).get_json()["code"]
        == 1003
    )
    assert (
        client.put("/api/system-configs/1", json={}, headers=_HEADER).get_json()["code"]
        == 1003
    )


def test_dict_duplicate_maps_409_8001(client, monkeypatch):
    """字典重复 → 409 / 8001。"""
    _login(monkeypatch)
    monkeypatch.setattr(
        "service.dict_service.create_dict",
        lambda *a: (_ for _ in ()).throw(DictEntryExistsError()),
    )
    resp = client.post("/api/data-dicts", json={}, headers=_HEADER)
    assert resp.status_code == 409
    assert resp.get_json()["code"] == 8001


def test_config_not_found_maps_404_8002(client, monkeypatch):
    """参数不存在 → 404 / 8002。"""
    _login(monkeypatch)
    monkeypatch.setattr(
        "service.config_service.update_config",
        lambda *a: (_ for _ in ()).throw(ConfigNotFoundError()),
    )
    resp = client.put("/api/system-configs/99", json={}, headers=_HEADER)
    assert resp.status_code == 404
    assert resp.get_json()["code"] == 8002


def test_all_new_endpoints_require_login(client):
    """七个新接口均需登录。"""
    from common.exception import UnauthorizedError

    def deny(token, allow_roles):
        raise UnauthorizedError()

    import service.auth_service as auth_service

    saved = auth_service.check_permission
    auth_service.check_permission = deny
    try:
        cases = [
            ("get", "/api/data-dicts"),
            ("post", "/api/data-dicts"),
            ("put", "/api/data-dicts/1"),
            ("delete", "/api/data-dicts/1"),
            ("get", "/api/system-configs"),
            ("post", "/api/system-configs"),
            ("put", "/api/system-configs/1"),
        ]
        for method, path in cases:
            resp = getattr(client, method)(path, headers=_HEADER)
            assert resp.status_code == 401, path
            assert resp.get_json()["code"] == 1002
    finally:
        auth_service.check_permission = saved
