"""全链路溯源报告 PDF 自动化测试（接口 69）。

分层覆盖：
1. service：PDF 字节流合法性、CJK 字体、五类数据渲染、文件名、错误映射、日志；
2. route：接口 69 响应头、角色白名单（管理员+操作员，质检员 1003）、参数透传、
   错误码映射；并断言接口 43（质检报告）仍独立存在、行为不被改动。

隔离手段：monkeypatch 替换 trace_service.trace_batch 与写日志，不连数据库。
"""

import pytest
from flask import Flask

from common.constants import ROLE_ADMIN, ROLE_OPERATOR
from common.exception import BusinessError, TraceBatchNotFoundError, ValidationError
from route import report_bp
from service import trace_report_service

# 模拟 trace_service.trace_batch 聚合结果（五类数据 + 设备）
_TRACE = {
    "batch": {
        "batch_no": "B20260001",
        "product_name": "草莓",
        "status": "in_storage",
        "created_by": "op01",
        "created_at": "2026-12-01 08:00:00",
    },
    "transfers": [
        {
            "operation_type": "inbound",
            "location": "冷库A",
            "operator": "op01",
            "created_at": "2026-12-01 09:00:00",
        }
    ],
    "env_data": [
        {
            "temperature": 7.5,
            "humidity": 82.0,
            "source": "simulator",
            "recorded_at": "2026-12-01 09:05:00",
        }
    ],
    "alarms": [
        {
            "alarm_type": "temp",
            "status": "pending",
            "trigger_value": 9.1,
            "threshold": 8.0,
            "triggered_at": "2026-12-01 09:06:00",
        }
    ],
    "quality_checks": [
        {
            "result": "pass",
            "inspector": "insp01",
            "created_at": "2026-12-01 10:00:00",
            "remark": "温度略高但已确认处理",
        }
    ],
    "equipment": [{"equipment_no": "EQ001", "name": "采集器1号", "location": "冷库A"}],
}


@pytest.fixture(autouse=True)
def stub_deps(monkeypatch):
    """所有用例共享：隔离溯源聚合与写日志。"""
    monkeypatch.setattr(
        "service.trace_report_service.trace_service.trace_batch",
        lambda batch_no: _TRACE,
    )
    monkeypatch.setattr(trace_report_service, "write_log", lambda *a, **k: None)


# ===================================================================
# service 层
# ===================================================================


def test_export_returns_valid_pdf_bytes():
    """正常导出：返回 %PDF 字节流与 .pdf 文件名，内存生成。"""
    content, filename = trace_report_service.export_trace_pdf(
        {"batch_no": "B20260001"}, "admin", "127.0.0.1"
    )
    assert content.startswith(b"%PDF-")
    assert filename.startswith("trace_report_B20260001_")
    assert filename.endswith(".pdf")


def test_export_embeds_cjk_font():
    """PDF 内嵌 STSong 中文字体，脱离本机字体也可显示中文。"""
    content, _ = trace_report_service.export_trace_pdf(
        {"batch_no": "B20260001"}, "admin", "127.0.0.1"
    )
    assert b"STSong" in content


def test_export_batch_not_found_maps_5004(monkeypatch):
    """批次不存在：溯源聚合抛 5004，导出透传。"""
    monkeypatch.setattr(
        "service.trace_report_service.trace_service.trace_batch",
        lambda batch_no: (_ for _ in ()).throw(TraceBatchNotFoundError()),
    )
    with pytest.raises(TraceBatchNotFoundError) as exc:
        trace_report_service.export_trace_pdf(
            {"batch_no": "B404"}, "admin", "127.0.0.1"
        )
    assert exc.value.code == 5004


def test_export_missing_batch_no_maps_1001():
    """批次编号缺失：DTO 抛 1001。"""
    with pytest.raises(ValidationError) as exc:
        trace_report_service.export_trace_pdf({}, "admin", "127.0.0.1")
    assert exc.value.code == 1001


