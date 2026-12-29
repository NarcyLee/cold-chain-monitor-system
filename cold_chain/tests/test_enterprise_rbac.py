"""企业负责人/企业管理员/操作员/质检员角色权限体系单元测试。

覆盖：
1. check_permission：企业负责人本企业全权限、企业管理员继承管理员级权限但不越权
   操作员动作、操作员/质检员边界；
2. 邀请码：企业负责人可生成企业管理员/操作员/质检员邀请码，企业管理员仅可生成
   操作员/质检员且后端二次拦截，禁止生成负责人邀请码，员工注册自动绑定角色；
3. 成员管理权限：企业管理员仅可管理操作员/质检员，不能修改负责人或其他管理员；
   企业负责人可启停全部成员但不可降级/禁用负责人自身，角色仅操作员/质检员互转；
4. 车辆档案与告警/报表/审计权限边界；
5. 路由级二次校验（出库调度/签收/运输路线写操作禁止企业管理员）。

全程 monkeypatch model / service 层与权限校验，不连接数据库。
"""

import pytest
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from common import tenant
from common.constants import (
    ROLE_ADMIN,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
    STATUS_USER_ENABLED,
)
from common.exception import (
    BusinessError,
    ForbiddenError,
    InvalidRoleError,
    RoleChangeForbiddenError,
)
from common.resp import fail
from dto.enterprise_dto import InviteCreateDTO
from route import (
    archive_bp,
    audit_bp,
    dispatch_bp,
    enterprise_bp,
    monitor_bp,
    report_bp,
    stat_bp,
    transport_bp,
)
from service import (
    archive_service,
    audit_service,
    auth_service,
    dispatch_service,
    enterprise_service,
    monitor_service,
    report_service,
    stat_service,
    transport_service,
    user_service,
)

_DISPATCH_OK = {
    "vehicle_id": 7,
    "origin": "上海冷库",
    "destination": "杭州仓",
    "waypoints": "苏州",
    "location": "杭州仓",
}


@pytest.fixture(autouse=True)
def _reset_ctx():
    """用例前后重置租户与角色上下文，避免串扰。"""
    tenant.reset_current_enterprise_id()
    yield
    tenant.reset_current_enterprise_id()


# ===================================================================
# 1. check_permission 角色体系
# ===================================================================


def _stub_perm(monkeypatch, role, enterprise_id=7, must_change=0):
    logs = []
    payload = {
        "user_id": 1,
        "username": "u1",
        "role": role,
        "enterprise_id": enterprise_id,
    }
    monkeypatch.setattr(auth_service, "_verify_token", lambda token: payload)
    monkeypatch.setattr(
        auth_service.user_model,
        "get_user_by_id",
        lambda uid: {
            "id": 1,
            "username": "u1",
            "role": role,
            "status": STATUS_USER_ENABLED,
            "enterprise_id": enterprise_id,
            "must_change": must_change,
        },
    )
    monkeypatch.setattr(
        auth_service,
        "write_log",
        lambda operator, op_type, content, ip: logs.append(
            (operator, op_type, content)
        ),
    )
    return logs


@pytest.mark.parametrize(
    "allow_roles",
    [
        [ROLE_OPERATOR],
        [ROLE_INSPECTOR],
        [ROLE_ADMIN],
        [ROLE_ENTERPRISE_ADMIN],
        [ROLE_ADMIN, ROLE_OPERATOR],
    ],
)
def test_owner_has_all_permissions_in_enterprise(monkeypatch, allow_roles):
    """企业负责人拥有本企业全部权限，并自动写入本企业租户上下文。"""
    _stub_perm(monkeypatch, ROLE_ENTERPRISE_OWNER, enterprise_id=9)
    result = auth_service.check_permission("T", allow_roles)
    assert result["role"] == ROLE_ENTERPRISE_OWNER
    assert tenant.get_current_enterprise_id() == 9


def test_owner_blocked_only_by_must_change(monkeypatch):
    """企业负责人 must_change=1 时仍受首次登录强制修改拦截。"""
    from common.exception import ForceChangeRequiredError

    _stub_perm(monkeypatch, ROLE_ENTERPRISE_OWNER, enterprise_id=9, must_change=1)
    with pytest.raises(ForceChangeRequiredError):
        auth_service.check_permission("T", [ROLE_ADMIN])


