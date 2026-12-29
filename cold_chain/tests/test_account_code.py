"""邀请注册自动账号编码规则单元测试。

覆盖：
1. 账号格式 E<企业ID>_<角色标识>_<4位流水号>（企业管理员 ADM / 操作员 OP / 质检员 QC）；
2. 流水号只增不减、永久不回收：冲突重试消耗下一号，达到 9999 上限报 9112；
3. 员工注册 DTO 不再要求客户端账号，昵称可选且允许重复；
4. 企业负责人账号保持自定义（或兼容兜底），不占用成员流水号；
5. model 层取号 SQL 使用行锁事务，保证并发下不重号。

全程 monkeypatch model / service 层，不连接真实数据库。
"""

import pytest

from common.constants import (
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
)
from common.exception import (
    AccountSerialExhaustedError,
    EnterpriseNotFoundError,
    ValidationError,
)
from common.validators import validate_username
from dto.enterprise_dto import EmployeeRegisterDTO
from model import enterprise_model
from service import enterprise_service


def _invite(target_role, enterprise_id=7, code="ABCD2345", invite_id=11):
    return {
        "id": invite_id,
        "enterprise_id": enterprise_id,
        "invite_code": code,
        "target_role": target_role,
        "expires_at": "2099-01-01 00:00:00",
        "consumed": 0,
    }


def _stub_register(monkeypatch, invites, serials=None, taken_usernames=()):
    """构造注册依赖：invites 按邀请码查询，流水号按角色独立分配。

    serials 为可选的统一序列（用于验证冲突重试/超限等单角色场景）；不传时
    每个角色的流水号各自从 1 起独立递增，模拟 ADM / OP / QC 分开计数。
    """
    state = {"inserted": [], "consumed": [], "allocate_calls": [], "log": []}
    invite_map = {item["invite_code"]: item for item in invites}
    serial_iter = iter(list(serials)) if serials is not None else None
    role_serials = {}
    taken = set(taken_usernames)
    users = {}

    def fake_allocate(enterprise_id, role_code):
        state["allocate_calls"].append((enterprise_id, role_code))
        if serial_iter is not None:
            try:
                return next(serial_iter)
            except StopIteration:
                return None
        value = role_serials.get(role_code, 0) + 1
        role_serials[role_code] = value
        return value

    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "allocate_account_serial",
        fake_allocate,
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_invite_by_code",
        lambda code: invite_map.get(code),
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "get_enterprise_by_id",
        lambda eid: {"id": eid, "name": "鲜达", "status": 1},
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "consume_invite",
        lambda invite_id, username: state["consumed"].append((invite_id, username))
        or 1,
    )

    def fake_get_user(name):
        if name in users:
            return dict(users[name])
        if name in taken:
            return {"id": 99, "username": name}
        return None

    def fake_insert(data):
        state["inserted"].append(data)
        users[data["username"]] = dict(data, id=len(users) + 10)
        return 1

    monkeypatch.setattr(
        enterprise_service.user_model, "get_user_by_username", fake_get_user
    )
    monkeypatch.setattr(enterprise_service.user_model, "insert_user", fake_insert)
    monkeypatch.setattr(
        enterprise_service, "hash_password", lambda pwd: "hashed:" + pwd
    )
    monkeypatch.setattr(
        enterprise_service, "write_log", lambda *args: state["log"].append(args)
    )
    return state


def _payload(code="ABCD2345", **extra):
    data = {
        "password": "pass12345",
        "invite_code": code,
        "enterprise_name": "鲜达",
    }
    data.update(extra)
    return data


# ===================================================================
# 1. DTO：客户端账号不再必填，昵称可选且允许重复
# ===================================================================


def test_employee_register_dto_username_optional_and_nickname_rules():
    """员工注册 DTO 不校验客户端账号（自动生成），昵称可选且仅校验长度。"""
    dto = EmployeeRegisterDTO.from_dict(_payload(nickname=" 阿明 "))
    assert dto.nickname == "阿明"
    assert not hasattr(dto, "username")

    blank = EmployeeRegisterDTO.from_dict(_payload(nickname="   "))
    assert blank.nickname is None

    with pytest.raises(ValidationError):
        EmployeeRegisterDTO.from_dict(_payload(nickname="名" * 65))


# ===================================================================
# 2. 自动账号编码：企业ID + 角色标识 + 4 位流水号
# ===================================================================


