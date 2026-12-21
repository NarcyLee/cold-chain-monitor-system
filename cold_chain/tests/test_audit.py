"""操作日志审计分析单元测试：model 聚合 → service 口径/异常规则 → dto → route 管理员只读。

分层覆盖：
1. model 层：参数化时间条件、参数顺序、IN 占位符、防注入；
2. service 层：概览汇总、小时补零、分组分发、异常分级与排序、空数据归零；
3. dto 层：统计维度白名单、时间复用报表口径；
4. route 层：三个审计接口仅管理员可访问、维度分发、异常映射。

全程 monkeypatch model 层与权限校验，不连数据库、不签发真实 JWT；
不改动 t_operation_log 表结构与原有日志接口，仅验证只读聚合与审计规则。
"""

import pytest
from flask import Flask, jsonify

from common.constants import ROLE_ADMIN
from common.exception import BusinessError, ValidationError
from dto.audit_dto import AuditQueryDTO
from route import audit_bp
from service import audit_service

# -------------------- model 层 --------------------


def test_model_count_logs_uses_params(monkeypatch):
    """count_logs 用参数化时间条件并返回总数。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return [{"total": 12}]

    monkeypatch.setattr("model.audit_model.execute_query", fake_execute)
    from model import audit_model

    total = audit_model.count_logs("2026-12-01 00:00:00", "2026-12-31 23:59:59")
    assert total == 12
    assert "COUNT(*)" in captured["sql"]
    assert captured["params"] == ("2026-12-01 00:00:00", "2026-12-31 23:59:59")


def test_model_count_by_hour_groups(monkeypatch):
    """按小时统计使用 HOUR(created_at) 分组。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        return [{"hour": 9, "cnt": 4}]

    monkeypatch.setattr("model.audit_model.execute_query", fake_execute)
    from model import audit_model

    rows = audit_model.count_by_hour()
    assert rows == [{"hour": 9, "cnt": 4}]
    assert "GROUP BY HOUR(created_at)" in captured["sql"]


def test_model_night_ops_params_order(monkeypatch):
    """非工作时段查询参数依次为起止小时、时间范围。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr("model.audit_model.execute_query", fake_execute)
    from model import audit_model

    audit_model.find_night_ops_by_operator(
        "2026-12-01 00:00:00", "2026-12-31 23:59:59", 0, 5
    )
    assert "BETWEEN %s AND %s" in captured["sql"]
    assert captured["params"] == (
        0,
        5,
        "2026-12-01 00:00:00",
        "2026-12-31 23:59:59",
    )


def test_model_no_sql_concatenation_of_time(monkeypatch):
    """时间值只进入 params，不拼接进 SQL 字符串（防注入）。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr("model.audit_model.execute_query", fake_execute)
    from model import audit_model

    evil = "2026-01-01' OR '1'='1"
    audit_model.count_logs(evil, None)
    assert evil not in captured["sql"]
    assert evil in captured["params"]