def test_enterprise_admin_allowed_admin_level(monkeypatch):
    """企业管理员在含 ROLE_ADMIN 的准入接口放行（本企业范围）。"""
    _stub_perm(monkeypatch, ROLE_ENTERPRISE_ADMIN, enterprise_id=7)
    result = auth_service.check_permission("T", [ROLE_ADMIN, ROLE_OPERATOR])
    assert result["role"] == ROLE_ENTERPRISE_ADMIN
    assert tenant.get_current_enterprise_id() == 7


def test_enterprise_admin_denied_operator_only(monkeypatch):
    """企业管理员不继承操作员专属动作（新建批次等 [ROLE_OPERATOR] 白名单）。"""
    logs = _stub_perm(monkeypatch, ROLE_ENTERPRISE_ADMIN, enterprise_id=7)
    with pytest.raises(ForbiddenError) as exc:
        auth_service.check_permission("T", [ROLE_OPERATOR])
    assert exc.value.code == 1003
    assert logs[-1][1] == "forbidden_access"


def test_enterprise_admin_denied_inspector_only(monkeypatch):
    """企业管理员不自动获得质检员专属权限（提交质检）。"""
    _stub_perm(monkeypatch, ROLE_ENTERPRISE_ADMIN, enterprise_id=7)
    with pytest.raises(ForbiddenError):
        auth_service.check_permission("T", [ROLE_INSPECTOR])


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_INSPECTOR])
def test_operator_inspector_cannot_access_admin_whitelist(monkeypatch, role):
    """操作员、质检员不可访问档案/告警报表等管理员白名单接口。"""
    _stub_perm(monkeypatch, role, enterprise_id=7)
    with pytest.raises(ForbiddenError):
        auth_service.check_permission("T", [ROLE_ADMIN])


# ===================================================================
# 2. 邀请码角色范围与后端二次拦截
# ===================================================================


def _stub_invite_service(monkeypatch):
    state = {"inserted": []}
    monkeypatch.setattr(
        enterprise_service.enterprise_model, "get_invite_by_code", lambda code: None
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "insert_invite",
        lambda data: state["inserted"].append(data) or 1,
    )
    monkeypatch.setattr(enterprise_service, "write_log", lambda *a, **k: None)
    return state


def test_invite_dto_allows_enterprise_admin_target():
    """邀请码 DTO 允许目标角色包含企业管理员（具体由服务层按登录角色二次校验）。"""
    dto = InviteCreateDTO.from_dict({"target_role": ROLE_ENTERPRISE_ADMIN})
    assert dto.target_role == ROLE_ENTERPRISE_ADMIN


def test_invite_dto_rejects_owner_target():
    """禁止生成企业负责人邀请码（企业负责人唯一，仅注册自动生成）。"""
    with pytest.raises(InvalidRoleError) as exc:
        InviteCreateDTO.from_dict({"target_role": ROLE_ENTERPRISE_OWNER})
    assert exc.value.code == 2006


def test_owner_can_invite_admin_operator_inspector(monkeypatch):
    """企业负责人可生成企业管理员、仓库操作员、质检员邀请码。"""
    state = _stub_invite_service(monkeypatch)
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_OWNER)
    roles = [ROLE_ENTERPRISE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR]
    for role in roles:
        record = enterprise_service.create_invite({"target_role": role}, "owner01")
        assert record["target_role"] == role
    assert [item["target_role"] for item in state["inserted"]] == roles


def test_enterprise_admin_cannot_invite_admin(monkeypatch):
    """企业管理员生成企业管理员邀请码被后端强制拦截 → 403/1003。"""
    state = _stub_invite_service(monkeypatch)
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_ADMIN)
    with pytest.raises(ForbiddenError) as exc:
        enterprise_service.create_invite(
            {"target_role": ROLE_ENTERPRISE_ADMIN}, "boss01"
        )
    assert exc.value.code == 1003
    assert state["inserted"] == []


