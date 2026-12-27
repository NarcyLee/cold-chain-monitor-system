"""接口集成测试：面向 50 个 /api 接口的异常、边界与权限场景补齐。

定位与分工：
- test_routes.py 覆盖各接口的“成功转发”路径；
- test_security_endpoints.py 覆盖“未登录 401”“部分越权 403”；
- test_permission.py 覆盖权限服务 unit 层；
- 本文件聚焦**路由层集成**：通过 Flask test_client 发出真实 HTTP 请求，
  验证每个接口在 service 抛业务异常时的“错误码 → HTTP 状态”映射、参数边界
  的归一化/透传，以及各接口声明的 allow_roles 角色白名单是否精确。

隔离手段：monkeypatch 替换 check_permission 与各 service 函数，不连数据库、
不签发真实 JWT、不启动服务。所有断言按错误码与响应结构校验。

说明：DTO 的字段级校验（长度、格式、枚举）由各 test_*_dto.py 单测覆盖；本文件
在路由层通过让 service 抛对应异常，验证异常能被全局处理器正确转换为响应。
"""

import pytest
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.exception import (
    AccountExistsError,
    AccountNotFoundError,
    AccountOrPasswordError,
    AlarmAlreadyConfirmedError,
    BatchExistsError,
    BatchNotFoundError,
    BatchStatusError,
    ColdStorageExistsError,
    EquipmentExistsError,
    EquipmentNotFoundError,
    ForbiddenError,
    InvalidAlarmTypeError,
    InvalidQualityResultError,
    QualityRemarkRequiredError,
    ReportRangeTooWideError,
    RoleChangeForbiddenError,
    RouteStatusError,
    ThresholdConfigError,
    ThresholdTemplateExistsError,
    ThresholdTemplateNotFoundError,
    TimeRangeError,
    TransportRouteNotFoundError,
    ValidationError,
    VehicleBindingError,
    VehicleExistsError,
)
from common.resp import fail
from route import (
    account_bp,
    archive_bp,
    auth_bp,
    batch_bp,
    equipment_bp,
    log_bp,
    monitor_bp,
    notification_bp,
    quality_bp,
    report_bp,
    threshold_bp,
    transport_bp,
)

# 全部 API 蓝图（不含 page_bp 页面路由）
_API_BLUEPRINTS = (
    auth_bp.auth_bp,
    account_bp.account_bp,
    archive_bp.archive_bp,
    batch_bp.batch_bp,
    monitor_bp.monitor_bp,
    quality_bp.quality_bp,
    log_bp.log_bp,
    transport_bp.transport_bp,
    report_bp.report_bp,
    notification_bp.notification_bp,
    threshold_bp.threshold_bp,
    equipment_bp.equipment_bp,
)

_HEADER = {"Authorization": "Bearer T"}
ALL_ROLES = (ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR)


def _build_app():
    """构造注册全部 API 蓝图与统一异常处理的应用。"""
    app = Flask(__name__)
    for blueprint in _API_BLUEPRINTS:
        app.register_blueprint(blueprint)

    @app.errorhandler(Exception)
    def handle(error):
        from common.exception import BusinessError

        if isinstance(error, BusinessError):
            return jsonify(error.to_response()), error.http_status
        if isinstance(error, HTTPException):
            if error.code in (404, 405):
                return jsonify(fail(1004, "请求路径或方法不存在")), 404
            return jsonify(fail(1001, error.description or error.name)), error.code
        return jsonify(fail(1005, "服务端内部错误")), 500

    return app


@pytest.fixture
def client():
    """返回测试客户端。"""
    return _build_app().test_client()


def _allow(monkeypatch, role=ROLE_ADMIN, username="admin", user_id=7):
    """放行权限校验，返回记录 allow_roles 的列表，供断言角色白名单。"""
    calls = []

    def fake_check(token, allow_roles):
        calls.append(list(allow_roles))
        return {
            "username": username,
            "role": role,
            "user_id": user_id,
        }

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    return calls


def _deny(monkeypatch, error=None):
    """让权限校验抛出指定异常（默认 1003）。"""

    def fake_check(token, allow_roles):
        raise error or ForbiddenError()

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)


def _assert_error(response, http_status, code):
    """断言响应状态码与业务错误码。"""
    assert response.status_code == http_status, response.get_data(as_text=True)
    assert response.get_json()["code"] == code


def _raise(error):
    """返回一个抛出指定异常的 service 替身。"""

    def _faker(*args, **kwargs):
        raise error

    return _faker


# ===================================================================
# 认证接口：POST /api/auth/login、POST /api/auth/logout
# ===================================================================


def test_login_wrong_credentials_maps_401_2001(client, monkeypatch):
    """登录账号或密码错误 → 401 / 2001。"""
    monkeypatch.setattr("service.auth_service.login", _raise(AccountOrPasswordError()))
    response = client.post("/api/auth/login", json={"username": "u", "password": "p"})
    _assert_error(response, 401, 2001)


