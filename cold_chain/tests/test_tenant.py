"""企业多租户 + 邀请码 + 个人中心模块单元测试（FR-23）。

分层覆盖：
1. dto：企业注册 / 邀请码生成 / 员工注册 / 成员修改 / 昵称校验；
2. service：企业注册自动建企业超级管理员、企业名称唯一（9101）；
   邀请码生成（角色/有效期/仅绑定企业账号）、无效/过期/已使用（9103/9104/9105）、
   一次性原子消耗；员工注册归属企业与角色；企业成员管理（9109/2005）；
   个人中心昵称修改、头像白名单（9106）/大小上限（9107）/uuid 安全落盘/默认头像；
3. model：租户上下文非空时自动追加 enterprise_id 过滤与归属写入，上下文为空时
   SQL 与原实现一致（兼容历史老账号）；
4. 权限：check_permission 写入租户上下文；企业超级管理员拥有本企业管理员级权限；
5. route：新增公开接口与 enterprise_admin / 个人中心接口的路由与错误码映射。

全程 monkeypatch 数据访问与日志，不连数据库、不启动服务。
"""

import io
import re

import pytest
from flask import Flask, jsonify
from werkzeug.datastructures import FileStorage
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
    AccountExistsError,
    AvatarTooLargeError,
    AvatarTypeError,
    BusinessError,
    EnterpriseMemberNotFoundError,
    EnterpriseNameExistsError,
    EnterpriseNameMismatchError,
    EnterpriseNotBoundError,
    ForbiddenError,
    InvalidRoleError,
    InviteCodeExpiredError,
    InviteCodeInvalidError,
    InviteCodeUsedError,
    RoleChangeForbiddenError,
    ValidationError,
)
from common.resp import fail
from dto.enterprise_dto import (
    EmployeeRegisterDTO,
    EnterpriseRegisterDTO,
    InviteCreateDTO,
    MemberUpdateDTO,
    ProfileUpdateDTO,
)
from model import (
    alert_model,
    batch_model,
    equipment_model,
    maintenance_order_model,
    notification_model,
    stat_model,
    transport_model,
    user_model,
)
from route import enterprise_bp, profile_bp
from service import auth_service, enterprise_service, profile_service


@pytest.fixture(autouse=True)
def reset_tenant_context():
    """每个用例前后清空租户上下文，避免跨用例串扰。"""
    tenant.reset_current_enterprise_id()
    yield
    tenant.reset_current_enterprise_id()


def _payload(**overrides):
    base = {
        "enterprise_name": "鲜达冷链有限公司",
        "contact_person": "张三",
        "contact_phone": "13800138000",
    }
    base.update(overrides)
    return base


# ===================================================================
# 1. DTO 校验
# ===================================================================


def test_enterprise_register_dto_ok():
    """合法企业注册入参。"""
    dto = EnterpriseRegisterDTO.from_dict(_payload())
    assert dto.enterprise_name == "鲜达冷链有限公司"
    assert dto.contact_person == "张三"
    assert dto.contact_phone == "13800138000"


@pytest.mark.parametrize(
    "field,bad",
    [
        ("enterprise_name", ""),
        ("enterprise_name", "a"),
        ("contact_person", ""),
        ("contact_phone", "abc"),
        ("contact_phone", "123"),
    ],
)
def test_enterprise_register_dto_invalid(field, bad):
    """缺失/过短/电话格式非法 → 1001。"""
    with pytest.raises(ValidationError):
        EnterpriseRegisterDTO.from_dict(_payload(**{field: bad}))


def test_invite_create_dto_defaults():
    """邀请码默认 24 小时有效。"""
    dto = InviteCreateDTO.from_dict({"target_role": ROLE_OPERATOR})
    assert dto.expires_hours == 24


@pytest.mark.parametrize(
    "data,error",
    [
        ({"target_role": "admin"}, InvalidRoleError),
        ({"target_role": ROLE_OPERATOR, "expires_hours": 0}, ValidationError),
        ({"target_role": ROLE_OPERATOR, "expires_hours": 721}, ValidationError),
    ],
)
def test_invite_create_dto_invalid(data, error):
    """目标角色仅 operator/inspector（2006），有效期 1~720（1001）。"""
    with pytest.raises(error):
        InviteCreateDTO.from_dict(data)


def test_employee_register_dto_requires_invite():
    """无邀请码不能注册普通员工账号 → 1001。"""
    with pytest.raises(ValidationError):
        EmployeeRegisterDTO.from_dict({"username": "staff01", "password": "pass12345"})


def test_employee_register_dto_ignores_username_and_validates_password():
    """自动账号规则：DTO 不再校验客户端传入账号；密码过短仍 → 1001。"""
    dto = EmployeeRegisterDTO.from_dict(
        {
            "username": "1bad",
            "password": "pass12345",
            "invite_code": "ABC",
            "enterprise_name": "鲜达",
        }
    )
    assert dto.password == "pass12345"
    assert not hasattr(dto, "username")
    with pytest.raises(ValidationError):
        EmployeeRegisterDTO.from_dict(
            {
                "username": "staff01",
                "password": "123",
                "invite_code": "ABC",
                "enterprise_name": "鲜达",
            }
        )