def test_enterprise_admin_can_invite_operator_and_inspector(monkeypatch):
    """企业管理员可正常生成仓库操作员、质检员邀请码。"""
    state = _stub_invite_service(monkeypatch)
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_ADMIN)
    for role in (ROLE_OPERATOR, ROLE_INSPECTOR):
        record = enterprise_service.create_invite({"target_role": role}, "boss01")
        assert record["target_role"] == role
    assert len(state["inserted"]) == 2


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_INSPECTOR])
def test_operator_inspector_cannot_create_invite(monkeypatch, role):
    """操作员、质检员无生成邀请码权限。"""
    _stub_invite_service(monkeypatch)
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(role)
    with pytest.raises(ForbiddenError):
        enterprise_service.create_invite({"target_role": ROLE_OPERATOR}, "u1")


def test_unknown_role_defaults_to_non_owner_invite_scope(monkeypatch):
    """未设置角色上下文时按最小权限（非负责人）限制，不能生成企业管理员邀请码。"""
    _stub_invite_service(monkeypatch)
    tenant.set_current_enterprise_id(7)
    with pytest.raises(ForbiddenError):
        enterprise_service.create_invite(
            {"target_role": ROLE_ENTERPRISE_ADMIN}, "boss01"
        )


def test_employee_register_uses_invited_target_role(monkeypatch):
    """员工凭邀请码注册后自动绑定邀请码预设角色（企业管理员）。"""
    state = {"inserted_user": None}
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_invite_by_code",
        lambda code: {
            "id": 11,
            "enterprise_id": 7,
            "invite_code": code,
            "target_role": ROLE_ENTERPRISE_ADMIN,
            "expires_at": "2099-01-01 00:00:00",
            "consumed": 0,
        },
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_enterprise_by_id",
        lambda eid: {"id": eid, "name": "鲜达", "status": 1},
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "consume_invite",
        lambda invite_id, username: 1,
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "allocate_account_serial",
        lambda enterprise_id, role_code: 1,
    )
    monkeypatch.setattr(
        enterprise_service.user_model, "get_user_by_username", lambda name: None
    )

    def fake_insert(data):
        state["inserted_user"] = data
        return 1

    monkeypatch.setattr(enterprise_service.user_model, "insert_user", fake_insert)
    monkeypatch.setattr(
        enterprise_service, "hash_password", lambda pwd: "hashed:" + pwd
    )
    monkeypatch.setattr(enterprise_service, "write_log", lambda *a, **k: None)
    # 注册后回查用户：模拟入库后返回
    monkeypatch.setattr(
        enterprise_service.user_model,
        "get_user_by_username",
        lambda name: state["inserted_user"],
    )
    result = enterprise_service.register_employee(
        {
            "username": "staff01",
            "password": "pass12345",
            "invite_code": "ABCD2345",
            "enterprise_name": "鲜达",
        }
    )
    assert state["inserted_user"]["role"] == ROLE_ENTERPRISE_ADMIN
    assert state["inserted_user"]["enterprise_id"] == 7
    assert result["role"] == ROLE_ENTERPRISE_ADMIN


def test_employee_register_rejects_owner_invite(monkeypatch):
    """即使存在负责人邀请码记录也不可注册出第二个企业负责人。"""
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_invite_by_code",
        lambda code: {
            "id": 11,
            "enterprise_id": 7,
            "invite_code": code,
            "target_role": ROLE_ENTERPRISE_OWNER,
            "expires_at": "2099-01-01 00:00:00",
            "consumed": 0,
        },
    )
    from common.exception import InviteCodeInvalidError

    with pytest.raises(InviteCodeInvalidError):
        enterprise_service.register_employee(
            {
                "username": "staff01",
                "password": "pass12345",
                "invite_code": "ABCD2345",
                "enterprise_name": "鲜达",
            }
        )


# ===================================================================
# 3. 成员管理权限
# ===================================================================


def _stub_member(monkeypatch, target):
    updated = []
    monkeypatch.setattr(
        enterprise_service.user_model, "get_user_by_id", lambda uid: target
    )
    monkeypatch.setattr(
        enterprise_service.user_model,
        "update_user",
        lambda uid, fields: updated.append((uid, fields)) or 1,
    )
    monkeypatch.setattr(enterprise_service, "write_log", lambda *a, **k: None)
    return updated