def test_login_validation_error_maps_400_1001(client, monkeypatch):
    """登录参数校验失败（service 抛 ValidationError）→ 400 / 1001。"""
    monkeypatch.setattr("service.auth_service.login", _raise(ValidationError("账号格式非法")))
    response = client.post("/api/auth/login", json={"username": "", "password": "p"})
    _assert_error(response, 400, 1001)


def test_logout_invalid_token_maps_401_1002(client, monkeypatch):
    """登出凭证失效 → 401 / 1002。"""
    from common.exception import UnauthorizedError

    monkeypatch.setattr("service.auth_service.logout", _raise(UnauthorizedError()))
    response = client.post("/api/auth/logout", headers=_HEADER)
    _assert_error(response, 401, 1002)


# ===================================================================
# 账号管理接口：仅管理员（GET/POST /api/accounts、PUT、reset-password）
# ===================================================================


def test_accounts_endpoints_require_admin_role(client, monkeypatch):
    """账号管理四个接口均声明管理员白名单。"""
    calls = _allow(monkeypatch)
    monkeypatch.setattr("service.user_service.list_users", lambda *a, **k: [])
    monkeypatch.setattr("service.user_service.list_users_total", lambda *a, **k: 0)
    monkeypatch.setattr("service.user_service.create_user", lambda *a, **k: {})
    monkeypatch.setattr("service.user_service.update_user", lambda *a, **k: {})
    monkeypatch.setattr("service.user_service.reset_password", lambda *a, **k: {})

    client.get("/api/accounts", headers=_HEADER)
    client.post("/api/accounts", json={}, headers=_HEADER)
    client.put("/api/accounts/1", json={}, headers=_HEADER)
    client.post("/api/accounts/1/reset-password", json={}, headers=_HEADER)

    assert calls == [[ROLE_ADMIN]] * 4


def test_create_account_duplicate_maps_409_2004(client, monkeypatch):
    """新增账号用户名重复 → 409 / 2004。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.user_service.create_user", _raise(AccountExistsError())
    )
    response = client.post("/api/accounts", json={"username": "admin"}, headers=_HEADER)
    _assert_error(response, 409, 2004)


def test_update_account_not_found_maps_404_2003(client, monkeypatch):
    """修改不存在的账号 → 404 / 2003。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.user_service.update_user", _raise(AccountNotFoundError())
    )
    response = client.put("/api/accounts/99", json={"status": 0}, headers=_HEADER)
    _assert_error(response, 404, 2003)


def test_update_account_role_change_forbidden_maps_422_2005(client, monkeypatch):
    """禁止修改自身角色 → 422 / 2005。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.user_service.update_user", _raise(RoleChangeForbiddenError())
    )
    response = client.put("/api/accounts/1", json={"role": "admin"}, headers=_HEADER)
    _assert_error(response, 422, 2005)


def test_reset_password_not_found_maps_404_2003(client, monkeypatch):
    """重置不存在账号密码 → 404 / 2003。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.user_service.reset_password", _raise(AccountNotFoundError())
    )
    response = client.post(
        "/api/accounts/99/reset-password",
        json={"new_password": "abcdefgh"},
        headers=_HEADER,
    )
    _assert_error(response, 404, 2003)


def test_reset_password_forbidden_for_operator(client, monkeypatch):
    """操作员重置密码被拒 → 403 / 1003。"""
    _deny(monkeypatch)
    response = client.post(
        "/api/accounts/1/reset-password",
        json={"new_password": "abcdefgh"},
        headers=_HEADER,
    )
    _assert_error(response, 403, 1003)


# ===================================================================
# 基础档案接口：冷库/车辆 新增与修改（仅管理员）
# ===================================================================


def test_create_cold_storage_duplicate_maps_409_3001(client, monkeypatch):
    """新增冷库编号重复 → 409 / 3001。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.archive_service.create_cold_storage", _raise(ColdStorageExistsError())
    )
    response = client.post("/api/cold-storages", json={}, headers=_HEADER)
    _assert_error(response, 409, 3001)


def test_create_cold_storage_bad_threshold_maps_422_3003(client, monkeypatch):
    """冷库滞环阈值不满足 L < H → 422 / 3003。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.archive_service.create_cold_storage", _raise(ThresholdConfigError())
    )
    response = client.post("/api/cold-storages", json={}, headers=_HEADER)
    _assert_error(response, 422, 3003)


def test_update_cold_storage_bad_threshold_maps_422_3003(client, monkeypatch):
    """修改冷库阈值非法 → 422 / 3003。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.archive_service.update_cold_storage", _raise(ThresholdConfigError())
    )
    response = client.put("/api/cold-storages/1", json={}, headers=_HEADER)
    _assert_error(response, 422, 3003)


def test_create_vehicle_duplicate_maps_409_3002(client, monkeypatch):
    """新增车辆车牌重复 → 409 / 3002。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.archive_service.create_vehicle", _raise(VehicleExistsError())
    )
    response = client.post("/api/vehicles", json={}, headers=_HEADER)
    _assert_error(response, 409, 3002)


