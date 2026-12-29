"""FR-24 单元测试：个人中心企业展示 + 手机号验证码登录 + 负责人首次登录强制修改。

分层覆盖：
1. dto：手机号/验证码/密码/首次修改入参校验（9201/1001）；
2. model：t_user 手机号列、按手机号查询、t_sms_code 参数化 CRUD；
3. service：模拟验证码生成/频控/一次性/场景隔离/过期（9203/9204/9205）、
   验证码登录与忘记密码（9206/2002）、手机号绑定唯一（9202）、
   负责人首次登录强制修改（9207/9208）、个人中心企业展示与老账号区分；
4. route：公开接口与强制修改接口的路由与错误码映射；
5. 权限：check_permission 对 must_change=1 账号锁定业务接口。

全程 monkeypatch 数据访问与日志，不连数据库、不启动服务。
"""

import pytest
from flask import Flask, jsonify

from common import tenant
from common.constants import (
    MUST_CHANGE_YES,
    ROLE_ADMIN,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
    ROLE_OPERATOR,
    SMS_SCENE_BIND_PHONE,
    SMS_SCENE_LOGIN,
    SMS_SCENE_RESET_PASSWORD,
    STATUS_USER_DISABLED,
    STATUS_USER_ENABLED,
)
from common.exception import (
    AccountDisabledError,
    AccountExistsError,
    BusinessError,
    ForceChangeNotAllowedError,
    ForceChangeRequiredError,
    InvalidPhoneError,
    PhoneAlreadyBoundError,
    PhoneNotBoundError,
    SmsCodeExpiredError,
    SmsCodeInvalidError,
    SmsCodeTooFrequentError,
    ValidationError,
)
from dto.sms_auth_dto import (
    ForceChangeDTO,
    PasswordResetBySmsDTO,
    PhoneBindDTO,
    SmsCodeSendDTO,
    SmsLoginDTO,
)
from model import sms_code_model, user_model
from route import auth_bp, profile_bp
from service import auth_service, enterprise_service, profile_service, sms_service


@pytest.fixture(autouse=True)
def reset_tenant():
    tenant.reset_current_enterprise_id()
    yield
    tenant.reset_current_enterprise_id()


@pytest.fixture
def client():
    app = Flask(__name__)

    @app.errorhandler(BusinessError)
    def handle_business_error(error):
        return jsonify(error.to_response()), error.http_status

    app.register_blueprint(auth_bp.auth_bp)
    app.register_blueprint(profile_bp.profile_bp)
    return app.test_client()


# ===================================================================
# 1. DTO 层校验
# ===================================================================


@pytest.mark.parametrize(
    "phone", [None, "", "12345", "1380013800a", "12800138000", "138001380001"]
)
def test_sms_code_send_dto_invalid_phone(phone):
    """手机号非法 → 9201。"""
    with pytest.raises(InvalidPhoneError) as exc:
        SmsCodeSendDTO.from_dict({"phone": phone, "scene": SMS_SCENE_LOGIN})
    assert exc.value.code == 9201


def test_sms_code_send_dto_invalid_scene():
    """验证码场景非法 → 1001。"""
    with pytest.raises(ValidationError):
        SmsCodeSendDTO.from_dict({"phone": "13800138000", "scene": "unknown"})


@pytest.mark.parametrize(
    "scene", [SMS_SCENE_LOGIN, SMS_SCENE_RESET_PASSWORD, SMS_SCENE_BIND_PHONE]
)
def test_sms_code_send_dto_ok(scene):
    """三种场景均通过 DTO 校验。"""
    dto = SmsCodeSendDTO.from_dict({"phone": "13800138000", "scene": scene})
    assert dto.phone == "13800138000"
    assert dto.scene == scene


@pytest.mark.parametrize("code", [None, "", "12345", "1234567", "abcdef"])
def test_sms_login_dto_invalid_code(code):
    """验证码非 6 位数字 → 1001。"""
    with pytest.raises(ValidationError):
        SmsLoginDTO.from_dict({"phone": "13800138000", "code": code})