def test_owner_can_toggle_enterprise_admin(monkeypatch):
    """企业负责人可启用/禁用本企业全部成员（含企业管理员）。"""
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_OWNER)
    updated = _stub_member(
        monkeypatch,
        {"id": 2, "username": "boss01", "role": ROLE_ENTERPRISE_ADMIN, "status": 1},
    )
    enterprise_service.update_member(2, {"status": 0}, "owner01")
    assert updated == [(2, {"status": 0})]


def test_owner_can_switch_operator_inspector_role(monkeypatch):
    """企业负责人可修改普通成员角色（操作员/质检员互转）。"""
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_OWNER)
    updated = _stub_member(
        monkeypatch,
        {"id": 3, "username": "staff01", "role": ROLE_OPERATOR, "status": 1},
    )
    enterprise_service.update_member(3, {"role": ROLE_INSPECTOR}, "owner01")
    assert updated == [(3, {"role": ROLE_INSPECTOR})]


def test_owner_cannot_change_own_role(monkeypatch):
    """企业负责人不能修改自己的角色（2005）。"""
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_OWNER)
    _stub_member(
        monkeypatch,
        {"id": 1, "username": "owner01", "role": ROLE_ENTERPRISE_OWNER, "status": 1},
    )
    with pytest.raises(RoleChangeForbiddenError) as exc:
        enterprise_service.update_member(1, {"role": ROLE_OPERATOR}, "owner01")
    assert exc.value.code == 2005


def test_owner_account_cannot_be_disabled(monkeypatch):
    """企业负责人账号不可被禁用/降级。"""
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_ADMIN)
    _stub_member(
        monkeypatch,
        {"id": 1, "username": "owner01", "role": ROLE_ENTERPRISE_OWNER, "status": 1},
    )
    with pytest.raises(ForbiddenError):
        enterprise_service.update_member(1, {"status": 0}, "boss01")


def test_enterprise_admin_manages_operator_status(monkeypatch):
    """企业管理员可启用/禁用操作员、质检员。"""
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_ADMIN)
    updated = _stub_member(
        monkeypatch,
        {"id": 3, "username": "staff01", "role": ROLE_OPERATOR, "status": 1},
    )
    enterprise_service.update_member(3, {"status": 0}, "boss01")
    assert updated == [(3, {"status": 0})]


def test_enterprise_admin_switches_operator_inspector_role(monkeypatch):
    """企业管理员支持操作员、质检员之间角色互转。"""
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_ADMIN)
    updated = _stub_member(
        monkeypatch,
        {"id": 3, "username": "staff01", "role": ROLE_INSPECTOR, "status": 1},
    )
    enterprise_service.update_member(3, {"role": ROLE_OPERATOR}, "boss01")
    assert updated == [(3, {"role": ROLE_OPERATOR})]


def test_enterprise_admin_cannot_modify_owner_role(monkeypatch):
    """企业管理员不可修改企业负责人角色。"""
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_ADMIN)
    _stub_member(
        monkeypatch,
        {"id": 1, "username": "owner01", "role": ROLE_ENTERPRISE_OWNER, "status": 1},
    )
    with pytest.raises(ForbiddenError):
        enterprise_service.update_member(1, {"role": ROLE_OPERATOR}, "boss01")


def test_enterprise_admin_cannot_modify_other_admin(monkeypatch):
    """企业管理员不可修改其他企业管理员的角色或状态。"""
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_ADMIN)
    _stub_member(
        monkeypatch,
        {"id": 2, "username": "admin02", "role": ROLE_ENTERPRISE_ADMIN, "status": 1},
    )
    with pytest.raises(ForbiddenError):
        enterprise_service.update_member(2, {"role": ROLE_OPERATOR}, "boss01")
    with pytest.raises(ForbiddenError):
        enterprise_service.update_member(2, {"status": 0}, "boss01")


