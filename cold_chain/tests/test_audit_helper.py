"""审计辅助脚本单元测试：分类计数、越权统计、关键操作缺失与报告生成。"""

from scripts import audit_helper


def test_count_by_type():
    """按操作类型统计条数。"""
    logs = [
        {"operation_type": "login"},
        {"operation_type": "login"},
        {"operation_type": "forbidden_access"},
    ]
    assert audit_helper.count_by_type(logs) == {"login": 2, "forbidden_access": 1}


def test_count_forbidden_access():
    """越权日志单独计数。"""
    logs = [
        {"operation_type": "forbidden_access"},
        {"operation_type": "login"},
        {"operation_type": "forbidden_access"},
    ]
    assert audit_helper.count_forbidden_access(logs) == 2


def test_missing_required_operations():
    """缺失的关键操作被列出。"""
    logs = [{"operation_type": "login"}, {"operation_type": "inbound"}]
    missing = audit_helper.missing_required_operations(
        logs, required=("login", "inbound", "quality_check")
    )
    assert missing == ["quality_check"]


def test_build_report_complete():
    """关键操作全部留痕时 complete 为 True。"""
    logs = [{"operation_type": item} for item in audit_helper.REQUIRED_OPERATIONS]
    report = audit_helper.build_report(logs)
    assert report["total"] == 6
    assert report["complete"] is True
    assert report["missing_required"] == []


def test_build_report_incomplete():
    """关键操作缺失时 complete 为 False 并列出缺失项。"""
    report = audit_helper.build_report([{"operation_type": "login"}])
    assert report["complete"] is False
    assert "quality_check" in report["missing_required"]


def test_main_parses_args(monkeypatch):
    """命令行参数转发给 collect_logs。"""
    seen = {}

    def fake_collect(page_size):
        seen["page_size"] = page_size
        return [{"operation_type": item} for item in audit_helper.REQUIRED_OPERATIONS]

    monkeypatch.setattr(audit_helper, "collect_logs", fake_collect)
    report = audit_helper.main(["--page-size", "200"])
    assert seen["page_size"] == 200
    assert report["complete"] is True


def test_collect_logs_uses_model(monkeypatch):
    """日志读取调用 log_model.query_logs。"""
    monkeypatch.setattr(
        "model.log_model.query_logs", lambda filters, page, size: [{"id": 1}]
    )
    assert audit_helper.collect_logs(10) == [{"id": 1}]
