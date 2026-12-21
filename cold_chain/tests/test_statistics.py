"""统计报表中心单元测试：model 聚合 → service 口径 → dto 校验 → route 只读。

分层覆盖：
1. model 层：各聚合查询用参数化条件、结果按分组返回；
2. service 层：三态/告警类型/质检结论缺失补零、合格率计算、浮点归一化；
3. dto 层：统计维度白名单、时间格式复用报表口径；
4. route 层：三个新增接口的参数解析、全角色只读放行、维度分发。

全程 monkeypatch model 层与权限校验，不连数据库、不签发真实 JWT；
不改动三态枚举、不新增流转业务，仅验证查询聚合与展示。
"""

import pytest
from flask import Flask, jsonify

from common.constants import (
    BATCH_STATUS_IN_STORAGE,
    BATCH_STATUS_NEW,
    ROLE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
)
from common.exception import BusinessError, ValidationError
from dto.stat_dto import StatQueryDTO
from route import stat_bp
from service import stat_service

# -------------------- model 层 --------------------


def test_model_count_by_status_uses_params(monkeypatch):
    """count_batches_by_status 用参数化时间条件并返回分组行。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return [{"status": BATCH_STATUS_NEW, "cnt": 2}]

    monkeypatch.setattr("model.stat_model.execute_query", fake_execute)
    from model import stat_model

    rows = stat_model.count_batches_by_status(
        "2026-12-01 00:00:00", "2026-12-31 23:59:59"
    )
    assert rows == [{"status": BATCH_STATUS_NEW, "cnt": 2}]
    assert "GROUP BY status" in captured["sql"]
    assert captured["params"] == ("2026-12-01 00:00:00", "2026-12-31 23:59:59")


def test_model_count_by_category_coalesces_null(monkeypatch):
    """按品类统计把 NULL 归入'未分类'。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        return [{"category": "未分类", "cnt": 3}]

    monkeypatch.setattr("model.stat_model.execute_query", fake_execute)
    from model import stat_model

    rows = stat_model.count_batches_by_category()
    assert rows[0]["category"] == "未分类"
    assert "COALESCE" in captured["sql"]


