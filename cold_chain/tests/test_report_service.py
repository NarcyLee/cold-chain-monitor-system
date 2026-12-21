"""报表服务测试：范围校验、五类数据聚合、CSV 结构与空结果处理。"""

import pytest

from common.exception import BatchNotFoundError, ReportRangeTooWideError
from service import report_service

_STATE = {
    "batch": None,
    "batches": [],
    "transfers": [],
    "env": [],
    "alarms": [],
    "quality": [],
}
_CALLS = {"transfers": [], "env": [], "alarms": [], "quality": [], "logs": []}


def _reset_state():
    """每个用例前清空桩数据与调用记录，避免相互污染。"""
    _STATE["batch"] = None
    _STATE["batches"] = []
    for key in ("transfers", "env", "alarms", "quality"):
        _STATE[key] = []
    for key in _CALLS:
        _CALLS[key].clear()


@pytest.fixture(autouse=True)
def stub_deps(monkeypatch):
    """替换数据访问与日志写入，测试不连接数据库。"""
    _reset_state()

    monkeypatch.setattr("model.batch_model.get_batch_by_no", lambda no: _STATE["batch"])
    monkeypatch.setattr(
        "model.batch_model.list_batches",
        lambda filters, page, page_size: _STATE["batches"],
    )
    monkeypatch.setattr(
        "model.batch_model.list_transfers",
        lambda batch_no, start=None, end=None: (
            _CALLS["transfers"].append((batch_no, start, end)) or _STATE["transfers"]
        ),
    )
    monkeypatch.setattr(
        "model.temp_model.query_env_data",
        lambda batch_no, start, end, page, page_size: (
            _CALLS["env"].append((batch_no, start, end, page, page_size))
            or _STATE["env"]
        ),
    )
    monkeypatch.setattr(
        "model.alert_model.list_alarms",
        lambda filters, page, page_size: (
            _CALLS["alarms"].append(dict(filters)) or _STATE["alarms"]
        ),
    )
    monkeypatch.setattr(
        "model.quality_model.list_quality_checks",
        lambda filters, page, page_size: (
            _CALLS["quality"].append(dict(filters)) or _STATE["quality"]
        ),
    )
    monkeypatch.setattr(
        report_service,
        "write_log",
        lambda *args: _CALLS["logs"].append(args),
    )


def _batch(batch_no="B001", status="in_storage"):
    """构造批次基础信息桩。"""
    return {
        "id": 1,
        "batch_no": batch_no,
        "product_name": "草莓",
        "status": status,
        "created_by": "operator01",
        "created_at": "2026-12-01 08:00:00",
    }


def _csv_text(content):
    """去掉 UTF-8 BOM 后解码，便于断言中文内容。"""
    assert content.startswith(b"\xef\xbb\xbf")
    return content.decode("utf-8-sig")


def test_batch_not_found():
    """指定批次不存在 → 3005，且不生成文件内容。"""
    with pytest.raises(BatchNotFoundError) as exc:
        report_service.export_summary({"batch_no": "B404"}, "admin", "127.0.0.1")
    assert exc.value.code == 3005


def test_scope_required_when_no_condition():
    """既无批次也无时间范围 → 3011。"""
    with pytest.raises(ReportRangeTooWideError):
        report_service.export_summary({}, "admin", "127.0.0.1")


def test_span_limit():
    """时间跨度超过 90 天 → 3011。"""
    with pytest.raises(ReportRangeTooWideError) as exc:
        report_service.export_summary(
            {"start_time": "2026-01-01", "end_time": "2026-06-01"},
            "admin",
            "127.0.0.1",
        )
    assert "跨度" in exc.value.message


def test_batch_count_limit():
    """未指定批次时批次数超过上限 → 3011。"""
    _STATE["batches"] = [_batch("B%03d" % i) for i in range(101)]
    with pytest.raises(ReportRangeTooWideError):
        report_service.export_summary(
            {"start_time": "2026-12-01", "end_time": "2026-12-02"},
            "admin",
            "127.0.0.1",
        )