def test_member_update_dto_whitelist_and_role():
    """成员修改：状态 0/1，角色仅 operator/inspector。"""
    assert MemberUpdateDTO.from_dict({"status": "0", "role": ROLE_OPERATOR}).fields == {
        "status": 0,
        "role": ROLE_OPERATOR,
    }
    with pytest.raises(ValidationError):
        MemberUpdateDTO.from_dict({})
    with pytest.raises(InvalidRoleError):
        MemberUpdateDTO.from_dict({"role": "admin"})


def test_profile_update_dto_nickname():
    """昵称非空且不超过 64 字符。"""
    assert ProfileUpdateDTO.from_dict({"nickname": "冷库小王"}).nickname == "冷库小王"
    with pytest.raises(ValidationError):
        ProfileUpdateDTO.from_dict({"nickname": ""})


# ===================================================================
# 2. 企业注册 service
# ===================================================================


def test_register_enterprise_creates_admin(monkeypatch):
    """企业注册成功：建企业 + 自动生成企业超级管理员账号并返回凭据。"""
    state = {"enterprises": {}, "users": {}, "calls": []}

    def fake_get_ent_by_name(name):
        return state["enterprises"].get(name)

    def fake_insert_ent(data):
        state["calls"].append(data)
        state["enterprises"][data["name"]] = dict(data, id=5)
        return 1

    def fake_get_user_by_username(username):
        return state["users"].get(username)

    def fake_insert_user(data):
        state["users"][data["username"]] = dict(data, id=9)
        return 1

    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_enterprise_by_name",
        fake_get_ent_by_name,
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model, "insert_enterprise", fake_insert_ent
    )
    monkeypatch.setattr(
        enterprise_service.user_model, "get_user_by_username", fake_get_user_by_username
    )
    monkeypatch.setattr(enterprise_service.user_model, "insert_user", fake_insert_user)
    monkeypatch.setattr(
        enterprise_service, "hash_password", lambda pwd: "hashed:" + pwd
    )
    monkeypatch.setattr(enterprise_service, "write_log", lambda *a, **k: None)

    result = enterprise_service.register_enterprise(_payload())

    assert result["enterprise"]["id"] == 5
    admin = result["admin"]
    assert admin["username"].startswith("ent5admin")
    created = state["users"][admin["username"]]
    assert created["role"] == ROLE_ENTERPRISE_OWNER
    assert created["enterprise_id"] == 5
    assert created["password_hash"] == "hashed:" + admin["password"]
    assert admin["password"] != created["password_hash"]
    assert len(state["calls"]) == 1


def test_register_enterprise_duplicate_name(monkeypatch):
    """企业名称已存在 → 9101，不写企业。"""
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_enterprise_by_name",
        lambda name: {"id": 1, "name": name},
    )
    inserted = []
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "insert_enterprise",
        lambda data: inserted.append(data) or 1,
    )
    with pytest.raises(EnterpriseNameExistsError) as exc:
        enterprise_service.register_enterprise(_payload())
    assert exc.value.code == 9101
    assert inserted == []


def test_register_enterprise_custom_admin_credentials(monkeypatch):
    """可指定管理员账号密码；账号已存在 → 2004。"""
    state = {"inserted": False}

    def fake_get_ent(name):
        # 判重时不存在，插入后回查返回企业记录
        if state["inserted"]:
            return {"id": 5, "name": name}
        return None

    def fake_insert_ent(data):
        state["inserted"] = True
        return 1

    monkeypatch.setattr(
        enterprise_service.enterprise_model, "get_enterprise_by_name", fake_get_ent
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model, "insert_enterprise", fake_insert_ent
    )
    monkeypatch.setattr(
        enterprise_service.user_model,
        "get_user_by_username",
        lambda name: {"id": 1, "username": name},
    )
    with pytest.raises(AccountExistsError) as exc:
        enterprise_service.register_enterprise(
            _payload(admin_username="boss01", admin_password="pass12345")
        )
    assert exc.value.code == 2004


# ===================================================================
# 3. 邀请码生成与员工注册
# ===================================================================


def _stub_invite_deps(monkeypatch, state):
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_invite_by_code",
        lambda code: state.get("invite")
        if state.get("invite_code", code) == code
        else None,
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "insert_invite",
        lambda data: state.setdefault("inserted", []).append(data) or 1,
    )
    monkeypatch.setattr(enterprise_service, "write_log", lambda *a, **k: None)


def test_create_invite_requires_bound_enterprise(monkeypatch):
    """未绑定企业的老账号生成邀请码 → 9108。"""
    _stub_invite_deps(monkeypatch, {})
    with pytest.raises(EnterpriseNotBoundError) as exc:
        enterprise_service.create_invite({"target_role": ROLE_OPERATOR}, "admin")
    assert exc.value.code == 9108


