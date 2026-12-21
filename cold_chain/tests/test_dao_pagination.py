"""DAO 分页与动态更新单元测试：参数化 SQL 与字段白名单。

用 monkeypatch 替换各 model 模块的 execute_query/execute_update，记录 SQL 与参数。
"""

import pytest

from model import archive_model, batch_model, quality_model

_CALLS = []


@pytest.fixture(autouse=True)
def stub_db(monkeypatch):
    """替换数据库执行函数，不连数据库。"""
    _CALLS.clear()

    def fake_query(sql, params=()):
        _CALLS.append(("query", sql, params))
        return []

    def fake_update(sql, params=()):
        _CALLS.append(("update", sql, params))
        return 1

    for module in (batch_model, archive_model, quality_model):
        monkeypatch.setattr(module, "execute_query", fake_query)
        monkeypatch.setattr(module, "execute_update", fake_update)


def test_batch_list_pagination():
    """批次分页：状态筛选 + LIMIT/OFFSET 参数化。"""
    batch_model.list_batches({"status": "new"}, 3, 10)
    _kind, sql, params = _CALLS[-1]
    assert "WHERE status = %s" in sql
    assert "LIMIT %s OFFSET %s" in sql
    assert params[-2:] == (10, 20)


def test_batch_list_total():
    """批次总数用 COUNT 查询。"""
    batch_model.list_batches_total({"batch_no": "B"})
    _kind, sql, _params = _CALLS[-1]
    assert "COUNT(*)" in sql


def test_archive_paged_by_code():
    """冷库档案按编号模糊筛选并分页。"""
    archive_model.list_cold_storages({"code": "CS"}, 2, 5)
    _kind, sql, params = _CALLS[-1]
    assert "code LIKE %s" in sql
    assert params[-2:] == (5, 5)


def test_archive_dynamic_update_whitelist():
    """动态 SET 仅允许白名单字段，非法字段被忽略。"""
    archive_model.update_cold_storage(1, {"name": "x", "id": 99, "evil": "y"})
    _kind, sql, params = _CALLS[-1]
    assert sql == "UPDATE t_cold_storage SET name = %s WHERE id = %s"
    assert params == ("x", 1)


def test_quality_list_filters():
    """质检单按批次与结论筛选。"""
    quality_model.list_quality_checks({"batch_no": "B1", "result": "pass"}, 1, 20)
    _kind, sql, _params = _CALLS[-1]
    assert "batch_no = %s" in sql
    assert "result = %s" in sql


def test_quality_total():
    """质检单总数用 COUNT 查询。"""
    quality_model.list_quality_checks_total({})
    _kind, sql, _params = _CALLS[-1]
    assert "COUNT(*)" in sql
