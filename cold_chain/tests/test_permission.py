"""权限单元测试（对齐 docs/test.md 表 5：TC-U21～TC-U23，BR-03 权限矩阵）。

覆盖：
1. 未登录（token 为空 / 校验失败）→ 1002 UnauthorizedError。
2. 三角色隔离：按 allow_roles 放行或拒绝，管理员不自动放行。
3. 越权访问 → 1003 ForbiddenError，并校验写越权日志（operation_type=forbidden_access）。
4. 禁用账号持旧 token → 1002。

隔离手段：monkeypatch 替换 _verify_token、user_model.get_user_by_id、write_log，
不连数据库、不发 JWT。所有断言按错误码与日志内容校验，不做布尔判断。
"""

import pytest

from common.constants import (
    ROLE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
    STATUS_USER_ENABLED,
)
from common.exception import ForbiddenError, UnauthorizedError
from service import auth_service

# 记录 write_log 的调用参数：(operator, operation_type, content, ip)
_written_logs = []


def make_payload(user_id, username, role, status=STATUS_USER_ENABLED):
    """构造模拟 token 解析结果。"""
    return {"user_id": user_id, "username": username, "role": role}


@pytest.fixture(autouse=True)
def stub_permission_deps(monkeypatch):
    """自动夹具：替换 token 校验、用户查询、日志写入。"""
    _written_logs.clear()

    monkeypatch.setattr(
        auth_service, "_verify_token", lambda token: _TOKEN_PAYLOAD.get("value")
    )
    monkeypatch.setattr(
        "model.user_model.get_user_by_id",
        lambda user_id: _USER_RECORD.get("value"),
    )

    def fake_write_log(operator, operation_type, content, ip):
        _written_logs.append((operator, operation_type, content, ip))

    monkeypatch.setattr(auth_service, "write_log", fake_write_log)
    return fake_write_log


# 用可变容器存放每个用例的动态数据，便于 lambda 读取最新值
_TOKEN_PAYLOAD = {"value": None}
_USER_RECORD = {"value": None}


@pytest.fixture(autouse=True)
def reset_permission_state():
    """每个用例前重置 token 与用户夹具。"""
    _TOKEN_PAYLOAD["value"] = None
    _USER_RECORD["value"] = None
    yield
    _TOKEN_PAYLOAD["value"] = None
    _USER_RECORD["value"] = None


def setup_user(monkeypatch, role, status=STATUS_USER_ENABLED):
    """设定当前 token 对应用户，返回 payload。"""
    payload = make_payload(1, "tester", role)
    _TOKEN_PAYLOAD["value"] = payload
    _USER_RECORD["value"] = {
        "id": 1,
        "username": "tester",
        "role": role,
        "status": status,
    }
    return payload


def test_tc_u21_empty_token_rejected():
    """TC-U21：token 为空 → 1002，且不写越权日志。"""
    with pytest.raises(UnauthorizedError) as exc_info:
        auth_service.check_permission("", [ROLE_ADMIN])
    assert exc_info.value.code == 1002
    assert exc_info.value.http_status == 401
    assert _written_logs == []


def test_tc_u22_operator_forbidden_with_log(monkeypatch):
    """TC-U22：operator 访问 admin 功能 → 1003，并写 forbidden_access 日志。"""
    setup_user(monkeypatch, ROLE_OPERATOR)
    with pytest.raises(ForbiddenError) as exc_info:
        auth_service.check_permission("token", [ROLE_ADMIN])
    assert exc_info.value.code == 1003
    assert exc_info.value.http_status == 403
    # 校验越权日志写入：操作人、类型、准入角色
    assert len(_written_logs) == 1
    operator, operation_type, content, _ = _written_logs[0]
    assert operator == "tester"
    assert operation_type == "forbidden_access"
    assert content == ROLE_ADMIN


def test_tc_u23_disabled_user_rejected(monkeypatch):
    """TC-U23：禁用账号持旧 token → 1002，且不写越权日志。"""
    setup_user(monkeypatch, ROLE_OPERATOR, status=0)
    with pytest.raises(UnauthorizedError) as exc_info:
        auth_service.check_permission("token", [ROLE_OPERATOR])
    assert exc_info.value.code == 1002
    assert _written_logs == []


def test_role_isolation_admin_allowed(monkeypatch):
    """三角色隔离：管理员访问管理员功能 → 放行，返回 payload。"""
    payload = setup_user(monkeypatch, ROLE_ADMIN)
    result = auth_service.check_permission("token", [ROLE_ADMIN])
    assert result == payload
    assert _written_logs == []


def test_role_isolation_operator_allowed(monkeypatch):
    """三角色隔离：操作员访问操作员功能 → 放行。"""
    setup_user(monkeypatch, ROLE_OPERATOR)
    result = auth_service.check_permission("token", [ROLE_OPERATOR])
    assert result["role"] == ROLE_OPERATOR
    assert _written_logs == []


def test_role_isolation_inspector_allowed(monkeypatch):
    """三角色隔离：质检员访问质检员功能 → 放行。"""
    setup_user(monkeypatch, ROLE_INSPECTOR)
    result = auth_service.check_permission("token", [ROLE_INSPECTOR])
    assert result["role"] == ROLE_INSPECTOR
    assert _written_logs == []


def test_admin_not_auto_allowed_for_inspector_only(monkeypatch):
    """管理员不自动放行：质检提交仅准入 inspector，admin 访问被拒。"""
    setup_user(monkeypatch, ROLE_ADMIN)
    with pytest.raises(ForbiddenError) as exc_info:
        auth_service.check_permission("token", [ROLE_INSPECTOR])
    assert exc_info.value.code == 1003
    assert _written_logs[0][1] == "forbidden_access"


def test_allow_roles_accepts_list(monkeypatch):
    """allow_roles 支持列表：操作员在准入列表内 → 放行。"""
    setup_user(monkeypatch, ROLE_OPERATOR)
    result = auth_service.check_permission("token", [ROLE_ADMIN, ROLE_OPERATOR])
    assert result["role"] == ROLE_OPERATOR