def test_password_reset_dto_short_password():
    """忘记密码新密码不足 8 位 → 1001。"""
    with pytest.raises(ValidationError):
        PasswordResetBySmsDTO.from_dict(
            {"phone": "13800138000", "code": "123456", "new_password": "short"}
        )


def test_force_change_dto_ok_and_invalid():
    """首次修改 DTO：账号名+新密码必填，昵称可选。"""
    dto = ForceChangeDTO.from_dict(
        {"username": "boss_new", "new_password": "NewPass123", "nickname": "王总"}
    )
    assert dto.username == "boss_new"
    assert dto.nickname == "王总"
    with pytest.raises(ValidationError):
        ForceChangeDTO.from_dict({"username": "1bad", "new_password": "NewPass123"})


def test_phone_bind_dto_ok():
    """绑定手机号 DTO 正常解析。"""
    dto = PhoneBindDTO.from_dict({"phone": "13900139000", "code": "654321"})
    assert dto.phone == "13900139000"
    assert dto.code == "654321"


# ===================================================================
# 2. model 层（参数化 SQL）
# ===================================================================


def test_user_model_get_by_phone_and_optional_columns(monkeypatch):
    """按手机号查询参数化，且插入仅在显式传 phone/must_change 时追加列。"""
    calls = []

    def fake_query(sql, params=()):
        calls.append((sql, params))
        return [{"id": 8, "username": "u8", "phone": "13800138000", "must_change": 1}]

    def fake_update(sql, params=()):
        calls.append((sql, params))
        return 1

    monkeypatch.setattr(user_model, "execute_query", fake_query)
    monkeypatch.setattr(user_model, "execute_update", fake_update)
    row = user_model.get_user_by_phone("13800138000")
    assert row["must_change"] == 1
    assert "phone = %s" in calls[-1][0]
    assert calls[-1][1] == ("13800138000",)

    user_model.insert_user(
        {
            "username": "u9",
            "password_hash": "h",
            "role": ROLE_OPERATOR,
            "status": 1,
            "phone": "13700137000",
            "must_change": 1,
        }
    )
    assert "phone" in calls[-1][0] and "must_change" in calls[-1][0]
    assert calls[-1][1][-2:] == ("13700137000", 1)

    user_model.insert_user(
        {"username": "u10", "password_hash": "h", "role": ROLE_OPERATOR, "status": 1}
    )
    assert calls[-1][1] == ("u10", "h", ROLE_OPERATOR, 1)

    # 首次登录强制修改需通过 update_user 更新 username（白名单覆盖）
    user_model.update_user(9, {"username": "boss_new", "evil": "x"})
    assert "username = %s" in calls[-1][0]
    assert "evil" not in calls[-1][0]
    assert calls[-1][1] == ("boss_new", 9)


def test_sms_code_model_crud_sql(monkeypatch):
    """验证码表 CRUD 全部参数化，一次性消耗带 used=0 条件。"""
    calls = []

    def fake_query(sql, params=()):
        calls.append((sql, params))
        if "COUNT(*)" in sql:
            return [{"cnt": 2}]
        return [
            {
                "id": 11,
                "phone": "13800138000",
                "code": "123456",
                "scene": SMS_SCENE_LOGIN,
                "expires_at": "2099-01-01 00:00:00",
                "used": 0,
            }
        ]

    def fake_update(sql, params=()):
        calls.append((sql, params))
        return 1

    monkeypatch.setattr(sms_code_model, "execute_query", fake_query)
    monkeypatch.setattr(sms_code_model, "execute_update", fake_update)
    assert sms_code_model.count_recent_codes("13800138000", "2026-01-01 00:00:00") == 2
    assert "COUNT(*)" in calls[-1][0]
    assert sms_code_model.get_latest_code("13800138000", SMS_SCENE_LOGIN)["id"] == 11
    assert "ORDER BY id DESC LIMIT 1" in calls[-1][0]
    assert sms_code_model.mark_code_used(11) == 1
    assert "used = 1" in calls[-1][0] and "used = 0" in calls[-1][0]
    sms_code_model.insert_code(
        {
            "phone": "13800138000",
            "code": "123456",
            "scene": SMS_SCENE_LOGIN,
            "expires_at": "2099-01-01 00:00:00",
        }
    )
    assert "INSERT INTO t_sms_code" in calls[-1][0]


