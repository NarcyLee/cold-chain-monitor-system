"""质检提交服务单元测试：结论取值校验、备注强制与成功存档。

monkeypatch 替换未处理告警查询、质检写入与日志，不连数据库。
"""

import pytest

from common.constants import RESULT_PASS
from common.exception import InvalidQualityResultError, QualityRemarkRequiredError
from service import quality_service

_STATE = {"pending": False}
_INSERTED = []


@pytest.fixture(autouse=True)
def stub_models(monkeypatch):
    """替换告警查询、质检写入与日志写入。"""
    _STATE["pending"] = False
    _INSERTED.clear()

    monkeypatch.setattr(
        "model.alert_model.has_pending_alarm", lambda no: _STATE["pending"]
    )
    monkeypatch.setattr(
        "model.quality_model.insert_quality_check",
        lambda data: _INSERTED.append(data) or 1,
    )
    monkeypatch.setattr(quality_service, "write_log", lambda *args, **kwargs: None)


def test_submit_pass_without_pending():
    """无未处理告警、合格无备注 → 允许存档。"""
    quality_service.submit_quality_check(
        {"batch_no": "B001", "result": RESULT_PASS}, "inspector01"
    )
    assert len(_INSERTED) == 1
    assert _INSERTED[0]["result"] == RESULT_PASS


def test_submit_bad_result():
    """结论取值非法 → 5002，不写库。"""
    with pytest.raises(InvalidQualityResultError) as exc:
        quality_service.submit_quality_check(
            {"batch_no": "B001", "result": "x"}, "inspector01"
        )
    assert exc.value.code == 5002
    assert _INSERTED == []


def test_submit_pending_pass_without_remark():
    """有未处理告警 + 合格 + 无备注 → 5001，不写库。"""
    _STATE["pending"] = True
    with pytest.raises(QualityRemarkRequiredError) as exc:
        quality_service.submit_quality_check(
            {"batch_no": "B001", "result": RESULT_PASS}, "inspector01"
        )
    assert exc.value.code == 5001
    assert _INSERTED == []


def test_submit_pending_pass_with_remark():
    """有未处理告警 + 合格 + 有备注 → 允许存档。"""
    _STATE["pending"] = True
    quality_service.submit_quality_check(
        {"batch_no": "B001", "result": RESULT_PASS, "remark": "已复核"}, "inspector01"
    )
    assert len(_INSERTED) == 1
    assert _INSERTED[0]["remark"] == "已复核"