@pytest.mark.parametrize(
    "role,expected",
    [
        (ROLE_ENTERPRISE_ADMIN, "E7_ADM_0001"),
        (ROLE_OPERATOR, "E7_OP_0001"),
        (ROLE_INSPECTOR, "E7_QC_0001"),
    ],
)
def test_register_employee_generates_role_coded_username(monkeypatch, role, expected):
    """三类角色分别生成 ADM / OP / QC 标识的自动账号，忽略客户端传入账号。"""
    assert validate_username(expected) == expected
    state = _stub_register(monkeypatch, [_invite(role)])
    result = enterprise_service.register_employee(_payload(username="ignored01"))
    assert result["username"] == expected
    created = state["inserted"][0]
    assert created["username"] == expected
    assert created["role"] == role
    assert created["enterprise_id"] == 7
    assert state["consumed"] == [(11, expected)]
    assert state["allocate_calls"] == [(7, expected.split("_")[1])]


def test_serial_increments_per_role_and_never_recycles(monkeypatch):
    """ADM / OP / QC 各自独立从 0001 起算，同角色连续注册递增且不复用旧号。"""
    state = _stub_register(
        monkeypatch,
        [
            _invite(ROLE_ENTERPRISE_ADMIN, code="ADMINV01", invite_id=10),
            _invite(ROLE_OPERATOR, code="OPINV001", invite_id=11),
            _invite(ROLE_INSPECTOR, code="QCINV002", invite_id=12),
            _invite(ROLE_OPERATOR, code="OPINV003", invite_id=13),
        ],
    )
    admin = enterprise_service.register_employee(_payload(code="ADMINV01"))
    first_op = enterprise_service.register_employee(_payload(code="OPINV001"))
    first_qc = enterprise_service.register_employee(_payload(code="QCINV002"))
    second_op = enterprise_service.register_employee(_payload(code="OPINV003"))
    # 首个企业管理员、首个操作员、首个质检员均为 0001，第二个操作员为 0002
    assert admin["username"] == "E7_ADM_0001"
    assert first_op["username"] == "E7_OP_0001"
    assert first_qc["username"] == "E7_QC_0001"
    assert second_op["username"] == "E7_OP_0002"
    assert state["allocate_calls"] == [
        (7, "ADM"),
        (7, "OP"),
        (7, "QC"),
        (7, "OP"),
    ]


def test_username_collision_consumes_next_serial(monkeypatch):
    """自动账号与已有账号重名时继续取下一号重试，已消耗流水号不回收。"""
    state = _stub_register(
        monkeypatch,
        [_invite(ROLE_OPERATOR)],
        serials=[1, 2],
        taken_usernames=("E7_OP_0001",),
    )
    result = enterprise_service.register_employee(_payload())
    assert result["username"] == "E7_OP_0002"
    assert state["allocate_calls"] == [(7, "OP"), (7, "OP")]
    assert state["inserted"][0]["username"] == "E7_OP_0002"


def test_serial_exhausted_returns_9112(monkeypatch):
    """流水号超过 4 位上限 9999 → 409/9112，不创建账号。"""
    state = _stub_register(monkeypatch, [_invite(ROLE_OPERATOR)], serials=[10000])
    with pytest.raises(AccountSerialExhaustedError) as exc:
        enterprise_service.register_employee(_payload())
    assert exc.value.code == 9112
    assert exc.value.http_status == 409
    assert state["inserted"] == []


def test_missing_enterprise_during_allocation_returns_9102(monkeypatch):
    """取号时企业不存在 → 9102，不创建账号。"""
    state = _stub_register(monkeypatch, [_invite(ROLE_OPERATOR)], serials=[])
    with pytest.raises(EnterpriseNotFoundError) as exc:
        enterprise_service.register_employee(_payload())
    assert exc.value.code == 9102
    assert state["inserted"] == []


def test_nickname_optional_and_duplicates_allowed(monkeypatch):
    """昵称可选且允许重复：两名不同成员可使用相同昵称注册成功。"""
    state = _stub_register(
        monkeypatch,
        [
            _invite(ROLE_OPERATOR, code="OPINV001", invite_id=11),
            _invite(ROLE_INSPECTOR, code="QCINV002", invite_id=12),
        ],
    )
    first = enterprise_service.register_employee(
        _payload(code="OPINV001", nickname="张三")
    )
    second = enterprise_service.register_employee(
        _payload(code="QCINV002", nickname="张三")
    )
    assert first["username"] == "E7_OP_0001"
    assert second["username"] == "E7_QC_0001"
    assert first["nickname"] == "张三"
    assert second["nickname"] == "张三"
    assert [row["nickname"] for row in state["inserted"]] == ["张三", "张三"]


def test_nickname_defaults_to_generated_username(monkeypatch):
    """未填写昵称时默认取自动生成的账号。"""
    state = _stub_register(monkeypatch, [_invite(ROLE_ENTERPRISE_ADMIN)])
    result = enterprise_service.register_employee(_payload(nickname="  "))
    assert result["username"] == "E7_ADM_0001"
    assert result["nickname"] == "E7_ADM_0001"
    assert state["inserted"][0]["nickname"] == "E7_ADM_0001"