def test_create_invite_ok(monkeypatch):
    """企业超级管理员生成邀请码：记录企业 ID、目标角色、未来过期时间且未消耗。"""
    state = {}
    _stub_invite_deps(monkeypatch, state)
    tenant.set_current_enterprise_id(7)
    record = enterprise_service.create_invite(
        {"target_role": ROLE_INSPECTOR, "expires_hours": 48}, "boss01"
    )
    assert record["enterprise_id"] == 7
    assert record["target_role"] == ROLE_INSPECTOR
    assert record["consumed"] == 0
    assert record["created_by"] == "boss01"
    assert len(record["invite_code"]) == 8
    assert state["inserted"][0]["invite_code"] == record["invite_code"]


def test_create_invite_invalid_role(monkeypatch):
    """邀请码目标角色非法 → 2006。"""
    _stub_invite_deps(monkeypatch, {})
    tenant.set_current_enterprise_id(7)
    with pytest.raises(InvalidRoleError):
        enterprise_service.create_invite({"target_role": "admin"}, "boss01")


def test_list_invites_unbound_rejected():
    """未绑定企业查询邀请码列表 → 9108。"""
    with pytest.raises(EnterpriseNotBoundError):
        enterprise_service.list_invites()


def _stub_employee_deps(monkeypatch, state):
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_invite_by_code",
        lambda code: state.get("invite") if code == state.get("code") else None,
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_enterprise_by_id",
        lambda eid: {"id": eid, "name": "鲜达", "status": 1},
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "consume_invite",
        lambda invite_id, username: state.get("consume_result", 1),
    )
    serial_state = {"value": state.get("serial_start", 0)}

    def fake_allocate_serial(enterprise_id, role_code):
        serial_state["value"] += 1
        return serial_state["value"]

    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "allocate_account_serial",
        fake_allocate_serial,
    )

    def fake_get_user(name):
        if state.get("inserted_user"):
            return dict(state["inserted_user"], id=12)
        return state.get("user_return")

    monkeypatch.setattr(
        enterprise_service.user_model, "get_user_by_username", fake_get_user
    )

    def fake_insert_user(data):
        state["inserted_user"] = data
        return 1

    monkeypatch.setattr(enterprise_service.user_model, "insert_user", fake_insert_user)
    monkeypatch.setattr(
        enterprise_service, "hash_password", lambda pwd: "hashed:" + pwd
    )
    monkeypatch.setattr(enterprise_service, "write_log", lambda *a, **k: None)


def _invite(**overrides):
    base = {
        "id": 11,
        "enterprise_id": 7,
        "invite_code": "ABCD2345",
        "target_role": ROLE_INSPECTOR,
        "expires_at": "2099-01-01 00:00:00",
        "consumed": 0,
    }
    base.update(overrides)
    return base


def test_employee_register_ok(monkeypatch):
    """员工注册成功：自动生成账号（企业ID_角色标识_4位流水号），昵称默认自动账号。"""
    state = {"code": "ABCD2345", "invite": _invite()}
    _stub_employee_deps(monkeypatch, state)
    result = enterprise_service.register_employee(
        {
            "username": "staff01",
            "password": "pass12345",
            "invite_code": "ABCD2345",
            "enterprise_name": "鲜达",
        }
    )
    assert result["username"] == "E7_QC_0001"
    assert "password_hash" not in result
    created = state["inserted_user"]
    assert created["enterprise_id"] == 7
    assert created["role"] == ROLE_INSPECTOR
    assert created["nickname"] == "E7_QC_0001"
    assert created["password_hash"] == "hashed:pass12345"


def test_employee_register_invalid_code(monkeypatch):
    """邀请码不存在/无效 → 9103。"""
    state = {"code": "ABCD2345", "invite": None}
    _stub_employee_deps(monkeypatch, state)
    with pytest.raises(InviteCodeInvalidError) as exc:
        enterprise_service.register_employee(
            {
                "username": "staff01",
                "password": "pass12345",
                "invite_code": "WRONG",
                "enterprise_name": "鲜达",
            }
        )
    assert exc.value.code == 9103


def test_employee_register_used_code(monkeypatch):
    """邀请码已使用 → 9105。"""
    state = {"code": "ABCD2345", "invite": _invite(consumed=1)}
    _stub_employee_deps(monkeypatch, state)
    with pytest.raises(InviteCodeUsedError) as exc:
        enterprise_service.register_employee(
            {
                "username": "staff01",
                "password": "pass12345",
                "invite_code": "ABCD2345",
                "enterprise_name": "鲜达",
            }
        )
    assert exc.value.code == 9105


def test_employee_register_expired_code(monkeypatch):
    """邀请码已过期 → 9104。"""
    state = {"code": "ABCD2345", "invite": _invite(expires_at="2020-01-01 00:00:00")}
    _stub_employee_deps(monkeypatch, state)
    with pytest.raises(InviteCodeExpiredError) as exc:
        enterprise_service.register_employee(
            {
                "username": "staff01",
                "password": "pass12345",
                "invite_code": "ABCD2345",
                "enterprise_name": "鲜达",
            }
        )
    assert exc.value.code == 9104