# ===================================================================
# 3. sms_service：模拟验证码生成、频控与一次性校验
# ===================================================================


def _stub_sms(monkeypatch):
    state = {"codes": [], "sent": 0}

    def fake_count(phone, since):
        return state["sent"]

    def fake_insert(data):
        state["sent"] += 1
        record = dict(data, id=len(state["codes"]) + 1)
        state["codes"].append(record)
        return 1

    def fake_latest(phone, scene):
        matched = [
            c for c in state["codes"] if c["phone"] == phone and c["scene"] == scene
        ]
        return dict(matched[-1]) if matched else None

    def fake_used(code_id):
        for item in state["codes"]:
            if item["id"] == code_id and item["used"] == 0:
                item["used"] = 1
                return 1
        return 0

    monkeypatch.setattr(sms_service.sms_code_model, "count_recent_codes", fake_count)
    monkeypatch.setattr(sms_service.sms_code_model, "insert_code", fake_insert)
    monkeypatch.setattr(sms_service.sms_code_model, "get_latest_code", fake_latest)
    monkeypatch.setattr(sms_service.sms_code_model, "mark_code_used", fake_used)
    monkeypatch.setattr(sms_service, "write_log", lambda *a, **k: None)
    return state


def test_send_code_ok_and_dev_code(monkeypatch):
    """发送模拟验证码成功：生成 6 位数字并返回 dev_code 供课设演示。"""
    state = _stub_sms(monkeypatch)
    result = sms_service.send_code(
        {"phone": "13800138000", "scene": SMS_SCENE_LOGIN}, "127.0.0.1"
    )
    assert result["phone"] == "13800138000"
    assert result["scene"] == SMS_SCENE_LOGIN
    assert len(result["dev_code"]) == 6 and result["dev_code"].isdigit()
    assert state["codes"][0]["code"] == result["dev_code"]
    assert state["codes"][0]["used"] == 0
    assert result["expires_in"] == 300


def test_send_code_too_frequent(monkeypatch):
    """同手机号频控 → 9203。"""
    state = _stub_sms(monkeypatch)
    state["sent"] = 1
    with pytest.raises(SmsCodeTooFrequentError) as exc:
        sms_service.send_code({"phone": "13800138000", "scene": SMS_SCENE_LOGIN}, "")
    assert exc.value.code == 9203


def test_verify_code_ok_once_and_replay_rejected(monkeypatch):
    """验证码校验成功一次即消耗，重复使用 → 9204。"""
    state = _stub_sms(monkeypatch)
    sms_service.send_code({"phone": "13800138000", "scene": SMS_SCENE_LOGIN}, "")
    code = state["codes"][0]["code"]
    assert sms_service.verify_code("13800138000", code, SMS_SCENE_LOGIN) is True
    with pytest.raises(SmsCodeInvalidError) as exc:
        sms_service.verify_code("13800138000", code, SMS_SCENE_LOGIN)
    assert exc.value.code == 9204


def test_verify_code_wrong_and_scene_isolated(monkeypatch):
    """验证码错误或跨场景使用 → 9204。"""
    state = _stub_sms(monkeypatch)
    sms_service.send_code({"phone": "13800138000", "scene": SMS_SCENE_LOGIN}, "")
    code = state["codes"][0]["code"]
    wrong = "000000" if code != "000000" else "111111"
    with pytest.raises(SmsCodeInvalidError):
        sms_service.verify_code("13800138000", wrong, SMS_SCENE_LOGIN)
    with pytest.raises(SmsCodeInvalidError):
        sms_service.verify_code("13800138000", code, SMS_SCENE_BIND_PHONE)
    assert state["codes"][0]["used"] == 0