def test_update_vehicle_bad_threshold_maps_422_3003(client, monkeypatch):
    """修改车辆阈值非法 → 422 / 3003。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.archive_service.update_vehicle", _raise(ThresholdConfigError())
    )
    response = client.put("/api/vehicles/1", json={}, headers=_HEADER)
    _assert_error(response, 422, 3003)


def test_archive_write_forbidden_for_operator_and_inspector(client, monkeypatch):
    """操作员/质检员不可维护档案 → 403 / 1003。"""
    _deny(monkeypatch)
    for path in ("/api/cold-storages", "/api/vehicles"):
        _assert_error(client.post(path, json={}, headers=_HEADER), 403, 1003)
        _assert_error(client.put(path + "/1", json={}, headers=_HEADER), 403, 1003)


# ===================================================================
# 批次生命周期接口：新建/入库/出库/详情 + 溯源 + 看板
# ===================================================================


def test_create_batch_endpoints_require_operator_role(client, monkeypatch):
    """批次写接口（新建/入库/出库）声明操作员白名单。"""
    calls = _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr("service.batch_service.create_batch", lambda *a, **k: {})
    monkeypatch.setattr("service.batch_service.inbound", lambda *a, **k: {})
    monkeypatch.setattr("service.batch_service.outbound", lambda *a, **k: {})

    client.post("/api/batches", json={}, headers=_HEADER)
    client.post("/api/batches/1/inbound", json={}, headers=_HEADER)
    client.post("/api/batches/1/outbound", json={"vehicle_id": 1}, headers=_HEADER)

    assert calls == [[ROLE_OPERATOR]] * 3


def test_create_batch_duplicate_maps_409_3004(client, monkeypatch):
    """新建批次编号重复 → 409 / 3004。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr(
        "service.batch_service.create_batch", _raise(BatchExistsError())
    )
    response = client.post("/api/batches", json={"batch_no": "B1"}, headers=_HEADER)
    _assert_error(response, 409, 3004)


def test_create_batch_template_missing_maps_404_3012(client, monkeypatch):
    """新建批次引用不存在阈值模板 → 404 / 3012。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr(
        "service.batch_service.create_batch", _raise(ThresholdTemplateNotFoundError())
    )
    response = client.post("/api/batches", json={"batch_no": "B1"}, headers=_HEADER)
    _assert_error(response, 404, 3012)


def test_inbound_batch_not_found_maps_404_3005(client, monkeypatch):
    """入库不存在的批次 → 404 / 3005。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr("service.batch_service.inbound", _raise(BatchNotFoundError()))
    response = client.post("/api/batches/99/inbound", json={}, headers=_HEADER)
    _assert_error(response, 404, 3005)


def test_inbound_status_error_maps_422_3006(client, monkeypatch):
    """入库状态顺序不符 → 422 / 3006。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr("service.batch_service.inbound", _raise(BatchStatusError()))
    response = client.post("/api/batches/1/inbound", json={}, headers=_HEADER)
    _assert_error(response, 422, 3006)


def test_outbound_vehicle_binding_maps_404_3007(client, monkeypatch):
    """出库绑定不存在车辆 → 404 / 3007。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr("service.batch_service.outbound", _raise(VehicleBindingError()))
    response = client.post(
        "/api/batches/1/outbound", json={"vehicle_id": 99}, headers=_HEADER
    )
    _assert_error(response, 404, 3007)


def test_outbound_passes_raw_vehicle_id_to_service(client, monkeypatch):
    """出库路由将 vehicle_id 边界值原样透传给 service。

    说明：vehicle_id 的正整数校验由 service 层 BatchOutboundDTO 负责（见
    test_batch_dto.py），路由层只做参数接收与转发；此处验证边界值不被路由层
    改写，体现分层职责边界。
    """
    _allow(monkeypatch, role=ROLE_OPERATOR)
    seen = {}

    def fake_outbound(batch_id, vehicle_id, location, operator):
        seen["vehicle_id"] = vehicle_id
        seen["location"] = location
        return {"id": batch_id}

    monkeypatch.setattr("service.batch_service.outbound", fake_outbound)
    response = client.post(
        "/api/batches/1/outbound",
        json={"vehicle_id": -1, "location": "冷库A"},
        headers=_HEADER,
    )
    assert response.status_code == 200
    assert seen["vehicle_id"] == -1
    assert seen["location"] == "冷库A"


def test_batch_writes_forbidden_for_inspector(client, monkeypatch):
    """质检员不可写批次流转（新建/入库/出库）→ 403 / 1003。"""
    _deny(monkeypatch)
    for path, body in (
        ("/api/batches", {}),
        ("/api/batches/1/inbound", {}),
        ("/api/batches/1/outbound", {"vehicle_id": 1}),
    ):
        _assert_error(client.post(path, json=body, headers=_HEADER), 403, 1003)


