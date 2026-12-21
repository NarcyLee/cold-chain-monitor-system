"""运维校验脚本单元测试：配置、表结构、种子数据与报告汇总。"""

from scripts import verify_ops


def test_check_config_ok(monkeypatch):
    """配置校验通过时 ok=True。"""
    monkeypatch.setattr(verify_ops, "validate_config", lambda: True)
    result = verify_ops.check_config()
    assert result["ok"] is True


def test_check_config_failure(monkeypatch):
    """配置校验失败时 ok=False 并带原因。"""

    def fail():
        raise RuntimeError("missing secret")

    monkeypatch.setattr(verify_ops, "validate_config", fail)
    result = verify_ops.check_config()
    assert result["ok"] is False
    assert "missing secret" in result["message"]


def test_check_schema_complete(monkeypatch):
    """全部表存在时 ok=True。"""
    rows = [{"table_name": table} for table in verify_ops.EXPECTED_TABLES]
    monkeypatch.setattr(verify_ops, "execute_query", lambda sql: rows)
    result = verify_ops.check_schema()
    assert result["ok"] is True
    assert result["missing"] == []


def test_check_schema_missing(monkeypatch):
    """缺表时列出缺失项。"""
    rows = [{"table_name": "t_user"}]
    monkeypatch.setattr(verify_ops, "execute_query", lambda sql: rows)
    result = verify_ops.check_schema(expected=("t_user", "t_batch"))
    assert result["ok"] is False
    assert result["missing"] == ["t_batch"]


def test_check_seed_data_ok(monkeypatch):
    """三类种子数据均存在时 ok=True。"""
    monkeypatch.setattr(verify_ops, "execute_query", lambda sql: [{"n": 2}])
    result = verify_ops.check_seed_data()
    assert result["ok"] is True
    assert result["counts"]["users"] == 2


def test_check_seed_data_missing(monkeypatch):
    """种子数据为空时 ok=False。"""
    monkeypatch.setattr(verify_ops, "execute_query", lambda sql: [{"n": 0}])
    assert verify_ops.check_seed_data()["ok"] is False


def test_build_report_all_ok(monkeypatch):
    """三项全过则 all_ok 为 True。"""
    monkeypatch.setattr(
        verify_ops,
        "check_config",
        lambda: {"name": "config", "ok": True, "message": "ok"},
    )
    monkeypatch.setattr(
        verify_ops,
        "check_schema",
        lambda: {"name": "schema", "ok": True, "message": "ok"},
    )
    monkeypatch.setattr(
        verify_ops,
        "check_seed_data",
        lambda: {"name": "seed_data", "ok": True, "message": "ok"},
    )
    report = verify_ops.build_report()
    assert report["all_ok"] is True
    assert len(report["checks"]) == 3


def test_main_returns_report(monkeypatch):
    """命令行入口返回报告。"""
    monkeypatch.setattr(
        verify_ops,
        "build_report",
        lambda: {"checks": [], "all_ok": True},
    )
    assert verify_ops.main([])["all_ok"] is True