def test_verify_code_expired(monkeypatch):
    """验证码过期 → 9205。"""
    state = _stub_sms(monkeypatch)
    sms_service.send_code({"phone": "13800138000", "scene": SMS_SCENE_LOGIN}, "")
    state["codes"][0]["expires_at"] = "2000-01-01 00:00:00"
    with pytest.raises(SmsCodeExpiredError) as exc:
        sms_service.verify_code(
            "13800138000", state["codes"][0]["code"], SMS_SCENE_LOGIN
        )
    assert exc.value.code == 9205


# ===================================================================
# 4. auth_service：验证码登录 / 忘记密码 / 首次登录强制修改 / 权限锁定
# ===================================================================


def _stub_auth(monkeypatch, user):
    state = {"updated": [], "verified": [], "logs": []}
    monkeypatch.setattr(auth_service, "reset_current_enterprise_id", lambda: None)
    monkeypatch.setattr(
        auth_service.user_model, "get_user_by_phone", lambda phone: user
    )
    monkeypatch.setattr(auth_service.user_model, "get_user_by_id", lambda uid: user)
    monkeypatch.setattr(
        auth_service.user_model,
        "update_user",
        lambda uid, fields: state["updated"].append((uid, fields)) or 1,
    )
    monkeypatch.setattr(auth_service, "hash_password", lambda pwd: "hashed:" + pwd)
    monkeypatch.setattr(auth_service, "generate_token", lambda u: "TOKEN")
    monkeypatch.setattr(
        auth_service.sms_service,
        "verify_code",
        lambda phone, code, scene: state["verified"].append((phone, scene)) or True,
    )
    monkeypatch.setattr(
        auth_service, "write_log", lambda *a, **k: state["logs"].append(a)
    )
    return state


def test_sms_login_ok(monkeypatch):
    """手机号验证码登录成功：签发 token、返回 must_change、不含密码哈希。"""
    user = {
        "id": 9,
        "username": "ent1admin",
        "role": ROLE_ENTERPRISE_ADMIN,
        "status": STATUS_USER_ENABLED,
        "password_hash": "hash",
        "enterprise_id": 1,
        "must_change": MUST_CHANGE_YES,
    }
    state = _stub_auth(monkeypatch, user)
    result = auth_service.login_by_sms("13800138000", "123456", "127.0.0.1")
    assert result["token"] == "TOKEN"
    assert result["user"]["must_change"] == MUST_CHANGE_YES
    assert "password_hash" not in result["user"]
    assert state["verified"] == [("13800138000", SMS_SCENE_LOGIN)]


def test_sms_login_unbound_and_disabled(monkeypatch):
    """手机号未绑定 → 9206；禁用账号 → 2002。"""
    _stub_auth(monkeypatch, None)
    with pytest.raises(PhoneNotBoundError) as exc:
        auth_service.login_by_sms("13800138000", "123456", "")
    assert exc.value.code == 9206
    disabled = {
        "id": 2,
        "username": "op01",
        "role": ROLE_OPERATOR,
        "status": STATUS_USER_DISABLED,
        "password_hash": "h",
    }
    _stub_auth(monkeypatch, disabled)
    with pytest.raises(AccountDisabledError) as exc:
        auth_service.login_by_sms("13800138000", "123456", "")
    assert exc.value.code == 2002


def test_reset_password_by_sms_ok(monkeypatch):
    """忘记密码：验证码通过后更新密码哈希。"""
    user = {
        "id": 2,
        "username": "op01",
        "role": ROLE_OPERATOR,
        "status": STATUS_USER_ENABLED,
        "password_hash": "old",
    }
    state = _stub_auth(monkeypatch, user)
    result = auth_service.reset_password_by_sms(
        "13800138000", "123456", "NewPass123", "127.0.0.1"
    )
    assert result["username"] == "op01"
    assert state["verified"] == [("13800138000", SMS_SCENE_RESET_PASSWORD)]
    assert state["updated"][0][1]["password_hash"] == "hashed:NewPass123"


def test_reset_password_by_sms_unbound(monkeypatch):
    """忘记密码手机号未绑定 → 9206。"""
    _stub_auth(monkeypatch, None)
    with pytest.raises(PhoneNotBoundError):
        auth_service.reset_password_by_sms("13800138000", "123456", "NewPass123", "")