def test_get_batch_detail_not_found_maps_404_3005(client, monkeypatch):
    """批次详情不存在 → 404 / 3005。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.batch_service.get_batch_detail", _raise(BatchNotFoundError())
    )
    response = client.get("/api/batches/99", headers=_HEADER)
    _assert_error(response, 404, 3005)


def test_trace_readonly_for_all_roles(client, monkeypatch):
    """溯源查询对三角色均只读开放。"""
    monkeypatch.setattr("service.trace_service.trace_batch", lambda batch_no: {})
    for role in ALL_ROLES:
        _allow(monkeypatch, role=role)
        assert client.get("/api/trace/B1", headers=_HEADER).status_code == 200


def test_trace_batch_not_found_maps_404_5004(client, monkeypatch):
    """溯源批次不存在 → 404 / 5004。"""
    _allow(monkeypatch)
    from common.exception import TraceBatchNotFoundError

    monkeypatch.setattr(
        "service.trace_service.trace_batch", _raise(TraceBatchNotFoundError())
    )
    response = client.get("/api/trace/B404", headers=_HEADER)
    _assert_error(response, 404, 5004)


def test_board_list_invalid_status_maps_400_1001(client, monkeypatch):
    """看板列表 status 非法取值 → 400 / 1001（DTO 层校验）。"""
    _allow(monkeypatch)
    monkeypatch.setattr("service.batch_service.list_batches", lambda *a, **k: [])
    monkeypatch.setattr("service.batch_service.list_batches_total", lambda *a, **k: 0)
    response = client.get("/api/batches/board/list?status=INVALID", headers=_HEADER)
    _assert_error(response, 400, 1001)


def test_board_timeline_invalid_time_maps_400_4002(client, monkeypatch):
    """看板时间线时间格式非法 → 400 / 4002。"""
    _allow(monkeypatch)
    response = client.get(
        "/api/batches/board/timeline?batch_no=B1&start_time=not-a-time", headers=_HEADER
    )
    _assert_error(response, 400, 4002)


def test_board_timeline_batch_not_found_maps_404_3005(client, monkeypatch):
    """看板时间线批次不存在 → 404 / 3005。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.batch_service.batch_timeline", _raise(BatchNotFoundError())
    )
    response = client.get("/api/batches/board/timeline?batch_no=B404", headers=_HEADER)
    _assert_error(response, 404, 3005)


def test_board_readonly_for_all_roles(client, monkeypatch):
    """看板 summary/list/timeline 对三角色只读开放。"""
    monkeypatch.setattr("service.batch_service.status_distribution", lambda: {})
    monkeypatch.setattr("service.batch_service.list_batches", lambda *a, **k: [])
    monkeypatch.setattr("service.batch_service.list_batches_total", lambda *a, **k: 0)
    monkeypatch.setattr("service.batch_service.batch_timeline", lambda *a, **k: {})
    for role in ALL_ROLES:
        _allow(monkeypatch, role=role)
        for path in (
            "/api/batches/board/summary",
            "/api/batches/board/list",
            "/api/batches/board/timeline?batch_no=B1",
        ):
            assert client.get(path, headers=_HEADER).status_code == 200


# ===================================================================
# 温湿度/看板/告警接口
# ===================================================================


def test_env_data_batch_required_maps_400_1001(client, monkeypatch):
    """温湿度查询缺批次编号 → 400 / 1001。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.env_service.query_env_data", _raise(ValidationError("批次编号不能为空"))
    )
    response = client.get("/api/env-data", headers=_HEADER)
    _assert_error(response, 400, 1001)


def test_env_data_time_range_maps_400_4002(client, monkeypatch):
    """温湿度查询时间起晚于止 → 400 / 4002。"""
    _allow(monkeypatch)
    monkeypatch.setattr("service.env_service.query_env_data", _raise(TimeRangeError()))
    response = client.get(
        "/api/env-data?batch_no=B1&start_time=2026-12-02&end_time=2026-12-01",
        headers=_HEADER,
    )
    _assert_error(response, 400, 4002)


def test_env_data_batch_not_found_maps_404_3005(client, monkeypatch):
    """温湿度查询批次不存在 → 404 / 3005。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.env_service.query_env_data", _raise(BatchNotFoundError())
    )
    response = client.get("/api/env-data?batch_no=B404", headers=_HEADER)
    _assert_error(response, 404, 3005)