# ===================================================================
# 3. 企业负责人账号自定义，不占成员流水号
# ===================================================================


def test_owner_custom_username_not_using_member_serial(monkeypatch):
    """企业注册负责人账号使用自定义值，且不调用成员流水号分配。"""
    created = {"flag": False}
    inserted = []

    def fake_get_ent(name):
        if created["flag"]:
            return {"id": 5, "name": name}
        return None

    def fake_insert_ent(data):
        created["flag"] = True
        return 1

    monkeypatch.setattr(
        enterprise_service.enterprise_model, "get_enterprise_by_name", fake_get_ent
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model, "insert_enterprise", fake_insert_ent
    )
    monkeypatch.setattr(
        enterprise_service.user_model, "get_user_by_username", lambda name: None
    )
    monkeypatch.setattr(
        enterprise_service.user_model,
        "insert_user",
        lambda data: inserted.append(data) or 1,
    )
    monkeypatch.setattr(
        enterprise_service.enterprise_model,
        "allocate_account_serial",
        lambda eid: (_ for _ in ()).throw(AssertionError("负责人账号不应占用成员流水号")),
    )
    monkeypatch.setattr(
        enterprise_service, "hash_password", lambda pwd: "hashed:" + pwd
    )
    monkeypatch.setattr(enterprise_service, "write_log", lambda *a, **k: None)

    result = enterprise_service.register_enterprise(
        {
            "enterprise_name": "鲜达",
            "contact_person": "王总",
            "contact_phone": "13800000000",
            "admin_username": "boss_custom",
            "admin_password": "pass12345",
        }
    )
    assert result["admin"]["username"] == "boss_custom"
    assert inserted[0]["username"] == "boss_custom"
    assert inserted[0]["role"] == ROLE_ENTERPRISE_OWNER
    assert inserted[0]["nickname"] == "王总"


# ===================================================================
# 4. model 层取号：行锁事务、只增不减
# ===================================================================


def _fake_connection(row, executed, state):
    class FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params=()):
            executed.append((sql, params))

        def fetchone(self):
            return row

    class FakeConn:
        def cursor(self):
            return FakeCursor()

        def commit(self):
            state["committed"] = True

        def rollback(self):
            state["rolled_back"] = True

        def close(self):
            state["closed"] = True

    return FakeConn()


def test_model_allocate_account_serial_row_lock(monkeypatch):
    """取号使用 SELECT ... FOR UPDATE 行锁并按角色列递增，事务提交。"""
    executed = []
    state = {"committed": False, "rolled_back": False, "closed": False}
    conn = _fake_connection({"op_serial": 4}, executed, state)
    monkeypatch.setattr(enterprise_model, "get_connection", lambda: conn)
    assert enterprise_model.allocate_account_serial(7, "OP") == 5
    assert (
        "SELECT op_serial FROM t_enterprise WHERE id = %s FOR UPDATE" in executed[0][0]
    )
    assert executed[0][1] == (7,)
    assert "UPDATE t_enterprise SET op_serial = %s WHERE id = %s" in executed[1][0]
    assert executed[1][1] == (5, 7)
    assert state["committed"] is True
    assert state["rolled_back"] is False
    assert state["closed"] is True


def test_model_allocate_account_serial_role_columns(monkeypatch):
    """ADM / OP / QC 分别读写各自独立的流水号列，互不干扰。"""
    for role_code, column in (
        ("ADM", "adm_serial"),
        ("OP", "op_serial"),
        ("QC", "qc_serial"),
    ):
        executed = []
        state = {"committed": False, "rolled_back": False, "closed": False}
        conn = _fake_connection({column: 0}, executed, state)
        monkeypatch.setattr(enterprise_model, "get_connection", lambda c=conn: c)
        assert enterprise_model.allocate_account_serial(7, role_code) == 1
        assert column in executed[0][0]
        assert column in executed[1][0]


def test_model_allocate_account_serial_invalid_role(monkeypatch):
    """非法角色标识直接返回 None，不触碰数据库。"""
    called = []
    monkeypatch.setattr(enterprise_model, "get_connection", lambda: called.append(1))
    assert enterprise_model.allocate_account_serial(7, "ROOT") is None
    assert called == []


def test_model_allocate_account_serial_missing_enterprise(monkeypatch):
    """企业不存在时返回 None，不执行更新。"""
    executed = []
    state = {"committed": False, "rolled_back": False, "closed": False}
    conn = _fake_connection(None, executed, state)
    monkeypatch.setattr(enterprise_model, "get_connection", lambda: conn)
    assert enterprise_model.allocate_account_serial(999, "OP") is None
    assert len(executed) == 1
    assert state["committed"] is False
    assert state["closed"] is True