def test_member_update_dto_blocks_admin_role_assign():
    """成员角色修改 DTO 仅允许操作员/质检员互转，禁止提权为管理员/负责人。"""
    from dto.enterprise_dto import MemberUpdateDTO

    with pytest.raises(InvalidRoleError):
        MemberUpdateDTO.from_dict({"role": ROLE_ENTERPRISE_ADMIN})
    with pytest.raises(InvalidRoleError):
        MemberUpdateDTO.from_dict({"role": ROLE_ENTERPRISE_OWNER})
    assert MemberUpdateDTO.from_dict({"role": ROLE_OPERATOR}).fields == {
        "role": ROLE_OPERATOR
    }


def test_enterprise_admin_cannot_reset_owner_or_admin_password(monkeypatch):
    """企业管理员仅可重置操作员、质检员密码。"""
    tenant.set_current_enterprise_id(7)
    tenant.set_current_role(ROLE_ENTERPRISE_ADMIN)
    _stub_member(
        monkeypatch,
        {"id": 1, "username": "owner01", "role": ROLE_ENTERPRISE_OWNER, "status": 1},
    )
    with pytest.raises(ForbiddenError):
        enterprise_service.reset_member_password(
            1, {"new_password": "newpass123"}, "boss01"
        )
    _stub_member(
        monkeypatch,
        {"id": 2, "username": "admin02", "role": ROLE_ENTERPRISE_ADMIN, "status": 1},
    )
    with pytest.raises(ForbiddenError):
        enterprise_service.reset_member_password(
            2, {"new_password": "newpass123"}, "boss01"
        )


# ===================================================================
# 4. 账号管理越权防护（企业角色不能创建平台管理员 / 降级负责人）
# ===================================================================


def test_tenant_admin_cannot_create_platform_admin_account():
    """企业管理员/企业负责人不可通过账号管理接口创建平台管理员角色。"""
    for role in (ROLE_ENTERPRISE_ADMIN, ROLE_ENTERPRISE_OWNER):
        tenant.set_current_role(role)
        with pytest.raises(ForbiddenError):
            user_service.create_user(
                {"username": "bad01", "password": "pass12345", "role": ROLE_ADMIN},
                "u1",
            )


def test_owner_account_protected_in_user_service(monkeypatch):
    """账号管理接口不可降级或禁用企业负责人账号。"""
    tenant.set_current_role(ROLE_ENTERPRISE_OWNER)
    monkeypatch.setattr(
        user_service.user_model,
        "get_user_by_id",
        lambda uid: {"id": 1, "username": "owner01", "role": ROLE_ENTERPRISE_OWNER},
    )
    monkeypatch.setattr(user_service, "write_log", lambda *a, **k: None)
    with pytest.raises(ForbiddenError):
        user_service.update_user(1, {"status": 0}, "u1")
    with pytest.raises(ForbiddenError):
        user_service.update_user(1, {"role": ROLE_OPERATOR}, "u1")


# ===================================================================
# 5. 路由级二次拦截：企业管理员不做操作员流转动作
# ===================================================================


def _route_client(monkeypatch, role):
    app = Flask(__name__)
    for bp in (
        dispatch_bp.dispatch_bp,
        transport_bp.transport_bp,
        enterprise_bp.enterprise_bp,
    ):
        app.register_blueprint(bp)

    @app.errorhandler(BusinessError)
    def _handle_business(error):
        return jsonify(error.to_response()), error.http_status

    @app.errorhandler(HTTPException)
    def _handle_http(error):
        if error.code in (404, 405):
            return jsonify(fail(1004, "请求路径或方法不存在")), 404
        return jsonify(fail(1001, error.description or error.name)), error.code

    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, allow_roles: {"username": "u1", "role": role, "user_id": 1},
    )
    return app.test_client()


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("post", "/api/batches/1/dispatch", _DISPATCH_OK),
        ("post", "/api/batches/1/sign", {}),
        ("post", "/api/routes", {"batch_no": "B1", "origin": "A", "destination": "B"}),
        ("put", "/api/routes/1/status", {"status": "in_progress"}),
    ],
)
def test_enterprise_admin_blocked_from_operator_pipeline_actions(
    monkeypatch, method, path, body
):
    """企业管理员不可出库调度、签收、填写运输路线（后端二次拦截 403/1003）。"""
    client = _route_client(monkeypatch, ROLE_ENTERPRISE_ADMIN)
    response = getattr(client, method)(
        path, json=body, headers={"Authorization": "Bearer T"}
    )
    assert response.status_code == 403
    assert response.get_json()["code"] == 1003


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_ADMIN, ROLE_ENTERPRISE_OWNER])
def test_pipeline_actions_allowed_for_operator_admin_owner(monkeypatch, role):
    """操作员、管理员（兼容）、企业负责人可执行出库调度/签收/路线维护。"""
    monkeypatch.setattr(
        dispatch_service, "dispatch_outbound", lambda *a, **k: {"ok": True}
    )
    monkeypatch.setattr(transport_service, "create_route", lambda *a, **k: {"id": 1})
    monkeypatch.setattr(transport_service, "update_status", lambda *a, **k: {"id": 1})
    monkeypatch.setattr(
        dispatch_service, "sign_off", lambda *a, **k: {"status": "completed"}
    )
    client = _route_client(monkeypatch, role)
    headers = {"Authorization": "Bearer T"}
    assert (
        client.post(
            "/api/batches/1/dispatch", json=_DISPATCH_OK, headers=headers
        ).status_code
        == 200
    )
    assert (
        client.post("/api/batches/1/sign", json={}, headers=headers).status_code == 200
    )
    assert (
        client.post(
            "/api/routes",
            json={"batch_no": "B1", "origin": "A", "destination": "B"},
            headers=headers,
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/api/routes/1/status", json={"status": "in_progress"}, headers=headers
        ).status_code
        == 200
    )


