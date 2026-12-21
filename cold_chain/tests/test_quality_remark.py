"""质检备注强制单元测试（对齐 docs/test.md 表 5：TC-U12～TC-U16，BR-02）。

BR-02 四种业务组合（表 7）：
1. 存在未处理告警 + 合格(pass) + 备注空   → 拒绝，5001
2. 存在未处理告警 + 合格(pass) + 备注非空 → 允许
3. 存在未处理告警 + 不合格(fail) + 备注空 → 允许（备注非强制）
4. 无未处理告警   + 合格/不合格 + 任意备注 → 允许

隔离手段：monkeypatch 替换 alert_model.has_pending_alarm，控制"是否有未处理告警"，
不连数据库。断言按错误码 5001 校验，不做布尔判断。
"""

import pytest

from common.constants import RESULT_FAIL, RESULT_PASS
from common.exception import HTTP_STATUS_MAP, QualityRemarkRequiredError
from service import quality_service

# 用可变容器控制 has_pending_alarm 的返回值
_pending = {"value": False}


@pytest.fixture(autouse=True)
def stub_pending_alarm(monkeypatch):
    """自动夹具：替换未处理告警查询，按 _pending 返回值模拟。"""
    _pending["value"] = False
    monkeypatch.setattr(
        "model.alert_model.has_pending_alarm", lambda batch_no: _pending["value"]
    )
    yield
    _pending["value"] = False


def set_pending(value):
    """设定当前批次是否存在未处理告警。"""
    _pending["value"] = value


def test_tc_u12_no_pending_pass_empty_remark_allowed(batch_no):
    """组合4：无未处理告警 + pass + 空备注 → 通过，备注非强制。"""
    set_pending(False)
    assert quality_service.validate_quality_remark(batch_no, RESULT_PASS, "") is True


def test_tc_u13_pending_pass_empty_remark_rejected(batch_no):
    """组合1：有未处理告警 + pass + 空备注 → 5001。"""
    set_pending(True)
    with pytest.raises(QualityRemarkRequiredError) as exc_info:
        quality_service.validate_quality_remark(batch_no, RESULT_PASS, "")
    assert exc_info.value.code == 5001
    assert exc_info.value.http_status == HTTP_STATUS_MAP[5001]


def test_tc_u13b_pending_pass_whitespace_remark_rejected(batch_no):
    """组合1 变体：备注仅空白字符同样视为空 → 5001。"""
    set_pending(True)
    with pytest.raises(QualityRemarkRequiredError) as exc_info:
        quality_service.validate_quality_remark(batch_no, RESULT_PASS, "   ")
    assert exc_info.value.code == 5001


def test_tc_u14_pending_pass_with_remark_allowed(batch_no):
    """组合2：有未处理告警 + pass + 备注非空 → 通过。"""
    set_pending(True)
    assert (
        quality_service.validate_quality_remark(batch_no, RESULT_PASS, "已复核温度告警")
        is True
    )


def test_tc_u15_pending_fail_empty_remark_allowed(batch_no):
    """组合3：有未处理告警 + fail + 空备注 → 通过，不合格备注非强制。"""
    set_pending(True)
    assert quality_service.validate_quality_remark(batch_no, RESULT_FAIL, "") is True


def test_no_pending_fail_empty_remark_allowed(batch_no):
    """组合4：无未处理告警 + fail + 空备注 → 通过。"""
    set_pending(False)
    assert quality_service.validate_quality_remark(batch_no, RESULT_FAIL, None) is True