def test_force_change_first_login_ok(monkeypatch):
    """首次登录强制修改：更新账号名/密码/昵称、清除 must_change、重签 token。"""
    state_row = {
        "id": 9,
        "username": "ent1admin",
        "role": ROLE_ENTERPRISE_ADMIN,
        "status": STATUS_USER_ENABLED,
        "password_hash": "old",
        "must_change": MUST_CHANGE_YES,
    }
    state = _stub_auth(monkeypatch, state_row)
    monkeypatch.setattr(
        auth_service.user_model, "get_user_by_username", lambda name: None
    )
    result = auth_service.force_change_on_first_login(
        9,
        {"username": "boss01", "new_password": "NewPass123", "nickname": "王总"},
        "127.0.0.1",
    )
    assert result["token"] == "TOKEN"
    assert state["updated"][0][1]["username"] == "boss01"
    assert state["updated"][0][1]["must_change"] == 0
    assert state["updated"][0][1]["password_hash"] == "hashed:NewPass123"
    assert state["updated"][0][1]["nickname"] == "王总"


def test_force_change_not_required_rejected(monkeypatch):
    """非首次登录账号调用强制修改 → 9208。"""
    row = {
        "id": 2,
        "username": "op01",
        "role": ROLE_OPERATOR,
        "status": STATUS_USER_ENABLED,
        "password_hash": "old",
        "must_change": 0,
    }
    _stub_auth(monkeypatch, row)
    with pytest.raises(ForceChangeNotAllowedError) as exc:
        auth_service.force_change_on_first_login(
            2, {"username": "op02", "new_password": "NewPass123"}, ""
        )
    assert exc.value.code == 9208


def test_force_change_duplicate_username_rejected(monkeypatch):
    """首次修改的新账号名已被他人占用 → 2004。"""
    row = {
        "id": 9,
        "username": "ent1admin",
        "role": ROLE_ENTERPRISE_ADMIN,
        "status": STATUS_USER_ENABLED,
        "password_hash": "old",
        "must_change": MUST_CHANGE_YES,
    }
    state = _stub_auth(monkeypatch, row)
    monkeypatch.setattr(
        auth_service.user_model,
        "get_user_by_username",
        lambda name: {"id": 3, "username": name},
    )
    with pytest.raises(AccountExistsError) as exc:
        auth_service.force_change_on_first_login(
            9, {"username": "admin", "new_password": "NewPass123"}, ""
        )
    assert exc.value.code == 2004
    assert state["updated"] == []


def test_check_permission_locks_must_change_user(monkeypatch):
    """must_change=1 的负责人访问业务接口 → 9207；allow_must_change=True 放行。"""
    tenant.set_current_enterprise_id(None)
    monkeypatch.setattr(auth_service, "reset_current_enterprise_id", lambda: None)
    monkeypatch.setattr(auth_service, "write_log", lambda *a, **k: None)
    monkeypatch.setattr(
        auth_service,
        "_verify_token",
        lambda token: {"user_id": 9, "role": ROLE_ENTERPRISE_ADMIN},
    )
    monkeypatch.setattr(
        auth_service.user_model,
        "get_user_by_id",
        lambda uid: {
            "id": 9,
            "username": "ent1admin",
            "role": ROLE_ENTERPRISE_ADMIN,
            "status": STATUS_USER_ENABLED,
            "enterprise_id": 1,
            "must_change": MUST_CHANGE_YES,
        },
    )
    with pytest.raises(ForceChangeRequiredError) as exc:
        auth_service.check_permission("TOKEN", [ROLE_ADMIN, ROLE_ENTERPRISE_ADMIN])
    assert exc.value.code == 9207
    payload = auth_service.check_permission(
        "TOKEN", [ROLE_ENTERPRISE_ADMIN], allow_must_change=True
    )
    assert payload["user_id"] == 9
    assert tenant.get_current_enterprise_id() == 1


# ===================================================================
# 5. profile_service：企业展示 / 老账号区分 / 手机号绑定
# ===================================================================