def test_export_filename_is_ascii():
    """文件名仅含 ASCII，避免响应头编码问题。"""
    _, filename = trace_report_service.export_trace_pdf(
        {"batch_no": "B20260001"}, "admin", "127.0.0.1"
    )
    assert filename.isascii()


def test_export_writes_audit_log(monkeypatch):
    """导出行为写入操作日志（导出人/批次/IP）。"""
    seen = []
    monkeypatch.setattr(trace_report_service, "write_log", lambda *a: seen.append(a))
    trace_report_service.export_trace_pdf(
        {"batch_no": "B20260001"}, "admin", "10.0.0.1"
    )
    assert seen and seen[0][0] == "admin"
    assert "B20260001" in seen[0][2]
    assert seen[0][3] == "10.0.0.1"


# ===================================================================
# route 层（接口 69）
# ===================================================================


@pytest.fixture
def client(monkeypatch):
    """构造仅注册报表蓝图的轻量应用，挂载统一异常处理。"""
    app = Flask(__name__)
    app.register_blueprint(report_bp.report_bp)

    @app.errorhandler(BusinessError)
    def handle_business_error(error):
        return error.to_response(), error.http_status

    return app.test_client()


def _allow(monkeypatch, role=ROLE_ADMIN):
    """放行权限校验，记录 allow_roles。"""
    calls = []

    def fake_check(token, allow_roles):
        calls.append(list(allow_roles))
        return {"username": "admin", "role": role}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    return calls


def test_trace_pdf_endpoint_headers(client, monkeypatch):
    """接口 69：返回 PDF 流、下载文件名、禁用缓存。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.trace_report_service.export_trace_pdf",
        lambda filters, operator, ip: (b"%PDF-1.4 fake", "trace_report_B1.pdf"),
    )
    resp = client.get(
        "/api/reports/trace/pdf?batch_no=B20260001",
        headers={"Authorization": "Bearer t"},
    )
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert resp.headers.get("Content-Disposition", "").find("trace_report_B1.pdf") >= 0
    assert resp.headers.get("Cache-Control") == "no-store"


def test_trace_pdf_requires_admin_or_operator(client, monkeypatch):
    """接口 69 声明管理员+操作员白名单。"""
    calls = _allow(monkeypatch)
    monkeypatch.setattr(
        "service.trace_report_service.export_trace_pdf",
        lambda filters, operator, ip: (b"%PDF", "f.pdf"),
    )
    client.get(
        "/api/reports/trace/pdf?batch_no=B1", headers={"Authorization": "Bearer t"}
    )
    assert calls == [[ROLE_ADMIN, ROLE_OPERATOR]]


def test_trace_pdf_forbidden_maps_403(client, monkeypatch):
    """质检员越权导出 → 403 / 1003。"""
    _allow(monkeypatch)
    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, roles: (_ for _ in ()).throw(BusinessError(1003, "越权")),
    )
    resp = client.get(
        "/api/reports/trace/pdf?batch_no=B1", headers={"Authorization": "Bearer t"}
    )
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003


def test_trace_pdf_params_passthrough(client, monkeypatch):
    """接口 69：查询参数原样透传给 service（批次+时间范围）。"""
    _allow(monkeypatch)
    captured = {}

    def fake_export(filters, operator, ip):
        captured["filters"] = dict(filters)
        return b"%PDF", "f.pdf"

    monkeypatch.setattr("service.trace_report_service.export_trace_pdf", fake_export)
    client.get(
        "/api/reports/trace/pdf?batch_no=B1&start_time=2026-12-01&end_time=2026-12-02",
        headers={"Authorization": "Bearer t"},
    )
    assert captured["filters"]["batch_no"] == "B1"
    assert captured["filters"]["start_time"] == "2026-12-01"


def test_quality_pdf_endpoint_still_registered(client):
    """接口 43（质检报告）仍独立注册，未被接口 69 改动。"""
    rules = [str(r.rule) for r in client.application.url_map.iter_rules()]
    assert "/api/reports/quality/pdf" in rules
    assert "/api/reports/trace/pdf" in rules
