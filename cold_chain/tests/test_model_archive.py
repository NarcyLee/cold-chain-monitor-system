"""档案 DAO 单元测试：分页筛选、动态 SET 与阈值来源分段读取。"""

import pytest

from common.constants import BATCH_STATUS_IN_TRANSIT, TRANSFER_OUTBOUND
from model import archive_model

_CALLS = []


@pytest.fixture(autouse=True)
def stub_db(monkeypatch):
    """替换数据访问函数，记录 SQL 与参数。"""
    _CALLS.clear()

    def fake_query(sql, params=()):
        _CALLS.append(("query", sql, params))
        if "t_batch" in sql and "status" in sql:
            return [{"status": BATCH_STATUS_IN_TRANSIT}]
        if "JOIN t_vehicle" in sql:
            return [{"temp_upper": 8.0, "temp_lower": 6.0}]
        return []

    def fake_update(sql, params=()):
        _CALLS.append(("update", sql, params))
        return 1

    monkeypatch.setattr(archive_model, "execute_query", fake_query)
    monkeypatch.setattr(archive_model, "execute_update", fake_update)


def test_list_cold_storages_pagination():
    """冷库按编号模糊筛选并分页。"""
    archive_model.list_cold_storages({"code": "CS"}, 2, 5)
    _kind, sql, params = _CALLS[-1]
    assert "code LIKE %s" in sql
    assert "LIMIT %s OFFSET %s" in sql
    assert params[-2:] == (5, 5)


def test_list_vehicles_pagination():
    """车辆按车牌模糊筛选并分页。"""
    archive_model.list_vehicles({"plate_no": "沪A"}, 1, 10)
    _kind, sql, params = _CALLS[-1]
    assert "plate_no LIKE %s" in sql
    assert params[-2:] == (10, 0)


def test_update_vehicle_whitelist():
    """车辆动态 SET 仅白名单字段。"""
    archive_model.update_vehicle(3, {"carrier": "顺丰", "id": 99})
    _kind, sql, params = _CALLS[-1]
    assert sql == "UPDATE t_vehicle SET carrier = %s WHERE id = %s"
    assert params == ("顺丰", 3)


def test_update_cold_storage_empty_fields():
    """无合法字段时不执行写库。"""
    assert archive_model.update_cold_storage(1, {"id": 99, "evil": "x"}) == 0
    assert _CALLS == []


def test_archive_profile_transit_uses_vehicle():
    """转运中批次从车辆档案读取阈值。"""
    profile = archive_model.get_archive_profile("B1")
    assert profile["temp_upper"] == 8.0
    sqls = [call[1] for call in _CALLS]
    assert any("JOIN t_vehicle" in sql for sql in sqls)
    assert any(TRANSFER_OUTBOUND in call[2] for call in _CALLS if call[0] == "query")