def test_alarms_invalid_type_maps_400_4005(client, monkeypatch):
    """告警列表 alarm_type 非法 → 400 / 4005。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.monitor_service.list_alarms", _raise(InvalidAlarmTypeError())
    )
    response = client.get("/api/alarms?alarm_type=bad", headers=_HEADER)
    _assert_error(response, 400, 4005)


def test_confirm_alarm_already_confirmed_maps_422_4004(client, monkeypatch):
    """重复确认告警 → 422 / 4004。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr(
        "service.monitor_service.confirm_alarm", _raise(AlarmAlreadyConfirmedError())
    )
    response = client.post("/api/alarms/1/confirm", json={}, headers=_HEADER)
    _assert_error(response, 422, 4004)


def test_confirm_alarm_requires_operator_or_admin(client, monkeypatch):
    """确认告警声明操作员/管理员白名单，质检员不可。"""
    calls = _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr("service.monitor_service.confirm_alarm", lambda *a, **k: {})
    client.post("/api/alarms/1/confirm", json={}, headers=_HEADER)
    assert calls == [[ROLE_OPERATOR, ROLE_ADMIN]]

    _deny(monkeypatch)
    _assert_error(
        client.post("/api/alarms/1/confirm", json={}, headers=_HEADER), 403, 1003
    )


def test_monitor_readonly_for_all_roles(client, monkeypatch):
    """温湿度/实时看板/告警列表对三角色只读开放。"""
    monkeypatch.setattr(
        "service.env_service.query_env_data",
        lambda *a, **k: {"list": [], "total": 0},
    )
    monkeypatch.setattr("service.env_service.dashboard_realtime", lambda *a, **k: {})
    monkeypatch.setattr("service.monitor_service.list_alarms", lambda *a, **k: [])
    monkeypatch.setattr("service.monitor_service.list_alarms_total", lambda *a, **k: 0)
    for role in ALL_ROLES:
        _allow(monkeypatch, role=role)
        for path in (
            "/api/env-data?batch_no=B1",
            "/api/dashboard/realtime?batch_no=B1",
            "/api/alarms",
        ):
            assert client.get(path, headers=_HEADER).status_code == 200


# ===================================================================
# 质检接口：提交（仅质检员）/ 查询（质检员+管理员）
# ===================================================================


def test_quality_submit_remark_required_maps_422_5001(client, monkeypatch):
    """有未处理告警且判合格缺备注 → 422 / 5001。"""
    _allow(monkeypatch, role=ROLE_INSPECTOR)
    monkeypatch.setattr(
        "service.quality_service.submit_quality_check",
        _raise(QualityRemarkRequiredError()),
    )
    response = client.post(
        "/api/quality-checks",
        json={"batch_no": "B1", "result": "pass"},
        headers=_HEADER,
    )
    _assert_error(response, 422, 5001)


def test_quality_submit_invalid_result_maps_400_5002(client, monkeypatch):
    """质检结论非法 → 400 / 5002。"""
    _allow(monkeypatch, role=ROLE_INSPECTOR)
    monkeypatch.setattr(
        "service.quality_service.submit_quality_check",
        _raise(InvalidQualityResultError()),
    )
    response = client.post(
        "/api/quality-checks",
        json={"batch_no": "B1", "result": "maybe"},
        headers=_HEADER,
    )
    _assert_error(response, 400, 5002)


def test_quality_submit_requires_inspector(client, monkeypatch):
    """质检提交声明质检员白名单。"""
    calls = _allow(monkeypatch, role=ROLE_INSPECTOR)
    monkeypatch.setattr(
        "service.quality_service.submit_quality_check", lambda *a, **k: {}
    )
    client.post("/api/quality-checks", json={}, headers=_HEADER)
    assert calls == [[ROLE_INSPECTOR]]


def test_quality_query_allows_inspector_and_admin(client, monkeypatch):
    """质检查询声明质检员+管理员白名单，操作员不可。"""
    calls = _allow(monkeypatch, role=ROLE_INSPECTOR)
    monkeypatch.setattr(
        "service.quality_service.list_quality_checks", lambda *a, **k: []
    )
    monkeypatch.setattr(
        "service.quality_service.list_quality_checks_total", lambda *a, **k: 0
    )
    client.get("/api/quality-checks", headers=_HEADER)
    assert calls == [[ROLE_INSPECTOR, ROLE_ADMIN]]

    _deny(monkeypatch)
    _assert_error(client.get("/api/quality-checks", headers=_HEADER), 403, 1003)


# ===================================================================
# 全局操作日志接口：仅管理员
# ===================================================================


def test_logs_require_admin_and_time_range_error(client, monkeypatch):
    """日志查询仅管理员，时间顺序错误 → 400 / 4002。"""
    calls = _allow(monkeypatch)
    monkeypatch.setattr("service.log_service.query_logs", _raise(TimeRangeError()))
    response = client.get(
        "/api/logs?start_time=2026-12-02&end_time=2026-12-01", headers=_HEADER
    )
    _assert_error(response, 400, 4002)
    assert calls == [[ROLE_ADMIN]]

    _deny(monkeypatch)
    _assert_error(client.get("/api/logs", headers=_HEADER), 403, 1003)