def test_model_sensitive_types_placeholders(monkeypatch):
    """敏感操作 IN 列表占位符按类型个数生成，类型值只进 params；空列表返回空。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr("model.audit_model.execute_query", fake_execute)
    from model import audit_model

    audit_model.find_sensitive_ops_by_operator(
        None, None, ("reset_password", "create_account")
    )
    assert "IN (%s, %s)" in captured["sql"]
    assert captured["params"] == ("reset_password", "create_account")
    assert audit_model.find_sensitive_ops_by_operator(None, None, ()) == []


# -------------------- service 层 --------------------


def _stub_audit_models(monkeypatch, **overrides):
    """统一替换 audit_model 全部聚合方法，默认返回空结果，便于逐用例覆盖。"""
    defaults = {
        "count_logs": lambda s=None, e=None: 0,
        "count_distinct_operators": lambda s=None, e=None: 0,
        "count_by_type": lambda s=None, e=None: [],
        "count_by_operator": lambda s=None, e=None: [],
        "count_by_hour": lambda s=None, e=None: [],
        "count_by_day": lambda s=None, e=None: [],
        "find_login_failed_by_operator": lambda s=None, e=None, t=3: [],
        "find_forbidden_by_operator": lambda s=None, e=None: [],
        "find_sensitive_ops_by_operator": lambda s=None, e=None, ts=(): [],
        "find_night_ops_by_operator": lambda s=None, e=None, a=0, b=5: [],
    }
    defaults.update(overrides)
    for name, fn in defaults.items():
        monkeypatch.setattr("model.audit_model." + name, fn)


def test_service_overview_counts(monkeypatch):
    """概览聚合各类型计数：登录失败、越权、敏感操作（3 类）、导出（2 类）。"""
    _stub_audit_models(
        monkeypatch,
        count_logs=lambda s=None, e=None: 12,
        count_distinct_operators=lambda s=None, e=None: 3,
        count_by_type=lambda s=None, e=None: [
            {"operation_type": "login_failed", "cnt": 2},
            {"operation_type": "forbidden_access", "cnt": 1},
            {"operation_type": "reset_password", "cnt": 1},
            {"operation_type": "create_account", "cnt": 1},
            {"operation_type": "update_account", "cnt": 1},
            {"operation_type": "export_report", "cnt": 1},
            {"operation_type": "export_quality_pdf", "cnt": 1},
            {"operation_type": "create_batch", "cnt": 5},
        ],
    )
    result = audit_service.overview()
    assert result["total_logs"] == 12
    assert result["unique_operators"] == 3
    assert result["login_failed"] == 2
    assert result["forbidden_access"] == 1
    assert result["sensitive_ops"] == 3
    assert result["export_ops"] == 2


def test_service_overview_empty_zero(monkeypatch):
    """无数据时概览指标全部为 0。"""
    _stub_audit_models(monkeypatch)
    result = audit_service.overview()
    assert result == {
        "total_logs": 0,
        "unique_operators": 0,
        "login_failed": 0,
        "forbidden_access": 0,
        "sensitive_ops": 0,
        "export_ops": 0,
    }


def test_service_group_hour_fills_zero(monkeypatch):
    """按小时分组补齐 0~23 共 24 项，缺失小时为 0。"""
    _stub_audit_models(
        monkeypatch,
        count_by_hour=lambda s=None, e=None: [{"hour": 9, "cnt": 4}],
    )
    result = audit_service.group(dimension="hour")
    assert len(result) == 24
    assert result[9] == {"hour": 9, "count": 4}
    assert result[0] == {"hour": 0, "count": 0}


def test_service_group_dispatches_dimensions(monkeypatch):
    """分组统计按维度返回对应键：operator / day / operation_type（缺省）。"""
    _stub_audit_models(
        monkeypatch,
        count_by_operator=lambda s=None, e=None: [{"operator": "admin", "cnt": 3}],
        count_by_day=lambda s=None, e=None: [{"day": "2026-12-19", "cnt": 5}],
        count_by_type=lambda s=None, e=None: [{"operation_type": "login", "cnt": 7}],
    )
    by_operator = audit_service.group(dimension="operator")
    assert by_operator == [{"operator": "admin", "count": 3}]
    by_day = audit_service.group(dimension="day")
    assert by_day == [{"day": "2026-12-19", "count": 5}]
    default = audit_service.group(dimension=None)
    assert default == [{"operation_type": "login", "count": 7}]


def test_service_anomalies_sorted_by_level(monkeypatch):
    """异常项按等级 high→medium→low 排序，同级按次数降序。"""
    _stub_audit_models(
        monkeypatch,
        find_login_failed_by_operator=lambda s=None, e=None, t=3: [
            {"operator": "u1", "cnt": 5, "last_time": "2026-12-19 10:00:00"}
        ],
        find_forbidden_by_operator=lambda s=None, e=None: [
            {"operator": "u2", "cnt": 1, "last_time": "2026-12-19 11:00:00"},
            {"operator": "u3", "cnt": 4, "last_time": "2026-12-19 12:00:00"},
        ],
        find_sensitive_ops_by_operator=lambda s=None, e=None, ts=(): [
            {"operator": "admin", "cnt": 2, "last_time": "2026-12-19 09:00:00"}
        ],
        find_night_ops_by_operator=lambda s=None, e=None, a=0, b=5: [
            {"operator": "u4", "cnt": 1, "last_time": "2026-12-19 03:00:00"}
        ],
    )
    result = audit_service.anomalies()
    assert result["total"] == 5
    levels = [item["level"] for item in result["items"]]
    assert levels == ["high", "medium", "medium", "medium", "low"]
    # 同为 medium：u3(4 次) 应在 admin(2 次) 之前
    medium_ops = [
        item["operator"] for item in result["items"] if item["level"] == "medium"
    ]
    assert medium_ops[0] == "u3"
    first = result["items"][0]
    assert first["anomaly_type"] == "brute_force"
    assert first["label"] == "高频登录失败"
    assert "last_time" in first and "description" in first


def test_service_anomalies_rules_thresholds(monkeypatch):
    """服务向 model 传入登录失败阈值 3 与敏感操作类型清单。"""
    captured = {}

    def fake_brute(s=None, e=None, t=0):
        captured["threshold"] = t
        return []

    def fake_sensitive(s=None, e=None, ts=()):
        captured["types"] = list(ts)
        return []

    _stub_audit_models(
        monkeypatch,
        find_login_failed_by_operator=fake_brute,
        find_sensitive_ops_by_operator=fake_sensitive,
    )
    audit_service.anomalies()
    assert captured["threshold"] == 3
    assert captured["types"] == ["reset_password", "create_account", "update_account"]


def test_service_anomalies_empty(monkeypatch):
    """无异常时返回 total=0、items=[]。"""
    _stub_audit_models(monkeypatch)
    assert audit_service.anomalies() == {"total": 0, "items": []}


# -------------------- dto 层 --------------------


def test_dto_dimension_whitelist():
    """统计维度须在白名单内，非法取值抛 1001。"""
    dto = AuditQueryDTO.from_dict({"dimension": "hour"})
    assert dto.dimension == "hour"
    with pytest.raises(ValidationError):
        AuditQueryDTO.from_dict({"dimension": "not_exist"})


def test_dto_reuses_report_time_format():
    """时间归一化复用报表口径：格式非法抛 4002。"""
    from common.exception import TimeRangeError

    with pytest.raises(TimeRangeError):
        AuditQueryDTO.from_dict({"start_time": "not-a-time"})
    dto = AuditQueryDTO.from_dict({"start_time": "2026-12-01"})
    assert dto.start_time == "2026-12-01 00:00:00"


# -------------------- route 层 --------------------


@pytest.fixture
def client(monkeypatch):
    """构造仅注册审计蓝图的轻量应用，并挂载统一业务异常处理。"""
    app = Flask(__name__)
    app.register_blueprint(audit_bp.audit_bp)

    @app.errorhandler(BusinessError)
    def handle_business(error):
        return jsonify(error.to_response()), error.http_status

    return app.test_client()


def _allow(monkeypatch, role=ROLE_ADMIN):
    """放行权限校验，返回记录 allow_roles 的列表。"""
    calls = []

    def fake_check(token, allow_roles):
        calls.append(list(allow_roles))
        return {"username": "admin", "role": role, "user_id": 1}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    return calls


def _deny(monkeypatch):
    """权限校验拒绝（1003）。"""
    from common.exception import ForbiddenError

    def fake_check(token, allow_roles):
        raise ForbiddenError()

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)


_HEADER = {"Authorization": "Bearer T"}


def test_route_overview_admin_ok(client, monkeypatch):
    """管理员可访问审计概览，返回概览字段。"""
    _allow(monkeypatch)
    _stub_audit_models(monkeypatch)
    resp = client.get("/api/audit/overview", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["total_logs"] == 0


def test_route_forbidden_for_operator_and_inspector(client, monkeypatch):
    """操作员/质检员访问审计接口 → 403 / 1003。"""
    _deny(monkeypatch)
    for path in (
        "/api/audit/overview",
        "/api/audit/group",
        "/api/audit/anomalies",
    ):
        resp = client.get(path, headers=_HEADER)
        assert resp.status_code == 403
        assert resp.get_json()["code"] == 1003


def test_route_all_endpoints_declare_admin_whitelist(client, monkeypatch):
    """三个审计接口均声明仅管理员白名单。"""
    calls = _allow(monkeypatch)
    _stub_audit_models(monkeypatch)
    for path in ("/api/audit/overview", "/api/audit/group", "/api/audit/anomalies"):
        client.get(path, headers=_HEADER)
    assert calls == [[ROLE_ADMIN]] * 3


def test_route_group_dispatches_dimension(client, monkeypatch):
    """分组接口按 dimension 分发，默认返回操作类型分布。"""
    _allow(monkeypatch)
    _stub_audit_models(
        monkeypatch,
        count_by_operator=lambda s=None, e=None: [{"operator": "admin", "cnt": 2}],
        count_by_type=lambda s=None, e=None: [{"operation_type": "login", "cnt": 3}],
    )
    default = client.get("/api/audit/group", headers=_HEADER)
    assert default.get_json()["data"] == [{"operation_type": "login", "count": 3}]
    by_op = client.get("/api/audit/group?dimension=operator", headers=_HEADER)
    assert by_op.get_json()["data"] == [{"operator": "admin", "count": 2}]


def test_route_group_invalid_dimension_maps_400(client, monkeypatch):
    """非法维度 → 400 / 1001。"""
    _allow(monkeypatch)
    _stub_audit_models(monkeypatch)
    resp = client.get("/api/audit/group?dimension=bad", headers=_HEADER)
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 1001


def test_route_invalid_time_maps_400_4002(client, monkeypatch):
    """非法时间 → 400 / 4002。"""
    _allow(monkeypatch)
    _stub_audit_models(monkeypatch)
    resp = client.get("/api/audit/overview?start_time=not-a-time", headers=_HEADER)
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 4002


def test_route_anomalies_response_structure(client, monkeypatch):
    """异常检测接口返回 {total, items} 结构。"""
    _allow(monkeypatch)
    _stub_audit_models(monkeypatch)
    resp = client.get("/api/audit/anomalies", headers=_HEADER)
    body = resp.get_json()["data"]
    assert body == {"total": 0, "items": []}


def test_route_time_forwarded_normalized(client, monkeypatch):
    """时间参数经 DTO 归一化后转发给 service（YYYY-MM-DD → 带时分秒）。"""
    _allow(monkeypatch)
    seen = {}

    def fake_overview(start=None, end=None):
        seen["start"] = start
        seen["end"] = end
        return {}

    monkeypatch.setattr("service.audit_service.overview", fake_overview)
    client.get(
        "/api/audit/overview?start_time=2026-12-01&end_time=2026-12-31", headers=_HEADER
    )
    assert seen == {"start": "2026-12-01 00:00:00", "end": "2026-12-31 00:00:00"}