def test_enterprise_owner_can_access_enterprise_management_route(monkeypatch):
    """企业负责人可访问企业信息/成员/邀请码接口（路由白名单保持 enterprise_admin）。"""
    client = _route_client(monkeypatch, ROLE_ENTERPRISE_OWNER)
    seen = []
    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, allow_roles: seen.append(list(allow_roles))
        or {"username": "owner01", "role": ROLE_ENTERPRISE_OWNER, "user_id": 1},
    )
    monkeypatch.setattr("service.enterprise_service.list_invites", lambda: [])
    response = client.get(
        "/api/enterprise/invites", headers={"Authorization": "Bearer T"}
    )
    assert response.status_code == 200
    assert seen[-1] == [ROLE_ENTERPRISE_ADMIN]


# ===================================================================
# 6. 车辆档案状态输出与权限边界（纯函数 / SQL 断言）
# ===================================================================


def test_vehicle_list_select_includes_status(monkeypatch):
    """车辆档案列表 SELECT 追加 status 字段，便于展示空闲/运输状态。"""
    from model import archive_model

    seen = []

    def fake_query(sql, params=()):
        seen.append(sql)
        return []

    monkeypatch.setattr(archive_model, "execute_query", fake_query)
    archive_model.list_vehicles({"plate_no": "沪A"}, 1, 10)
    assert "status" in seen[-1]
    assert "plate_no LIKE %s" in seen[-1]


def test_idle_vehicle_list_includes_status(monkeypatch):
    """出库下拉空闲车辆列表返回 status 字段（只读）。"""
    from model import archive_model

    seen = []

    def fake_query(sql, params=()):
        seen.append((sql, params))
        return []

    monkeypatch.setattr(archive_model, "execute_query", fake_query)
    archive_model.list_idle_vehicles()
    assert "status" in seen[-1][0]
    assert "status = %s" in seen[-1][0]


# ===================================================================
# 7. 告警、统计报表、审计、报表导出与车辆档案路由权限
# ===================================================================

_HEADER = {"Authorization": "Bearer T"}


def _full_client(monkeypatch):
    """挂载告警/报表/审计/档案/调度/企业蓝图，使用真实 check_permission 校验。"""
    app = Flask(__name__)
    for bp in (
        monitor_bp.monitor_bp,
        stat_bp.stat_bp,
        audit_bp.audit_bp,
        report_bp.report_bp,
        archive_bp.archive_bp,
        dispatch_bp.dispatch_bp,
        enterprise_bp.enterprise_bp,
    ):
        app.register_blueprint(bp)

    @app.errorhandler(BusinessError)
    def _handle_business(error):
        return jsonify(error.to_response()), error.http_status

    @app.errorhandler(HTTPException)
    def _handle_http(error):
        if error.code in (404, 405):
            return jsonify(fail(1004, "请求路径或方法不存在")), 404
        return jsonify(fail(1001, error.description or error.name)), error.code

    return app.test_client()