# ===================================================================
# 运输路线接口
# ===================================================================


def test_create_route_batch_not_found_maps_404_3005(client, monkeypatch):
    """新增路线批次不存在 → 404 / 3005。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr(
        "service.transport_service.create_route", _raise(BatchNotFoundError())
    )
    response = client.post("/api/routes", json={}, headers=_HEADER)
    _assert_error(response, 404, 3005)


def test_create_route_status_error_maps_422_3006(client, monkeypatch):
    """新增路线批次非转运中 → 422 / 3006。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr(
        "service.transport_service.create_route", _raise(BatchStatusError())
    )
    response = client.post("/api/routes", json={}, headers=_HEADER)
    _assert_error(response, 422, 3006)


def test_get_route_not_found_maps_404_3009(client, monkeypatch):
    """路线详情不存在 → 404 / 3009。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.transport_service.get_route", _raise(TransportRouteNotFoundError())
    )
    response = client.get("/api/routes/99", headers=_HEADER)
    _assert_error(response, 404, 3009)


def test_update_route_status_invalid_maps_400_3010(client, monkeypatch):
    """路线状态非法 → 400 / 3010。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr(
        "service.transport_service.update_status", _raise(RouteStatusError())
    )
    response = client.put(
        "/api/routes/1/status", json={"status": "bad"}, headers=_HEADER
    )
    _assert_error(response, 400, 3010)


def test_update_route_status_not_found_maps_404_3009(client, monkeypatch):
    """更新不存在路线状态 → 404 / 3009。"""
    _allow(monkeypatch, role=ROLE_OPERATOR)
    monkeypatch.setattr(
        "service.transport_service.update_status", _raise(TransportRouteNotFoundError())
    )
    response = client.put(
        "/api/routes/99/status", json={"status": "completed"}, headers=_HEADER
    )
    _assert_error(response, 404, 3009)


def test_route_write_forbidden_for_inspector(client, monkeypatch):
    """质检员不可新增路线/更新状态 → 403 / 1003。"""
    _deny(monkeypatch)
    _assert_error(client.post("/api/routes", json={}, headers=_HEADER), 403, 1003)
    _assert_error(
        client.put("/api/routes/1/status", json={}, headers=_HEADER), 403, 1003
    )


def test_route_readonly_for_all_roles(client, monkeypatch):
    """路线列表与详情对三角色只读开放。"""
    monkeypatch.setattr("service.transport_service.list_routes", lambda *a, **k: [])
    monkeypatch.setattr(
        "service.transport_service.list_routes_total", lambda *a, **k: 0
    )
    monkeypatch.setattr("service.transport_service.get_route", lambda *a, **k: {})
    for role in ALL_ROLES:
        _allow(monkeypatch, role=role)
        assert client.get("/api/routes", headers=_HEADER).status_code == 200
        assert client.get("/api/routes/1", headers=_HEADER).status_code == 200


# ===================================================================
# 站内通知接口：三角色均可访问，仅本人数据
# ===================================================================


def test_notification_single_read_not_found_maps_404_6001(client, monkeypatch):
    """单条标记非本人/不存在通知 → 404 / 6001。"""
    _allow(monkeypatch)
    from common.exception import NotificationNotFoundError

    monkeypatch.setattr(
        "service.notification_service.mark_read", _raise(NotificationNotFoundError())
    )
    response = client.put("/api/notifications/99/read", headers=_HEADER)
    _assert_error(response, 404, 6001)


def test_notification_batch_read_ids_boundary_maps_400_1001(client, monkeypatch):
    """批量已读 ids 为空/非法 → 400 / 1001。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.notification_service.mark_read_batch",
        _raise(ValidationError("通知 id 列表不能为空")),
    )
    response = client.put("/api/notifications/read", json={"ids": []}, headers=_HEADER)
    _assert_error(response, 400, 1001)


def test_notification_uses_token_user_id_not_query(client, monkeypatch):
    """通知接口以 token 中的 user_id 为准，忽略查询参数伪造。"""
    calls = _allow(monkeypatch, user_id=7)
    monkeypatch.setattr(
        "service.notification_service.unread_count",
        lambda user_id: calls.append(user_id) or 0,
    )
    response = client.get(
        "/api/notifications/unread-count?user_id=999", headers=_HEADER
    )
    assert response.status_code == 200
    assert 7 in calls
    assert 999 not in calls


# ===================================================================
# 品类阈值模板接口：仅管理员维护；批次阈值查询全角色只读
# ===================================================================


def test_create_template_duplicate_maps_409_3013(client, monkeypatch):
    """新增模板品类重复 → 409 / 3013。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.threshold_service.create_template",
        _raise(ThresholdTemplateExistsError()),
    )
    response = client.post("/api/threshold-templates", json={}, headers=_HEADER)
    _assert_error(response, 409, 3013)