def test_employee_register_race_consumed(monkeypatch):
    """并发下原子消耗返回 0 行 → 9105。"""
    state = {"code": "ABCD2345", "invite": _invite(), "consume_result": 0}
    _stub_employee_deps(monkeypatch, state)
    with pytest.raises(InviteCodeUsedError):
        enterprise_service.register_employee(
            {
                "username": "staff01",
                "password": "pass12345",
                "invite_code": "ABCD2345",
                "enterprise_name": "鲜达",
            }
        )


def test_employee_register_existing_username(monkeypatch):
    """自动生成账号连续 20 次与已有账号重名 → 2004，不落库。"""
    state = {
        "code": "ABCD2345",
        "invite": _invite(),
        "user_return": {"id": 1, "username": "staff01"},
    }
    _stub_employee_deps(monkeypatch, state)
    with pytest.raises(AccountExistsError) as exc:
        enterprise_service.register_employee(
            {
                "username": "staff01",
                "password": "pass12345",
                "invite_code": "ABCD2345",
                "enterprise_name": "鲜达",
            }
        )
    assert exc.value.code == 2004
    assert "inserted_user" not in state


def test_employee_register_enterprise_name_mismatch(monkeypatch):
    """企业名称与邀请码所属企业不一致 → 9111，且不消耗邀请码。"""
    state = {"code": "ABCD2345", "invite": _invite(), "consume_result": 0}
    _stub_employee_deps(monkeypatch, state)
    with pytest.raises(EnterpriseNameMismatchError) as exc:
        enterprise_service.register_employee(
            {
                "username": "staff01",
                "password": "pass12345",
                "invite_code": "ABCD2345",
                "enterprise_name": "别家公司",
            }
        )
    assert exc.value.code == 9111
    assert "inserted_user" not in state  # 未建账号


def test_employee_register_dto_requires_enterprise_name():
    """员工注册缺少企业名称 → 1001。"""
    with pytest.raises(ValidationError):
        EmployeeRegisterDTO.from_dict(
            {"username": "staff01", "password": "pass12345", "invite_code": "ABCD2345"}
        )


def test_employee_register_enterprise_name_mismatch_route(client, monkeypatch):
    """公开接口：企业名不匹配 → 400 / 9111。"""
    monkeypatch.setattr(
        "service.enterprise_service.register_employee",
        lambda data: (_ for _ in ()).throw(EnterpriseNameMismatchError()),
    )
    resp = client.post(
        "/api/enterprise/employee-register",
        json={
            "username": "staff01",
            "password": "pass12345",
            "invite_code": "ABCD2345",
            "enterprise_name": "别家公司",
        },
    )
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 9111


# ===================================================================
# 4. 企业成员管理
# ===================================================================


def test_update_member_cross_tenant_not_found(monkeypatch):
    """目标成员不在当前企业（租户过滤后查不到）→ 9109。"""
    tenant.set_current_enterprise_id(7)
    monkeypatch.setattr(
        enterprise_service.user_model, "get_user_by_id", lambda uid: None
    )
    with pytest.raises(EnterpriseMemberNotFoundError) as exc:
        enterprise_service.update_member(99, {"status": 0}, "boss01")
    assert exc.value.code == 9109


def test_update_member_self_role_rejected(monkeypatch):
    """禁止修改自身角色 → 2005。"""
    tenant.set_current_enterprise_id(7)
    monkeypatch.setattr(
        enterprise_service.user_model,
        "get_user_by_id",
        lambda uid: {"id": uid, "username": "boss01", "role": ROLE_ENTERPRISE_ADMIN},
    )
    with pytest.raises(RoleChangeForbiddenError) as exc:
        enterprise_service.update_member(1, {"role": ROLE_OPERATOR}, "boss01")
    assert exc.value.code == 2005


def test_update_member_ok(monkeypatch):
    """企业超级管理员修改本企业成员状态。"""
    tenant.set_current_enterprise_id(7)
    updated = []
    monkeypatch.setattr(
        enterprise_service.user_model,
        "get_user_by_id",
        lambda uid: {
            "id": uid,
            "username": "staff01",
            "role": ROLE_OPERATOR,
            "status": 1,
        },
    )
    monkeypatch.setattr(
        enterprise_service.user_model,
        "update_user",
        lambda uid, fields: updated.append((uid, fields)) or 1,
    )
    monkeypatch.setattr(enterprise_service, "write_log", lambda *a, **k: None)
    result = enterprise_service.update_member(2, {"status": 0}, "boss01")
    assert updated == [(2, {"status": 0})]
    assert result["username"] == "staff01"


# ===================================================================
# 5. 个人中心（昵称 + 头像）
# ===================================================================