@pytest.mark.parametrize(
    "role",
    [ROLE_ENTERPRISE_OWNER, ROLE_ENTERPRISE_ADMIN, ROLE_OPERATOR, ROLE_ADMIN],
)
def test_alarm_confirm_allowed_roles_and_remark(monkeypatch, role):
    """企业负责人、企业管理员、操作员、兼容管理员可确认告警并写入备注。"""
    _stub_perm(monkeypatch, role)
    seen = {}

    def fake_confirm(alarm_id, operator, remark=""):
        seen.update({"alarm_id": alarm_id, "operator": operator, "remark": remark})
        return {"id": alarm_id, "status": "confirmed"}

    monkeypatch.setattr(monitor_service, "confirm_alarm", fake_confirm)
    resp = _full_client(monkeypatch).post(
        "/api/alarms/5/confirm", json={"remark": "已通知仓库"}, headers=_HEADER
    )
    assert resp.status_code == 200
    assert seen == {"alarm_id": 5, "operator": "u1", "remark": "已通知仓库"}


def test_alarm_confirm_denied_for_inspector(monkeypatch):
    """质检员仅查看告警，不可确认告警（403/1003）。"""
    _stub_perm(monkeypatch, ROLE_INSPECTOR)
    monkeypatch.setattr(
        monitor_service,
        "confirm_alarm",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("质检员不应调用确认")),
    )
    resp = _full_client(monkeypatch).post(
        "/api/alarms/5/confirm", json={"remark": "x"}, headers=_HEADER
    )
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003


@pytest.mark.parametrize(
    "role",
    [
        ROLE_ENTERPRISE_OWNER,
        ROLE_ENTERPRISE_ADMIN,
        ROLE_ADMIN,
        ROLE_OPERATOR,
        ROLE_INSPECTOR,
    ],
)
def test_statistics_readable_for_all_roles(monkeypatch, role):
    """统计报表只读对所有角色开放（含企业负责人/企业管理员）。"""
    _stub_perm(monkeypatch, role)
    monkeypatch.setattr(stat_service, "overview", lambda *a, **k: {"batch_total": 3})
    resp = _full_client(monkeypatch).get("/api/statistics/overview", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["batch_total"] == 3


@pytest.mark.parametrize(
    "role", [ROLE_ENTERPRISE_OWNER, ROLE_ENTERPRISE_ADMIN, ROLE_ADMIN]
)
def test_audit_readable_for_owner_admin(monkeypatch, role):
    """审计分析仅企业负责人、企业管理员（及兼容管理员）可查看本企业日志。"""
    _stub_perm(monkeypatch, role)
    monkeypatch.setattr(audit_service, "overview", lambda *a, **k: {"log_total": 2})
    resp = _full_client(monkeypatch).get("/api/audit/overview", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["log_total"] == 2


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_INSPECTOR])
def test_audit_denied_for_operator_inspector(monkeypatch, role):
    """操作员、质检员不可访问审计分析（403/1003）。"""
    _stub_perm(monkeypatch, role)
    resp = _full_client(monkeypatch).get("/api/audit/overview", headers=_HEADER)
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003


@pytest.mark.parametrize(
    "role", [ROLE_ENTERPRISE_OWNER, ROLE_ENTERPRISE_ADMIN, ROLE_OPERATOR, ROLE_ADMIN]
)
def test_report_export_allowed_for_owner_admin_operator(monkeypatch, role):
    """报表导出：负责人、企业管理员、操作员、兼容管理员可导出。"""
    _stub_perm(monkeypatch, role)
    monkeypatch.setattr(
        report_service, "export_summary", lambda *a, **k: ("a,b\n", "summary.csv")
    )
    resp = _full_client(monkeypatch).get("/api/reports/export", headers=_HEADER)
    assert resp.status_code == 200


def test_report_export_denied_for_inspector(monkeypatch):
    """质检员不可导出报表（403/1003）。"""
    _stub_perm(monkeypatch, ROLE_INSPECTOR)
    resp = _full_client(monkeypatch).get("/api/reports/export", headers=_HEADER)
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003