def test_create_template_bad_threshold_maps_422_3003(client, monkeypatch):
    """新增模板阈值 L ≥ H → 422 / 3003。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.threshold_service.create_template", _raise(ThresholdConfigError())
    )
    response = client.post("/api/threshold-templates", json={}, headers=_HEADER)
    _assert_error(response, 422, 3003)


def test_get_template_not_found_maps_404_3012(client, monkeypatch):
    """模板详情不存在 → 404 / 3012。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.threshold_service.get_template",
        _raise(ThresholdTemplateNotFoundError()),
    )
    response = client.get("/api/threshold-templates/99", headers=_HEADER)
    _assert_error(response, 404, 3012)


def test_update_template_not_found_maps_404_3012(client, monkeypatch):
    """修改不存在模板 → 404 / 3012。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.threshold_service.update_template",
        _raise(ThresholdTemplateNotFoundError()),
    )
    response = client.put("/api/threshold-templates/99", json={}, headers=_HEADER)
    _assert_error(response, 404, 3012)


def test_template_write_forbidden_for_operator(client, monkeypatch):
    """操作员不可维护阈值模板 → 403 / 1003。"""
    _deny(monkeypatch)
    for method, path in (
        ("get", "/api/threshold-templates"),
        ("post", "/api/threshold-templates"),
        ("put", "/api/threshold-templates/1"),
    ):
        response = getattr(client, method)(
            path, json={} if method != "get" else None, headers=_HEADER
        )
        _assert_error(response, 403, 1003)


def test_batch_thresholds_config_error_maps_422_3003(client, monkeypatch):
    """批次阈值三级来源全缺失 → 422 / 3003。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.threshold_service.describe_batch_thresholds",
        _raise(ThresholdConfigError()),
    )
    response = client.get("/api/batches/B404/thresholds", headers=_HEADER)
    _assert_error(response, 422, 3003)


def test_batch_thresholds_readonly_for_all_roles(client, monkeypatch):
    """批次生效阈值查询对三角色只读开放。"""
    monkeypatch.setattr(
        "service.threshold_service.describe_batch_thresholds", lambda *a: {}
    )
    for role in ALL_ROLES:
        _allow(monkeypatch, role=role)
        assert (
            client.get("/api/batches/B1/thresholds", headers=_HEADER).status_code == 200
        )


# ===================================================================
# 设备台账接口：维护仅管理员，查询全角色只读
# ===================================================================


def test_create_equipment_duplicate_maps_409_7002(client, monkeypatch):
    """新增设备编号重复 → 409 / 7002。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.equipment_service.create_equipment", _raise(EquipmentExistsError())
    )
    response = client.post("/api/equipment", json={}, headers=_HEADER)
    _assert_error(response, 409, 7002)


def test_update_equipment_not_found_maps_404_7001(client, monkeypatch):
    """修改不存在设备 → 404 / 7001。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.equipment_service.update_equipment", _raise(EquipmentNotFoundError())
    )
    response = client.put("/api/equipment/99", json={}, headers=_HEADER)
    _assert_error(response, 404, 7001)


def test_get_equipment_not_found_maps_404_7001(client, monkeypatch):
    """设备详情不存在 → 404 / 7001。"""
    _allow(monkeypatch)
    monkeypatch.setattr("service.equipment_service.get_equipment", lambda *a: None)
    response = client.get("/api/equipment/99", headers=_HEADER)
    _assert_error(response, 404, 7001)


def test_equipment_write_forbidden_for_operator(client, monkeypatch):
    """操作员/质检员不可维护设备 → 403 / 1003。"""
    _deny(monkeypatch)
    _assert_error(client.post("/api/equipment", json={}, headers=_HEADER), 403, 1003)
    _assert_error(client.put("/api/equipment/1", json={}, headers=_HEADER), 403, 1003)


def test_calibration_due_days_ahead_boundary_fallback(client, monkeypatch):
    """校准到期 days_ahead 越界/非数字静默回退 30（边界）。"""
    _allow(monkeypatch)
    seen = []

    def fake_calibration(days_ahead):
        seen.append(days_ahead)
        return []

    monkeypatch.setattr("service.equipment_service.calibration_due", fake_calibration)
    for raw, expected in (("0", 30), ("366", 30), ("abc", 30), ("10", 10)):
        client.get("/api/equipment/calibration-due?days_ahead=" + raw, headers=_HEADER)
        assert seen[-1] == expected


def test_equipment_by_batch_boundary_empty(client, monkeypatch):
    """按批次反查设备：正常批次号透传，返回 batch_no + items。"""
    _allow(monkeypatch)
    monkeypatch.setattr("service.equipment_service.equipment_by_batch", lambda no: [])
    response = client.get("/api/equipment/by-batch/B1", headers=_HEADER)
    assert response.status_code == 200
    assert response.get_json()["data"]["batch_no"] == "B1"
    assert response.get_json()["data"]["items"] == []