def _stub_profile(monkeypatch, row):
    state = {"updated": [], "enterprise_calls": []}

    def fake_get_by_id(uid):
        return dict(row) if uid == row["id"] else None

    def fake_update(uid, fields):
        state["updated"].append((uid, fields))
        if uid == row["id"]:
            row.update(fields)
        return 1

    monkeypatch.setattr(profile_service.user_model, "get_user_by_id", fake_get_by_id)
    monkeypatch.setattr(profile_service.user_model, "update_user", fake_update)
    monkeypatch.setattr(profile_service, "write_log", lambda *a, **k: None)
    monkeypatch.setattr(
        profile_service.sms_service,
        "verify_code",
        lambda phone, code, scene: True,
    )
    return state


def test_get_profile_shows_enterprise(monkeypatch):
    """企业用户：展示企业名称与企业ID，has_enterprise=True，含手机号与 must_change。"""
    row = {
        "id": 9,
        "username": "ent1admin",
        "role": ROLE_ENTERPRISE_ADMIN,
        "enterprise_id": 3,
        "nickname": "王总",
        "avatar": None,
        "phone": "13800138000",
        "must_change": 1,
    }
    _stub_profile(monkeypatch, row)
    monkeypatch.setattr(
        profile_service.enterprise_model,
        "get_enterprise_by_id",
        lambda eid: {"id": eid, "name": "鲜达冷链有限公司"},
    )
    profile = profile_service.get_profile(9)
    assert profile["enterprise_id"] == 3
    assert profile["enterprise_name"] == "鲜达冷链有限公司"
    assert profile["has_enterprise"] is True
    assert profile["phone"] == "13800138000"
    assert profile["must_change"] == 1


def test_get_profile_legacy_account_without_enterprise(monkeypatch):
    """无企业老账号：enterprise_id/enterprise_name 为空，has_enterprise=False。"""
    row = {
        "id": 1,
        "username": "admin",
        "role": ROLE_ADMIN,
        "enterprise_id": None,
        "nickname": None,
        "avatar": None,
        "phone": None,
        "must_change": 0,
    }
    _stub_profile(monkeypatch, row)
    profile = profile_service.get_profile(1)
    assert profile["enterprise_id"] is None
    assert profile["enterprise_name"] is None
    assert profile["has_enterprise"] is False
    assert profile["phone"] is None


def test_bind_phone_ok(monkeypatch):
    """绑定手机号：验证码通过后写入 t_user.phone 并返回最新资料。"""
    row = {
        "id": 9,
        "username": "ent1admin",
        "role": ROLE_ENTERPRISE_ADMIN,
        "enterprise_id": 3,
        "nickname": "王总",
        "avatar": None,
        "phone": None,
        "must_change": 0,
    }
    state = _stub_profile(monkeypatch, row)
    monkeypatch.setattr(profile_service.user_model, "get_user_by_phone", lambda p: None)
    monkeypatch.setattr(
        profile_service.enterprise_model, "get_enterprise_by_id", lambda eid: None
    )
    profile = profile_service.bind_phone(
        9, {"phone": "13800138000", "code": "123456"}, "127.0.0.1"
    )
    assert state["updated"][0] == (9, {"phone": "13800138000"})
    assert profile["phone"] == "13800138000"


def test_bind_phone_already_bound(monkeypatch):
    """手机号已被他人绑定 → 9202，不更新。"""
    row = {
        "id": 9,
        "username": "ent1admin",
        "role": ROLE_ENTERPRISE_ADMIN,
        "enterprise_id": 3,
        "nickname": "王总",
        "avatar": None,
        "phone": None,
        "must_change": 0,
    }
    state = _stub_profile(monkeypatch, row)
    monkeypatch.setattr(
        profile_service.user_model,
        "get_user_by_phone",
        lambda p: {"id": 5, "username": "other"},
    )
    with pytest.raises(PhoneAlreadyBoundError) as exc:
        profile_service.bind_phone(
            9, {"phone": "13800138000", "code": "123456"}, "127.0.0.1"
        )
    assert exc.value.code == 9202
    assert state["updated"] == []