def _stub_profile_user(monkeypatch, user_state):
    monkeypatch.setattr(
        "model.user_model.get_user_by_id", lambda uid: user_state.get("row")
    )

    def fake_update(uid, fields):
        user_state["updated"].append((uid, fields))
        if user_state.get("row"):
            user_state["row"].update(fields)
        return 1

    monkeypatch.setattr("model.user_model.update_user", fake_update)
    monkeypatch.setattr(profile_service, "write_log", lambda *a, **k: None)


def test_get_profile_defaults(monkeypatch):
    """未设置昵称/头像时：昵称回退账号，avatar/avatar_url 为空（前端用默认头像）。"""
    state = {
        "row": {
            "id": 3,
            "username": "op01",
            "role": ROLE_OPERATOR,
            "enterprise_id": 7,
            "nickname": None,
            "avatar": None,
        },
        "updated": [],
    }
    _stub_profile_user(monkeypatch, state)
    profile = profile_service.get_profile(3)
    assert profile["username"] == "op01"
    assert profile["nickname"] == "op01"
    assert profile["avatar"] is None
    assert profile["avatar_url"] is None
    assert profile["enterprise_id"] == 7


def test_update_nickname(monkeypatch):
    """修改本人昵称写入 t_user.nickname 并返回最新资料。"""
    state = {
        "row": {
            "id": 3,
            "username": "op01",
            "role": ROLE_OPERATOR,
            "enterprise_id": 7,
            "nickname": None,
            "avatar": None,
        },
        "updated": [],
    }
    _stub_profile_user(monkeypatch, state)
    profile = profile_service.update_nickname(3, {"nickname": "冷库小王"})
    assert state["updated"] == [(3, {"nickname": "冷库小王"})]
    assert profile["nickname"] == "冷库小王"


def test_avatar_type_invalid(monkeypatch):
    """头像扩展名不在白名单 → 9106。"""
    monkeypatch.setattr(
        profile_service,
        "get_avatar_config",
        lambda: {
            "avatar_dir": "uploads/avatars",
            "max_bytes": 1024,
            "allowed_ext": ("jpg", "jpeg", "png", "gif", "webp"),
        },
    )
    file_storage = FileStorage(stream=io.BytesIO(b"abc"), filename="evil.exe")
    with pytest.raises(AvatarTypeError) as exc:
        profile_service.validate_avatar_file(file_storage)
    assert exc.value.code == 9106


def test_avatar_too_large(monkeypatch):
    """头像超过大小上限 → 9107。"""
    monkeypatch.setattr(
        profile_service,
        "get_avatar_config",
        lambda: {
            "avatar_dir": "uploads/avatars",
            "max_bytes": 10,
            "allowed_ext": ("png",),
        },
    )
    file_storage = FileStorage(stream=io.BytesIO(b"x" * 20), filename="big.png")
    with pytest.raises(AvatarTooLargeError) as exc:
        profile_service.validate_avatar_file(file_storage)
    assert exc.value.code == 9107


def test_upload_avatar_saves_uuid_file(monkeypatch, tmp_path):
    """头像上传成功：uuid 重命名落盘、路径写入 avatar、不保留客户端原始文件名。"""
    state = {
        "row": {
            "id": 3,
            "username": "op01",
            "role": ROLE_OPERATOR,
            "enterprise_id": 7,
            "nickname": "小王",
            "avatar": None,
        },
        "updated": [],
    }
    _stub_profile_user(monkeypatch, state)
    monkeypatch.setattr(profile_service, "BASE_DIR", tmp_path)
    monkeypatch.setattr(
        profile_service,
        "get_avatar_config",
        lambda: {
            "avatar_dir": "uploads/avatars",
            "max_bytes": 1024,
            "allowed_ext": ("jpg", "jpeg", "png", "gif", "webp"),
        },
    )
    file_storage = FileStorage(stream=io.BytesIO(b"png-bytes"), filename="../../a.png")
    profile = profile_service.upload_avatar(3, file_storage)
    avatar_path = profile["avatar"]
    assert avatar_path.startswith("uploads/avatars/")
    saved_name = avatar_path.rsplit("/", 1)[-1]
    assert re.fullmatch(r"[0-9a-f]{32}\.png", saved_name)
    assert "a.png" != saved_name
    assert (tmp_path / "uploads" / "avatars" / saved_name).read_bytes() == b"png-bytes"
    assert profile["avatar_url"] == "/" + avatar_path


def test_upload_avatar_with_absolute_dir_keeps_url_relative(monkeypatch, tmp_path):
    """avatar_dir 配成绝对路径时：入库仍为 uploads/avatars/<文件名>，URL 正确可访问。"""
    abs_dir = tmp_path / "abs_avatars"
    state = {
        "row": {
            "id": 3,
            "username": "op01",
            "role": ROLE_OPERATOR,
            "enterprise_id": None,
            "nickname": "小王",
            "avatar": None,
        },
        "updated": [],
    }
    _stub_profile_user(monkeypatch, state)
    monkeypatch.setattr(
        profile_service,
        "get_avatar_config",
        lambda: {
            "avatar_dir": str(abs_dir),
            "max_bytes": 1024,
            "allowed_ext": ("jpg", "jpeg", "png", "gif", "webp"),
        },
    )
    file_storage = FileStorage(stream=io.BytesIO(b"png-bytes"), filename="a.png")
    profile = profile_service.upload_avatar(3, file_storage)
    avatar_path = profile["avatar"]
    saved_name = avatar_path.rsplit("/", 1)[-1]
    assert avatar_path == "uploads/avatars/" + saved_name
    assert profile["avatar_url"] == "/uploads/avatars/" + saved_name
    assert (abs_dir / saved_name).read_bytes() == b"png-bytes"