def test_equipment_readonly_for_all_roles(client, monkeypatch):
    """设备查询接口（列表/详情/校准/质量/反查）对三角色只读开放。"""
    monkeypatch.setattr("service.equipment_service.list_equipment", lambda *a, **k: [])
    monkeypatch.setattr(
        "service.equipment_service.list_equipment_total", lambda *a, **k: 0
    )
    monkeypatch.setattr(
        "service.equipment_service.get_equipment", lambda *a: {"id": 1, "code": "E1"}
    )
    monkeypatch.setattr("service.equipment_service.calibration_due", lambda *a: [])
    monkeypatch.setattr("service.equipment_service.collection_quality", lambda *a: {})
    monkeypatch.setattr("service.equipment_service.equipment_by_batch", lambda *a: [])
    for role in ALL_ROLES:
        _allow(monkeypatch, role=role)
        for path in (
            "/api/equipment",
            "/api/equipment/1",
            "/api/equipment/calibration-due",
            "/api/equipment/quality",
            "/api/equipment/by-batch/B1",
        ):
            assert client.get(path, headers=_HEADER).status_code == 200


# ===================================================================
# 报表导出接口：管理员 + 操作员，质检员不可
# ===================================================================


def test_export_summary_range_too_wide_maps_400_3011(client, monkeypatch):
    """报表导出范围过大 → 400 / 3011。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.report_service.export_summary", _raise(ReportRangeTooWideError())
    )
    response = client.get("/api/reports/export", headers=_HEADER)
    _assert_error(response, 400, 3011)


def test_export_pdf_batch_not_found_maps_404_3005(client, monkeypatch):
    """质检报告 PDF 批次不存在 → 404 / 3005。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.report_service.export_quality_pdf", _raise(BatchNotFoundError())
    )
    response = client.get("/api/reports/quality/pdf?batch_no=B404", headers=_HEADER)
    _assert_error(response, 404, 3005)


def test_export_pdf_missing_batch_no_maps_400_1001(client, monkeypatch):
    """质检报告 PDF 缺批次编号（service 抛校验错）→ 400 / 1001。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.report_service.export_quality_pdf", _raise(ValidationError("批次编号不能为空"))
    )
    response = client.get("/api/reports/quality/pdf", headers=_HEADER)
    _assert_error(response, 400, 1001)


def test_export_forbidden_for_inspector(client, monkeypatch):
    """质检员导出（汇总与 PDF）被拒 → 403 / 1003。"""
    _deny(monkeypatch)
    _assert_error(client.get("/api/reports/export", headers=_HEADER), 403, 1003)
    _assert_error(
        client.get("/api/reports/quality/pdf?batch_no=B1", headers=_HEADER), 403, 1003
    )


# ===================================================================
# 元测试：确认 50 个 API 接口全部纳入集成测试视野
# ===================================================================


def test_all_50_api_endpoints_registered():
    """原有 50 个 /api 接口仍全部注册（授权新增接口后总数只增不减）。"""
    app = _build_app()
    api_rules = [
        rule for rule in app.url_map.iter_rules() if str(rule.rule).startswith("/api")
    ]
    # 一个 URL 可能对应多个方法，按 (rule, method) 计为独立接口。
    # 原 50 个接口保持不变，FR-16 通知增强新增 3 个接口（57～59），故用 >= 50。
    endpoint_methods = 0
    for rule in api_rules:
        endpoint_methods += len(rule.methods - {"HEAD", "OPTIONS"})
    assert endpoint_methods >= 50
    # 原有核心接口回归断言：仍在册
    paths = {str(rule.rule) for rule in api_rules}
    for path in (
        "/api/auth/login",
        "/api/batches",
        "/api/alarms",
        "/api/notifications",
    ):
        assert path in paths


def test_every_api_has_login_protection():
    """除公开入口外，每个 /api 接口都经 check_permission（抽样验证鉴权已挂载）。

    FR-24 新增发送验证码 / 验证码登录 / 忘记密码三个匿名公开入口，纳入白名单，
    其余全部接口的 401 断言不变。
    """
    public_api = {
        "/api/auth/login",
        "/api/auth/sms-code",
        "/api/auth/sms-login",
        "/api/auth/reset-password",
    }
    app = _build_app()
    protected = [
        rule
        for rule in app.url_map.iter_rules()
        if str(rule.rule).startswith("/api") and rule.rule not in public_api
    ]
    # 逐接口匿名访问：全部应被拦截为 401 / 1002
    client = app.test_client()
    import re

    for rule in protected:
        path = re.sub(r"<int:[^>]+>", "1", str(rule.rule))
        path = re.sub(r"<[^>]+>", "B1", path)
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            kwargs = {"headers": {}}
            if method in ("POST", "PUT"):
                kwargs["json"] = {}
            response = client.open(path, method=method, **kwargs)
            assert response.status_code == 401, "%s %s" % (method, path)
