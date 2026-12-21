"""报表导出接口测试：角色权限、CSV/PDF 响应头、参数透传与错误映射。"""

import pytest
from flask import Flask

from common.constants import ROLE_ADMIN, ROLE_OPERATOR
from common.exception import BatchNotFoundError, BusinessError, ForbiddenError
from route import report_bp
from service import report_service

_CSV_BODY = b"\xef\xbb\xbf" + "批次编号,品名\r\nB001,草莓\r\n".encode("utf-8")


@pytest.fixture
def client(monkeypatch):
    """构造仅注册报表蓝图的轻量应用，并挂载统一业务异常处理。"""
    app = Flask(__name__)
    app.register_blueprint(report_bp.report_bp)

    @app.errorhandler(BusinessError)
    def handle_business_error(error):
        return error.to_response(), error.http_status

    return app.test_client()


def _allow(monkeypatch, username="admin"):
    """放行权限校验，并记录调用时声明的允许角色。"""
    calls = []

    def fake_check(token, allow_roles):
        calls.append(list(allow_roles))
        return {"username": username, "role": ROLE_ADMIN}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    return calls


def test_export_returns_csv_stream(client, monkeypatch):
    """管理员导出：返回 CSV 流，带下载文件名且禁用缓存。"""
    calls = _allow(monkeypatch)
    captured = {}

    def fake_export(filters, operator, ip):
        captured["filters"] = dict(filters)
        captured["operator"] = operator
        return _CSV_BODY, "cold_chain_report_20261209_120000.csv"

    monkeypatch.setattr(report_service, "export_summary", fake_export)

    response = client.get("/api/reports/export?batch_no=B001&start_time=2026-12-01")

    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/csv")
    assert (
        response.headers["Content-Disposition"]
        == 'attachment; filename="cold_chain_report_20261209_120000.csv"'
    )
    assert response.headers["Cache-Control"] == "no-store"
    assert response.data == _CSV_BODY
    # 允许角色为管理员与仓库操作员
    assert calls == [[ROLE_ADMIN, ROLE_OPERATOR]]
    assert captured["filters"]["batch_no"] == "B001"
    assert captured["operator"] == "admin"


def test_export_forbidden_for_inspector(client, monkeypatch):
    """质检员导出被拒：1003 / 403。"""

    def deny(token, allow_roles):
        raise ForbiddenError()

    monkeypatch.setattr("service.auth_service.check_permission", deny)

    response = client.get("/api/reports/export?batch_no=B001")

    assert response.status_code == 403
    assert response.get_json()["code"] == 1003


def test_export_batch_not_found(client, monkeypatch):
    """批次不存在时按统一映射返回 404 / 3005。"""
    _allow(monkeypatch)

    def raise_not_found(filters, operator, ip):
        raise BatchNotFoundError()

    monkeypatch.setattr(report_service, "export_summary", raise_not_found)

    response = client.get("/api/reports/export?batch_no=B404")

    assert response.status_code == 404
    assert response.get_json()["code"] == 3005


_PDF_BODY = b"%PDF-1.3\n%test pdf body\n%%EOF"


def test_export_pdf_returns_pdf_stream(client, monkeypatch):
    """管理员导出质检报告 PDF：返回 application/pdf 流，带文件名且禁用缓存。"""
    calls = _allow(monkeypatch)
    captured = {}

    def fake_pdf(filters, operator, ip):
        captured["filters"] = dict(filters)
        captured["operator"] = operator
        return _PDF_BODY, "quality_report_B001_20261216_120000.pdf"

    monkeypatch.setattr(report_service, "export_quality_pdf", fake_pdf)

    response = client.get("/api/reports/quality/pdf?batch_no=B001")

    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("application/pdf")
    assert (
        response.headers["Content-Disposition"]
        == 'attachment; filename="quality_report_B001_20261216_120000.pdf"'
    )
    assert response.headers["Cache-Control"] == "no-store"
    assert response.data == _PDF_BODY
    assert calls == [[ROLE_ADMIN, ROLE_OPERATOR]]
    assert captured["filters"]["batch_no"] == "B001"
    assert captured["operator"] == "admin"


def test_export_pdf_forbidden_for_inspector(client, monkeypatch):
    """质检员导出质检报告 PDF 被拒：1003 / 403。"""

    def deny(token, allow_roles):
        raise ForbiddenError()

    monkeypatch.setattr("service.auth_service.check_permission", deny)

    response = client.get("/api/reports/quality/pdf?batch_no=B001")

    assert response.status_code == 403
    assert response.get_json()["code"] == 1003


def test_export_pdf_batch_not_found(client, monkeypatch):
    """质检报告 PDF 导出批次不存在 → 404 / 3005。"""
    _allow(monkeypatch)

    def raise_not_found(filters, operator, ip):
        raise BatchNotFoundError()

    monkeypatch.setattr(report_service, "export_quality_pdf", raise_not_found)

    response = client.get("/api/reports/quality/pdf?batch_no=B404")

    assert response.status_code == 404
    assert response.get_json()["code"] == 3005