def _stub_archive(monkeypatch):
    """车辆档案服务替身：列表返回含 status 字段，写操作返回新对象。"""
    monkeypatch.setattr(
        archive_service,
        "list_vehicles",
        lambda *a, **k: [{"id": 1, "plate_no": "沪A12345", "status": "idle"}],
    )
    monkeypatch.setattr(archive_service, "list_vehicles_total", lambda *a, **k: 1)
    monkeypatch.setattr(archive_service, "create_vehicle", lambda *a, **k: {"id": 1})
    monkeypatch.setattr(archive_service, "update_vehicle", lambda *a, **k: {"id": 1})


@pytest.mark.parametrize(
    "role", [ROLE_ENTERPRISE_OWNER, ROLE_ENTERPRISE_ADMIN, ROLE_ADMIN, ROLE_INSPECTOR]
)
def test_vehicle_list_readable_for_owner_admin_inspector(monkeypatch, role):
    """车辆列表返回 idle/transporting 状态：负责人/管理员/质检员只读可查。"""
    _stub_perm(monkeypatch, role)
    _stub_archive(monkeypatch)
    resp = _full_client(monkeypatch).get("/api/vehicles", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["list"][0]["status"] == "idle"


@pytest.mark.parametrize(
    "role", [ROLE_ENTERPRISE_OWNER, ROLE_ENTERPRISE_ADMIN, ROLE_ADMIN]
)
def test_vehicle_write_allowed_for_owner_admin(monkeypatch, role):
    """车辆档案新增/编辑：企业负责人、企业管理员、兼容管理员可维护。"""
    _stub_perm(monkeypatch, role)
    _stub_archive(monkeypatch)
    client = _full_client(monkeypatch)
    assert client.post("/api/vehicles", json={}, headers=_HEADER).status_code == 200
    assert client.put("/api/vehicles/1", json={}, headers=_HEADER).status_code == 200


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_INSPECTOR])
def test_vehicle_write_denied_for_operator_inspector(monkeypatch, role):
    """操作员仅可选用空闲车辆，质检员仅查看，均不可新增/修改车辆档案。"""
    _stub_perm(monkeypatch, role)
    _stub_archive(monkeypatch)
    client = _full_client(monkeypatch)
    for method in ("post", "put"):
        path = "/api/vehicles" if method == "post" else "/api/vehicles/1"
        resp = getattr(client, method)(path, json={}, headers=_HEADER)
        assert resp.status_code == 403
        assert resp.get_json()["code"] == 1003


@pytest.mark.parametrize(
    "role",
    [ROLE_ENTERPRISE_OWNER, ROLE_ENTERPRISE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
)
def test_available_vehicles_readable_for_all_roles(monkeypatch, role):
    """出库空闲车辆下拉对负责人/企业管理员/操作员/质检员只读开放（含 status）。"""
    _stub_perm(monkeypatch, role)
    monkeypatch.setattr(
        dispatch_service,
        "available_vehicles",
        lambda: [{"id": 7, "plate_no": "沪A12345", "status": "idle"}],
    )
    resp = _full_client(monkeypatch).get("/api/vehicles/available", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"][0]["status"] == "idle"


@pytest.mark.parametrize("role", [ROLE_ENTERPRISE_OWNER, ROLE_ENTERPRISE_ADMIN])
def test_enterprise_member_list_allowed_for_owner_and_admin(monkeypatch, role):
    """成员列表：企业负责人、企业管理员均可查看本企业成员。"""
    _stub_perm(monkeypatch, role)
    monkeypatch.setattr(enterprise_service, "list_members", lambda *a, **k: [])
    monkeypatch.setattr(enterprise_service, "list_members_total", lambda *a, **k: 0)
    resp = _full_client(monkeypatch).get("/api/enterprise/members", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["total"] == 0


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_INSPECTOR])
def test_enterprise_member_list_denied_for_operator_inspector(monkeypatch, role):
    """操作员、质检员无成员管理权限（403/1003）。"""
    _stub_perm(monkeypatch, role)
    resp = _full_client(monkeypatch).get("/api/enterprise/members", headers=_HEADER)
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003