def test_csv_contains_five_sections_and_values():
    """汇总 CSV 覆盖五类数据，并对状态、统计值做中文展示。"""
    _STATE["batch"] = _batch()
    _STATE["transfers"] = [
        {
            "batch_no": "B001",
            "operation_type": "inbound",
            "location": "1号冷库",
            "vehicle_id": None,
            "operator": "operator01",
            "created_at": "2026-12-01 08:05:00",
        }
    ]
    _STATE["env"] = [
        {"batch_no": "B001", "temperature": 5, "humidity": 80},
        {"batch_no": "B001", "temperature": 7, "humidity": 90},
    ]
    _STATE["alarms"] = [
        {
            "batch_no": "B001",
            "alarm_type": "temp",
            "trigger_value": 9.5,
            "threshold": 8,
            "status": "pending",
            "triggered_at": "2026-12-01 10:00:00",
            "confirmed_by": None,
            "confirmed_at": None,
        }
    ]
    _STATE["quality"] = [
        {
            "batch_no": "B001",
            "result": "pass",
            "remark": "复检合格",
            "inspector": "inspector01",
            "created_at": "2026-12-01 12:00:00",
        }
    ]

    content, filename = report_service.export_summary(
        {"batch_no": "B001"}, "admin", "127.0.0.1"
    )

    text = _csv_text(content)
    for title in ("【批次基础信息】", "【流转记录】", "【温湿度统计】", "【告警记录】", "【质检记录】"):
        assert title in text
    assert "草莓" in text
    assert "在库" in text
    assert "入库" in text
    assert "1号冷库" in text
    # 温湿度统计：2 个样本，最小 5.00，最大 7.00，平均 6.00
    assert "温度(℃),2,5.00,7.00,6.00" in text
    assert "湿度(%RH),2,80.00,90.00,85.00" in text
    assert "温度,9.50,8.00,未处理" in text
    assert "合格,复检合格,inspector01" in text
    assert filename.startswith("cold_chain_report_") and filename.endswith(".csv")


def test_empty_details_marked_and_logged():
    """明细缺失时写"（无记录）"，同时统计行保留 0 样本；导出写操作日志。"""
    _STATE["batch"] = _batch()

    content, _filename = report_service.export_summary(
        {"batch_no": "B001"}, "operator01", "10.0.0.8"
    )

    text = _csv_text(content)
    # 流转、告警、质检三段各写一行空结果说明
    assert text.count("（无记录）") == 3
    assert "温度(℃),0,-,-,-" in text
    assert _CALLS["logs"] == [
        (
            "operator01",
            "export_report",
            "batch=B001;start=-;end=-;batches=1",
            "10.0.0.8",
        )
    ]


def test_filters_passed_to_models():
    """批次与时间条件需原样下传，供各数据访问层按同一口径筛选。"""
    _STATE["batch"] = _batch()

    report_service.export_summary(
        {
            "batch_no": "B001",
            "start_time": "2026-12-01 00:00",
            "end_time": "2026-12-02",
        },
        "admin",
        "",
    )

    assert _CALLS["transfers"] == [
        ("B001", "2026-12-01 00:00:00", "2026-12-02 00:00:00")
    ]
    assert _CALLS["env"] == [
        ("B001", "2026-12-01 00:00:00", "2026-12-02 00:00:00", 1, 5000)
    ]
    assert _CALLS["alarms"] == [
        {
            "batch_no": "B001",
            "start_time": "2026-12-01 00:00:00",
            "end_time": "2026-12-02 00:00:00",
        }
    ]
    assert _CALLS["quality"][0]["batch_no"] == "B001"


def test_multiple_batches_without_batch_no():
    """未指定批次时按时间范围列出全部批次，逐批聚合。"""
    _STATE["batches"] = [_batch("B001"), _batch("B002")]
    _STATE["env"] = [{"batch_no": "B001", "temperature": 6, "humidity": 85}]

    content, _filename = report_service.export_summary(
        {"start_time": "2026-12-01", "end_time": "2026-12-02"},
        "admin",
        "",
    )

    text = _csv_text(content)
    assert "B001" in text and "B002" in text
    assert "批次数量,2" in text