def test_profile_avatar_url_normalizes_legacy_absolute_path(monkeypatch):
    """历史绝对路径头像值：avatar_url 归一到 /uploads/avatars/<文件名>，不再 404。"""
    state = {
        "row": {
            "id": 3,
            "username": "op01",
            "role": ROLE_OPERATOR,
            "enterprise_id": None,
            "nickname": "小王",
            "avatar": "D:/x/uploads/avatars/abc123.jpg",
        },
        "updated": [],
    }
    _stub_profile_user(monkeypatch, state)
    profile = profile_service.get_profile(3)
    assert profile["avatar_url"] == "/uploads/avatars/abc123.jpg"


# ===================================================================
# 6. model 层租户过滤
# ===================================================================


def _capture_model(monkeypatch):
    calls = []

    def fake_query(sql, params=()):
        calls.append(("query", sql, params))
        if "COUNT(*)" in sql:
            return [{"total": 2}] if "FROM t_user" in sql else []
        return []

    def fake_update(sql, params=()):
        calls.append(("update", sql, params))
        return 1

    monkeypatch.setattr(batch_model, "execute_query", fake_query)
    monkeypatch.setattr(alert_model, "execute_query", fake_query)
    monkeypatch.setattr(equipment_model, "execute_query", fake_query)
    monkeypatch.setattr(maintenance_order_model, "execute_query", fake_query)
    monkeypatch.setattr(transport_model, "execute_query", fake_query)
    monkeypatch.setattr(notification_model, "execute_query", fake_query)
    monkeypatch.setattr(user_model, "execute_query", fake_query)
    monkeypatch.setattr(stat_model, "execute_query", fake_query)
    monkeypatch.setattr(batch_model, "execute_update", fake_update)
    monkeypatch.setattr(alert_model, "execute_update", fake_update)
    monkeypatch.setattr(equipment_model, "execute_update", fake_update)
    monkeypatch.setattr(maintenance_order_model, "execute_update", fake_update)
    monkeypatch.setattr(transport_model, "execute_update", fake_update)
    monkeypatch.setattr(notification_model, "execute_update", fake_update)
    monkeypatch.setattr(user_model, "execute_update", fake_update)
    return calls


def test_model_batch_tenant_filter_and_insert(monkeypatch):
    """租户上下文非空：批次查询追加 enterprise_id 过滤，新建批次自动归属企业。"""
    calls = _capture_model(monkeypatch)
    tenant.set_current_enterprise_id(7)
    batch_model.get_batch_by_no("B1")
    _kind, sql, params = calls[-1]
    assert "enterprise_id = %s" in sql
    assert params == ("B1", 7)

    batch_model.insert_batch(
        {"batch_no": "B2", "product_name": "苹果", "status": "new", "created_by": "op"}
    )
    _kind, sql, params = calls[-1]
    assert "enterprise_id" in sql
    assert params[-1] == 7


def test_model_no_tenant_keeps_legacy_sql(monkeypatch):
    """老账号（无租户上下文）：SQL 与改造前一致，保持原查询范围。"""
    calls = _capture_model(monkeypatch)
    batch_model.get_batch_by_no("B1")
    _kind, sql, params = calls[-1]
    assert sql == "SELECT * FROM t_batch WHERE batch_no = %s"
    assert params == ("B1",)


def test_model_alert_equipment_maintenance_tenant_filter(monkeypatch):
    """告警、设备、维保工单查询与更新均追加租户过滤。"""
    calls = _capture_model(monkeypatch)
    tenant.set_current_enterprise_id(7)
    alert_model.confirm_alarm(5, "op")
    _kind, sql, params = calls[-1]
    assert "enterprise_id = %s" in sql and params[-1] == 7

    equipment_model.update_equipment(3, {"name": "新名称"})
    _kind, sql, params = calls[-1]
    assert "enterprise_id = %s" in sql and params[-1] == 7

    maintenance_order_model.get_order_by_id(9)
    _kind, sql, params = calls[-1]
    assert "enterprise_id = %s" in sql and params[-1] == 7

    transport_model.list_routes({}, 1, 20)
    _kind, sql, params = calls[-1]
    assert "enterprise_id = %s" in sql and 7 in params