# ===================================================================
# 6. enterprise_service：注册自动生成负责人带 must_change=1
# ===================================================================


def test_register_enterprise_admin_must_change_flag(monkeypatch):
    """企业注册自动生成的负责人账号 must_change=1，强制首次登录修改。"""
    created = []
    state = {"inserted": False}

    def fake_get_by_name(name):
        return {"id": 5, "name": name} if state["inserted"] else None

    monkeypatch.setattr(
        enterprise_service.enterprise_model, "get_enterprise_by_name", fake_get_by_name
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "insert_enterprise",
        lambda data: state.update(inserted=True) or 1,
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_enterprise_by_id",
        lambda eid: {"id": eid, "name": "鲜达冷链有限公司"},
    )
    monkeypatch.setattr(
        enterprise_service.user_model, "get_user_by_username", lambda name: None
    )
    monkeypatch.setattr(
        enterprise_service.user_model,
        "insert_user",
        lambda data: created.append(data) or 1,
    )
    monkeypatch.setattr(
        enterprise_service, "hash_password", lambda pwd: "hashed:" + pwd
    )
    monkeypatch.setattr(enterprise_service, "write_log", lambda *a, **k: None)
    enterprise_service.register_enterprise(
        {
            "enterprise_name": "鲜达冷链有限公司",
            "contact_person": "王总",
            "contact_phone": "13800138000",
        }
    )
    assert created[0]["role"] == ROLE_ENTERPRISE_OWNER
    assert created[0]["must_change"] == MUST_CHANGE_YES


# ===================================================================
# 7. route 层
# ===================================================================


def test_public_sms_code_route(client, monkeypatch):
    """公开接口：发送验证码无需 token，错误码按统一映射。"""
    monkeypatch.setattr(
        "service.sms_service.send_code",
        lambda data, ip: {"phone": data.get("phone"), "dev_code": "123456"},
    )
    resp = client.post(
        "/api/auth/sms-code", json={"phone": "13800138000", "scene": SMS_SCENE_LOGIN}
    )
    assert resp.status_code == 200
    assert resp.get_json()["data"]["dev_code"] == "123456"


def test_public_sms_code_invalid_phone_route(client):
    """公开接口：手机号非法 → 400 / 9201。"""
    resp = client.post(
        "/api/auth/sms-code", json={"phone": "bad", "scene": SMS_SCENE_LOGIN}
    )
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 9201


def test_public_sms_login_route(client, monkeypatch):
    """公开接口：验证码登录成功返回 token。"""
    monkeypatch.setattr(
        "service.auth_service.login_by_sms",
        lambda phone, code, ip: {"token": "T", "user": {"id": 9}},
    )
    resp = client.post(
        "/api/auth/sms-login", json={"phone": "13800138000", "code": "123456"}
    )
    assert resp.status_code == 200
    assert resp.get_json()["data"]["token"] == "T"


def test_public_reset_password_route_error_mapping(client, monkeypatch):
    """公开接口：手机号未绑定 → 404 / 9206。"""
    monkeypatch.setattr(
        "service.auth_service.reset_password_by_sms",
        lambda *a: (_ for _ in ()).throw(PhoneNotBoundError()),
    )
    resp = client.post(
        "/api/auth/reset-password",
        json={"phone": "13800138000", "code": "123456", "new_password": "NewPass123"},
    )
    assert resp.status_code == 404
    assert resp.get_json()["code"] == 9206


def test_force_change_route_requires_token(client):
    """强制修改接口匿名访问 → 401 / 1002。"""
    resp = client.post(
        "/api/auth/force-change",
        json={"username": "boss01", "new_password": "NewPass123"},
    )
    assert resp.status_code == 401
    assert resp.get_json()["code"] == 1002


def test_bind_phone_route_requires_token(client):
    """绑定手机号接口匿名访问 → 401 / 1002。"""
    resp = client.post(
        "/api/profile/phone", json={"phone": "13800138000", "code": "123456"}
    )
    assert resp.status_code == 401
    assert resp.get_json()["code"] == 1002
