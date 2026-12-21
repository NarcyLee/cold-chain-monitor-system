"""扫码质检轻量批次查询接口单元测试。

按分层覆盖：
1. dto 层：批次编号必填、限长校验（1001）；
2. service 层：精确查询复用 get_batch_by_no、成功返回精简字段、批次不存在抛 3005；
3. route 层：参数透传、三角色只读白名单、响应结构。

全程 monkeypatch model/权限，不连数据库、不签发真实 JWT；不改变三态枚举、
不新增流转业务，仅验证查询展示。
"""

import pytest
from flask import Flask, jsonify

from common.constants import BATCH_STATUS_NEW
from common.exception import BatchNotFoundError, BusinessError, ValidationError
from dto.batch_dto import BatchLookupDTO
from route import batch_bp
from service import batch_service

# -------------------- dto 层 --------------------


def test_lookup_dto_requires_batch_no():
    """批次编号缺失 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        BatchLookupDTO.from_dict({})
    assert exc.value.code == 1001


def test_lookup_dto_rejects_overlong_batch_no():
    """批次编号超长（>64）→ 1001。"""
    with pytest.raises(ValidationError) as exc:
        BatchLookupDTO.from_dict({"batch_no": "B" * 65})
    assert exc.value.code == 1001


def test_lookup_dto_strips_and_accepts():
    """合法编号去空白后保留。"""
    assert BatchLookupDTO.from_dict({"batch_no": "  B001  "}).batch_no == "B001"


# -------------------- service 层 --------------------


def test_lookup_batch_success_returns_brief_fields(monkeypatch):
    """复用 get_batch_by_no，成功仅返回扫码所需精简字段。"""
    seen = {}

    def fake_get(no):
        seen["no"] = no
        return {
            "batch_no": no,
            "product_name": "生鲜番茄",
            "category": "蔬菜",
            "status": BATCH_STATUS_NEW,
            "created_at": "2026-01-01 08:00:00",
            # 内部字段不应暴露给移动端
            "override_temp_upper": 8,
            "template_id": 3,
        }

    monkeypatch.setattr("model.batch_model.get_batch_by_no", fake_get)
    result = batch_service.lookup_batch("B001")
    assert seen["no"] == "B001"
    assert set(result) == {
        "batch_no",
        "product_name",
        "category",
        "status",
        "created_at",
    }
    assert result["batch_no"] == "B001"
    assert result["status"] == BATCH_STATUS_NEW


def test_lookup_batch_not_found(monkeypatch):
    """批次不存在 → 3005，与详情查询口径一致。"""
    monkeypatch.setattr("model.batch_model.get_batch_by_no", lambda no: None)
    with pytest.raises(BatchNotFoundError) as exc:
        batch_service.lookup_batch("X")
    assert exc.value.code == 3005


def test_lookup_batch_invalid_no_not_hit_model(monkeypatch):
    """非法编号在 DTO 层拦截，不触达 model。"""
    monkeypatch.setattr(
        "model.batch_model.get_batch_by_no",
        lambda no: pytest.fail("不应触达 model"),
    )
    with pytest.raises(ValidationError):
        batch_service.lookup_batch("")


# -------------------- route 层 --------------------


@pytest.fixture
def lookup_client(monkeypatch):
    """仅注册 batch 蓝图的轻量应用，替换权限校验为全角色放行。"""
    app = Flask(__name__)
    app.register_blueprint(batch_bp.batch_bp)
    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, roles: {"username": "inspector", "role": "inspector"},
    )

    @app.errorhandler(BusinessError)
    def handle_business_error(error):
        return jsonify(error.to_response()), error.http_status

    app.config["TESTING"] = True
    return app.test_client()


def test_lookup_route_success(lookup_client, monkeypatch):
    """成功：返回 data 包裹的批次精简信息。"""
    monkeypatch.setattr(
        "service.batch_service.lookup_batch",
        lambda no: {"batch_no": no, "product_name": "生鲜番茄", "status": "new"},
    )
    resp = lookup_client.get("/api/batches/lookup/B001")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["code"] == 0
    assert body["data"]["batch_no"] == "B001"


def test_lookup_route_not_found(lookup_client, monkeypatch):
    """批次不存在 → 3005 响应体。"""
    monkeypatch.setattr(
        "service.batch_service.lookup_batch",
        lambda no: (_ for _ in ()).throw(BatchNotFoundError()),
    )
    resp = lookup_client.get("/api/batches/lookup/X")
    assert resp.get_json()["code"] == 3005


def test_lookup_route_any_role_whitelist(lookup_client, monkeypatch):
    """全角色只读：check_permission 以三角色白名单被调用。"""
    seen = {}

    def fake_check(token, roles):
        seen["roles"] = roles
        return {"username": "inspector", "role": "inspector"}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    monkeypatch.setattr(
        "service.batch_service.lookup_batch",
        lambda no: {"batch_no": no},
    )
    resp = lookup_client.get("/api/batches/lookup/B001")
    assert resp.get_json()["code"] == 0
    assert set(seen["roles"]) == {"admin", "operator", "inspector"}