def test_model_notification_user_stat_tenant_filter(monkeypatch):
    """通知/用户列表/统计报表查询追加租户过滤。"""
    calls = _capture_model(monkeypatch)
    tenant.set_current_enterprise_id(7)
    notification_model.list_notifications(3, {}, 1, 20)
    _kind, sql, params = calls[-1]
    assert "enterprise_id = %s" in sql and 7 in params

    user_model.list_users({"role": ROLE_OPERATOR}, 1, 20)
    _kind, sql, params = calls[-1]
    assert "enterprise_id = %s" in sql and 7 in params

    stat_model.count_batches_by_status()
    _kind, sql, params = calls[-1]
    assert "enterprise_id = %s" in sql and params == (7,)


def test_model_insert_tenant_fields(monkeypatch):
    """告警/工单/路线/通知插入在当前租户下自动携带 enterprise_id。"""
    calls = _capture_model(monkeypatch)
    tenant.set_current_enterprise_id(7)
    alert_model.insert_alarm(
        {
            "batch_no": "B1",
            "alarm_type": "temp",
            "trigger_value": 9.5,
            "threshold": 8.0,
            "status": "pending",
        }
    )
    assert "enterprise_id" in calls[-1][1] and calls[-1][2][-1] == 7
    notification_model.insert_notifications(
        [
            {
                "user_id": 1,
                "username": "u",
                "alarm_id": 1,
                "batch_no": "B1",
                "title": "t",
                "content": "c",
                "is_read": 0,
            }
        ]
    )
    assert "enterprise_id" in calls[-1][1] and calls[-1][2][-1] == 7


# ===================================================================
# 7. 认证与权限：租户上下文写入 + 企业超级管理员角色
# ===================================================================


def _stub_permission(monkeypatch, user_row):
    monkeypatch.setattr(
        auth_service,
        "_verify_token",
        lambda token: {"user_id": 1, "username": "u", "role": user_row["role"]},
    )
    monkeypatch.setattr("model.user_model.get_user_by_id", lambda uid: user_row)
    monkeypatch.setattr(auth_service, "write_log", lambda *a, **k: None)


def test_check_permission_sets_tenant_context(monkeypatch):
    """企业用户认证通过后写入其 enterprise_id；老账号为空保持不限租户。"""
    _stub_permission(
        monkeypatch,
        {
            "id": 1,
            "username": "op01",
            "role": ROLE_OPERATOR,
            "status": STATUS_USER_ENABLED,
            "enterprise_id": 7,
        },
    )
    auth_service.check_permission("T", [ROLE_OPERATOR])
    assert tenant.get_current_enterprise_id() == 7

    _stub_permission(
        monkeypatch,
        {
            "id": 2,
            "username": "admin",
            "role": ROLE_ADMIN,
            "status": STATUS_USER_ENABLED,
            "enterprise_id": None,
        },
    )
    auth_service.check_permission("T", [ROLE_ADMIN])
    assert tenant.get_current_enterprise_id() is None


def test_enterprise_admin_has_admin_level_permission(monkeypatch):
    """企业超级管理员在 admin 准入接口放行（结果仍由租户上下文限定本企业）。"""
    _stub_permission(
        monkeypatch,
        {
            "id": 1,
            "username": "boss01",
            "role": ROLE_ENTERPRISE_ADMIN,
            "status": STATUS_USER_ENABLED,
            "enterprise_id": 7,
        },
    )
    payload = auth_service.check_permission("T", [ROLE_ADMIN])
    assert payload["role"] == ROLE_ENTERPRISE_ADMIN
    assert tenant.get_current_enterprise_id() == 7


def test_enterprise_admin_not_allowed_inspector_only(monkeypatch):
    """企业超级管理员不自动获得质检员专属权限。"""
    _stub_permission(
        monkeypatch,
        {
            "id": 1,
            "username": "boss01",
            "role": ROLE_ENTERPRISE_ADMIN,
            "status": STATUS_USER_ENABLED,
            "enterprise_id": 7,
        },
    )
    with pytest.raises(ForbiddenError):
        auth_service.check_permission("T", [ROLE_INSPECTOR])


# ===================================================================
# 8. 路由层
# ===================================================================


def _build_app():
    app = Flask(__name__)
    app.register_blueprint(enterprise_bp.enterprise_bp)
    app.register_blueprint(profile_bp.profile_bp)

    @app.errorhandler(BusinessError)
    def handle_business(error):
        return jsonify(error.to_response()), error.http_status

    @app.errorhandler(HTTPException)
    def handle_http(error):
        if error.code in (404, 405):
            return jsonify(fail(1004, "请求路径或方法不存在")), 404
        return jsonify(fail(1001, error.description or error.name)), error.code

    @app.errorhandler(Exception)
    def handle_unexpected(error):  # noqa: ARG001
        return jsonify(fail(1005, "服务端内部错误")), 500

    return app


@pytest.fixture
def client():
    return _build_app().test_client()


def _allow_enterprise_admin(monkeypatch):
    calls = []

    def fake_check(token, allow_roles):
        calls.append(list(allow_roles))
        return {
            "user_id": 9,
            "username": "boss01",
            "role": ROLE_ENTERPRISE_ADMIN,
        }

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    return calls


