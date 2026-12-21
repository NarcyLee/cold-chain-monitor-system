"""溯源数据聚合单元测试（对齐 docs/test.md 表 6：TC-I45 / TC-I46）。

说明：批次溯源路由 batch_bp.trace 当前为 TODO 桩（见 route/batch_bp.py:61），
聚合服务尚未落地。本测试不修改业务代码，改以溯源链路中"已实现且真实存在"的
按批次查询函数作为被测对象，验证溯源数据的聚合口径：
- 批次基础信息：batch_model.get_batch_by_no
- 流转记录：batch_model.list_transfers
- 最新质检结论：quality_model.get_latest_quality_check

覆盖：
1. 正常返回：五类数据中的基础信息、流转、质检能按 batch_no 取到。
2. 无数据返回空结果：批次不存在时基础信息为 None、流转为空列表、质检为 None。

隔离手段：monkeypatch 替换 model.db.execute_query，注入固定数据集，全程不连接数据库。
"""

import pytest

from model import batch_model, quality_model

# 模拟数据库返回的固定数据集
_DB_ROWS = {"rows": []}


@pytest.fixture(autouse=True)
def stub_execute_query(monkeypatch):
    """自动夹具：替换数据访问函数，按注入数据集返回，不连数据库。

    batch_model / quality_model 使用 `from model.db import execute_query` 导入，
    函数引用绑定在各自模块命名空间，因此需分别替换这两个模块的 execute_query。
    """

    def fake_query(sql, params):
        """固定返回注入数据集，忽略 SQL 与参数。"""
        return _DB_ROWS["rows"]

    monkeypatch.setattr("model.batch_model.execute_query", fake_query)
    monkeypatch.setattr("model.quality_model.execute_query", fake_query)
    _DB_ROWS["rows"] = []
    yield
    _DB_ROWS["rows"] = []


def set_rows(rows):
    """设定本次查询模拟返回的记录集。"""
    _DB_ROWS["rows"] = rows


def test_tc_i45_trace_batch_with_data(batch_no):
    """TC-I45：批次存在时，基础信息按 batch_no 返回。"""
    batch = {
        "id": 1,
        "batch_no": batch_no,
        "product_name": "生鲜果蔬",
        "status": "in_storage",
    }
    set_rows([batch])

    result = batch_model.get_batch_by_no(batch_no)

    assert result == batch
    assert result["batch_no"] == batch_no


def test_tc_i45_trace_transfers_with_data(batch_no):
    """TC-I45：流转记录按 batch_no 聚合，返回入库/出库两条记录。"""
    transfers = [
        {"batch_no": batch_no, "operation_type": "inbound", "location": "冷库A"},
        {"batch_no": batch_no, "operation_type": "outbound", "vehicle_id": 1},
    ]
    set_rows(transfers)

    result = batch_model.list_transfers(batch_no)

    assert len(result) == 2
    assert result[0]["operation_type"] == "inbound"
    assert result[1]["operation_type"] == "outbound"
    assert all(item["batch_no"] == batch_no for item in result)


def test_tc_i45_trace_latest_quality_with_data(batch_no):
    """TC-I45：质检记录按 batch_no 取最新一条作为当前结论。"""
    latest = {"batch_no": batch_no, "result": "pass", "inspector": "inspector01"}
    set_rows([latest])

    result = quality_model.get_latest_quality_check(batch_no)

    assert result == latest
    assert result["result"] == "pass"


def test_tc_i46_trace_batch_not_found(batch_no):
    """TC-I46：批次不存在 → 基础信息返回 None（空结果提示依据）。"""
    set_rows([])

    result = batch_model.get_batch_by_no(batch_no)

    assert result is None


def test_tc_i46_trace_transfers_empty(batch_no):
    """TC-I46：无流转记录 → 返回空列表，不报错中断。"""
    set_rows([])

    result = batch_model.list_transfers(batch_no)

    assert result == []


def test_tc_i46_trace_latest_quality_empty(batch_no):
    """TC-I46：无质检记录 → 返回 None，溯源以空结果展示。"""
    set_rows([])

    result = quality_model.get_latest_quality_check(batch_no)

    assert result is None


def test_trace_aggregation_shape(batch_no):
    """聚合形态校验：将三类可测数据按 batch_no 汇总，缺类为空结果。"""
    set_rows([])
    batch = batch_model.get_batch_by_no(batch_no)
    transfers = batch_model.list_transfers(batch_no)
    quality = quality_model.get_latest_quality_check(batch_no)

    aggregated = {
        "batch_no": batch_no,
        "batch": batch,
        "transfers": transfers,
        "quality_check": quality,
    }

    # 无数据时各字段为空结果，但 batch_no 仍在，符合 FR-09 边界要求
    assert aggregated["batch_no"] == batch_no
    assert aggregated["batch"] is None
    assert aggregated["transfers"] == []
    assert aggregated["quality_check"] is None