def test_model_no_sql_concatenation_of_time(monkeypatch):
    """时间值不进入 SQL 字符串，仅出现在 params 中（防注入）。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr("model.stat_model.execute_query", fake_execute)
    from model import stat_model

    evil = "2026-01-01' OR '1'='1"
    stat_model.count_alarms_by_type(evil, None)
    assert evil not in captured["sql"]
    assert evil in captured["params"]


# -------------------- service 层 --------------------


def _stub_stat_models(monkeypatch, **overrides):
    """统一替换 stat_model 的聚合方法，返回空结果，便于逐用例覆盖。"""
    defaults = {
        "count_batches_by_status": lambda s=None, e=None: [],
        "count_alarms_by_status": lambda s=None, e=None: [],
        "count_alarms_by_type": lambda s=None, e=None: [],
        "count_quality_by_result": lambda s=None, e=None: [],
        "count_batches_by_category": lambda s=None, e=None: [],
        "count_batches_by_cold_storage": lambda s=None, e=None: [],
        "avg_env_by_batch": lambda s=None, e=None: {},
        "count_daily_trend": lambda s=None, e=None: [],
    }
    defaults.update(overrides)
    for name, fn in defaults.items():
        monkeypatch.setattr("model.stat_model." + name, fn)


def test_service_batch_status_fills_zero(monkeypatch):
    """批次状态分布三态齐全，缺失状态补零，total 为各项和。"""
    _stub_stat_models(
        monkeypatch,
        count_batches_by_status=lambda s=None, e=None: [
            {"status": BATCH_STATUS_NEW, "cnt": 4}
        ],
    )
    result = stat_service.batch_status()
    assert [item["status"] for item in result["items"]] == [
        BATCH_STATUS_NEW,
        BATCH_STATUS_IN_STORAGE,
        "in_transit",
    ]
    assert result["items"][0]["count"] == 4
    assert result["items"][1]["count"] == 0
    assert result["total"] == 4


def test_service_overview_pass_rate(monkeypatch):
    """概览合格率 = pass/(pass+fail)*100，保留两位；无质检单为 0。"""
    _stub_stat_models(
        monkeypatch,
        count_quality_by_result=lambda s=None, e=None: [
            {"result": "pass", "cnt": 2},
            {"result": "fail", "cnt": 1},
        ],
        count_alarms_by_status=lambda s=None, e=None: [
            {"status": "pending", "cnt": 3},
            {"status": "confirmed", "cnt": 5},
        ],
    )
    result = stat_service.overview()
    assert result["quality_total"] == 3
    assert result["pass_rate"] == 66.67
    assert result["alarm_total"] == 8
    assert result["alarm_pending"] == 3


def test_service_overview_empty_is_zero(monkeypatch):
    """无数据时概览指标全部为 0，不出现 None。"""
    _stub_stat_models(monkeypatch)
    result = stat_service.overview()
    assert result["batch_total"] == 0
    assert result["pass_rate"] == 0.0
    assert result["avg_temperature"] == 0.0
    assert result["env_samples"] == 0


def test_service_alarm_distribution_fills_zero(monkeypatch):
    """告警类型分布温度/湿度齐全，缺失补零。"""
    _stub_stat_models(monkeypatch)
    result = stat_service.alarm_distribution()
    assert [item["alarm_type"] for item in result] == ["temp", "humidity"]
    assert all(item["count"] == 0 for item in result)


def test_service_quality_distribution_fills_zero(monkeypatch):
    """质检结论分布合格/不合格齐全，缺失补零。"""
    _stub_stat_models(monkeypatch)
    result = stat_service.quality_distribution()
    assert [item["result"] for item in result] == ["pass", "fail"]


# -------------------- dto 层 --------------------


def test_dto_dimension_whitelist():
    """统计维度须在白名单内，非法取值抛 1001。"""
    dto = StatQueryDTO.from_dict({"dimension": "category"})
    assert dto.dimension == "category"
    with pytest.raises(ValidationError):
        StatQueryDTO.from_dict({"dimension": "not_exist"})


def test_dto_reuses_report_time_format():
    """时间归一化复用报表口径：格式非法抛 4002。"""
    from common.exception import TimeRangeError

    with pytest.raises(TimeRangeError):
        StatQueryDTO.from_dict({"start_time": "not-a-time"})
    dto = StatQueryDTO.from_dict({"start_time": "2026-12-01"})
    assert dto.start_time == "2026-12-01 00:00:00"


# -------------------- route 层 --------------------


@pytest.fixture
def client(monkeypatch):
    """构造仅注册统计蓝图的轻量应用，并挂载统一业务异常处理。"""
    app = Flask(__name__)
    app.register_blueprint(stat_bp.stat_bp)

    @app.errorhandler(BusinessError)
    def handle_business(error):
        return jsonify(error.to_response()), error.http_status

    return app.test_client()


def _allow(monkeypatch, role=ROLE_ADMIN):
    """放行权限校验，返回记录 allow_roles 的列表。"""
    calls = []

    def fake_check(token, allow_roles):
        calls.append(list(allow_roles))
        return {"username": "tester", "role": role, "user_id": 1}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    return calls


def _deny(monkeypatch):
    """权限校验拒绝（1003）。"""
    from common.exception import ForbiddenError

    def fake_check(token, allow_roles):
        raise ForbiddenError()

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)


_HEADER = {"Authorization": "Bearer T"}


@pytest.mark.parametrize("role", [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR])
def test_overview_readonly_for_all_roles(client, monkeypatch, role):
    """概览接口对三角色只读开放。"""
    _allow(monkeypatch, role)
    _stub_stat_models(monkeypatch)
    resp = client.get("/api/statistics/overview", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["batch_total"] == 0


def test_group_stat_dispatches_dimensions(client, monkeypatch):
    """分组统计按 dimension 分发到对应 service 方法。"""
    _allow(monkeypatch)
    _stub_stat_models(monkeypatch)
    # 缺省维度返回批次状态分布（items + total）
    resp = client.get("/api/statistics/group", headers=_HEADER)
    assert "items" in resp.get_json()["data"]
    # category 维度返回品类列表
    resp = client.get("/api/statistics/group?dimension=category", headers=_HEADER)
    assert isinstance(resp.get_json()["data"], list)


def test_group_stat_invalid_dimension_maps_400(client, monkeypatch):
    """非法维度 → 400 / 1001。"""
    _allow(monkeypatch)
    _stub_stat_models(monkeypatch)
    resp = client.get("/api/statistics/group?dimension=bad", headers=_HEADER)
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 1001


def test_group_stat_invalid_time_maps_400_4002(client, monkeypatch):
    """非法时间 → 400 / 4002。"""
    _allow(monkeypatch)
    _stub_stat_models(monkeypatch)
    resp = client.get("/api/statistics/group?start_time=not-a-time", headers=_HEADER)
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 4002


def test_statistics_forbidden(client, monkeypatch):
    """越权访问 → 403 / 1003。"""
    _deny(monkeypatch)
    resp = client.get("/api/statistics/overview", headers=_HEADER)
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003


def test_trend_readonly_for_all_roles(client, monkeypatch):
    """趋势接口对三角色只读开放。"""
    for role in (ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR):
        _allow(monkeypatch, role)
        _stub_stat_models(monkeypatch)
        resp = client.get("/api/statistics/trend", headers=_HEADER)
        assert resp.status_code == 200


def test_all_stat_endpoints_require_three_roles(client, monkeypatch):
    """三个统计接口均声明三角色白名单。"""
    calls = _allow(monkeypatch)
    _stub_stat_models(monkeypatch)
    for path in (
        "/api/statistics/overview",
        "/api/statistics/group",
        "/api/statistics/trend",
    ):
        client.get(path, headers=_HEADER)
    assert calls == [[ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR]] * 3