def test_public_enterprise_register_route(client, monkeypatch):
    """公开接口：企业注册无需 token。"""
    seen = {}
    monkeypatch.setattr(
        "service.enterprise_service.register_enterprise",
        lambda data: seen.update(data) or {"enterprise": {"id": 1}, "admin": {}},
    )
    resp = client.post("/api/enterprise/register", json=_payload())
    assert resp.status_code == 200
    assert seen["enterprise_name"] == "鲜达冷链有限公司"


def test_public_employee_register_route(client, monkeypatch):
    """公开接口：员工注册无需 token，缺邀请码由 DTO 抛 1001。"""
    monkeypatch.setattr(
        "service.enterprise_service.register_employee",
        lambda data: {"username": data["username"], "role": ROLE_OPERATOR},
    )
    resp = client.post(
        "/api/enterprise/employee-register",
        json={
            "username": "staff01",
            "password": "pass12345",
            "invite_code": "ABCD2345",
            "enterprise_name": "鲜达",
        },
    )
    assert resp.get_json()["data"]["username"] == "staff01"


def test_enterprise_register_duplicate_maps_409_9101(client, monkeypatch):
    """企业名称重复 → 409 / 9101。"""

    def boom(data):
        raise EnterpriseNameExistsError()

    monkeypatch.setattr("service.enterprise_service.register_enterprise", boom)
    resp = client.post("/api/enterprise/register", json=_payload())
    assert resp.status_code == 409
    assert resp.get_json()["code"] == 9101


def test_enterprise_admin_endpoints_require_role(client, monkeypatch):
    """企业信息/邀请码/成员管理接口仅 enterprise_admin 准入。"""
    calls = _allow_enterprise_admin(monkeypatch)
    monkeypatch.setattr(
        "service.enterprise_service.get_enterprise_info", lambda: {"id": 7}
    )
    monkeypatch.setattr("service.enterprise_service.list_invites", lambda: [])
    monkeypatch.setattr(
        "service.enterprise_service.create_invite",
        lambda data, op: {"code": "ABCD2345"},
    )
    monkeypatch.setattr("service.enterprise_service.list_members", lambda f, p, s: [])
    monkeypatch.setattr("service.enterprise_service.list_members_total", lambda f: 0)
    monkeypatch.setattr(
        "service.enterprise_service.update_member", lambda uid, data, op: {"id": uid}
    )
    monkeypatch.setattr(
        "service.enterprise_service.reset_member_password",
        lambda uid, data, op: {"id": uid},
    )
    headers = {"Authorization": "Bearer T"}
    assert client.get("/api/enterprise/info", headers=headers).status_code == 200
    assert client.get("/api/enterprise/invites", headers=headers).status_code == 200
    assert (
        client.post(
            "/api/enterprise/invites",
            json={"target_role": ROLE_OPERATOR},
            headers=headers,
        ).status_code
        == 200
    )
    assert client.get("/api/enterprise/members", headers=headers).status_code == 200
    assert (
        client.put(
            "/api/enterprise/members/2", json={"status": 0}, headers=headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/enterprise/members/2/reset-password",
            json={"new_password": "newpass123"},
            headers=headers,
        ).status_code
        == 200
    )
    assert calls == [[ROLE_ENTERPRISE_ADMIN]] * 6


def test_profile_routes_operate_on_token_user(client, monkeypatch):
    """个人中心接口：始终操作 token 对应用户本人，支持昵称修改与头像上传。"""
    seen = {}

    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, roles: {"user_id": 9, "username": "op01", "role": ROLE_OPERATOR},
    )
    monkeypatch.setattr(
        "service.profile_service.get_profile",
        lambda uid: seen.setdefault("get", uid) and {"id": uid, "nickname": "小王"},
    )
    monkeypatch.setattr(
        "service.profile_service.update_nickname",
        lambda uid, data: {"id": uid, "nickname": data["nickname"]},
    )
    monkeypatch.setattr(
        "service.profile_service.upload_avatar",
        lambda uid, file: {"id": uid, "filename": file.filename},
    )
    headers = {"Authorization": "Bearer T"}
    assert client.get("/api/profile", headers=headers).status_code == 200
    resp = client.put("/api/profile", json={"nickname": "冷库小王"}, headers=headers)
    assert resp.get_json()["data"]["nickname"] == "冷库小王"
    resp = client.post(
        "/api/profile/avatar",
        data={"file": (io.BytesIO(b"img"), "avatar.png")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert resp.get_json()["data"]["filename"] == "avatar.png"
    assert seen["get"] == 9


def test_enterprise_admin_token_blocked_on_member_endpoint_for_other_roles(
    client, monkeypatch
):
    """非 enterprise_admin 角色调用企业接口 → 403 / 1003。"""

    def fake_check(token, allow_roles):
        raise ForbiddenError()

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    resp = client.get("/api/enterprise/members", headers={"Authorization": "Bearer T"})
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003
