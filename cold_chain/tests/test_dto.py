"""请求 DTO 单元测试：验证字段解析、归一与校验错误码。

DTO 为纯函数级对象，不触数据库；合法用例断言归一结果，非法用例断言错误码
（默认 1001，结论非法 5002）。
"""

import pytest

from common.constants import RESULT_FAIL, RESULT_PASS
from common.exception import InvalidQualityResultError, ValidationError
from dto.alarm_dto import AlarmConfirmDTO
from dto.archive_dto import ColdStorageDTO, VehicleDTO
from dto.auth_dto import LoginDTO
from dto.batch_dto import BatchCreateDTO, BatchInboundDTO, BatchOutboundDTO
from dto.quality_dto import QualitySubmitDTO


def test_login_dto_ok():
    """合法登录入参：账号密码按原值解析。"""
    dto = LoginDTO.from_dict({"username": "admin", "password": "secret"})
    assert dto.username == "admin"
    assert dto.password == "secret"


@pytest.mark.parametrize("payload", [{}, {"username": "admin"}, {"password": "x"}])
def test_login_dto_missing_field(payload):
    """缺账号或密码 → 1001。"""
    with pytest.raises(ValidationError):
        LoginDTO.from_dict(payload)


def test_login_dto_bad_username():
    """账号格式非法（数字开头）→ 1001。"""
    with pytest.raises(ValidationError):
        LoginDTO.from_dict({"username": "1bad", "password": "x"})


def test_batch_create_ok():
    """合法批次入参。"""
    dto = BatchCreateDTO.from_dict({"batch_no": "B1", "product_name": "苹果"})
    assert dto.batch_no == "B1"
    assert dto.product_name == "苹果"


def test_batch_create_missing_no():
    """缺批次编号 → 1001。"""
    with pytest.raises(ValidationError):
        BatchCreateDTO.from_dict({"product_name": "苹果"})


def test_batch_inbound_location_optional():
    """入库位置可选：缺省为 None，提供则去空白。"""
    assert BatchInboundDTO.from_dict({}).location is None
    assert BatchInboundDTO.from_dict({"location": " 冷库A "}).location == "冷库A"


def test_batch_outbound_ok():
    """合法出库入参。"""
    dto = BatchOutboundDTO.from_dict({"vehicle_id": 3, "location": "上海"})
    assert dto.vehicle_id == 3
    assert dto.location == "上海"


@pytest.mark.parametrize("value", [0, -1, "x", None])
def test_batch_outbound_bad_vehicle(value):
    """绑定车辆非法 → 1001。"""
    with pytest.raises(ValidationError):
        BatchOutboundDTO.from_dict({"vehicle_id": value})


@pytest.mark.parametrize("result", [RESULT_PASS, RESULT_FAIL])
def test_quality_submit_ok(result):
    """合格/不合格均为合法结论；纯空白备注归一为 None。"""
    dto = QualitySubmitDTO.from_dict(
        {"batch_no": "B1", "result": result, "remark": "  "}
    )
    assert dto.result == result
    assert dto.remark is None


def test_quality_submit_bad_result():
    """非法结论 → 5002。"""
    with pytest.raises(InvalidQualityResultError) as exc:
        QualitySubmitDTO.from_dict({"batch_no": "B1", "result": "unknown"})
    assert exc.value.code == 5002


def test_quality_submit_missing_batch():
    """缺批次编号 → 1001。"""
    with pytest.raises(ValidationError):
        QualitySubmitDTO.from_dict({"result": RESULT_PASS})


def test_alarm_confirm_ok():
    """合法告警确认入参。"""
    dto = AlarmConfirmDTO.from_dict({"alarm_id": 5, "remark": "已处理"})
    assert dto.alarm_id == 5
    assert dto.remark == "已处理"


def test_alarm_confirm_bad_id():
    """告警编号非正整数 → 1001。"""
    with pytest.raises(ValidationError):
        AlarmConfirmDTO.from_dict({"alarm_id": 0})


_COLD_OK = {
    "code": "CS001",
    "name": "冷库1",
    "category": "生鲜",
    "alarm_upper": 8,
    "hysteresis_lower": 6,
    "humidity_upper": 85,
    "humidity_lower": 80,
    "remark": "",
}


def test_cold_storage_ok():
    """合法冷库入参：阈值归一为 float，空备注归一为 None。"""
    values = ColdStorageDTO.from_dict(_COLD_OK).values
    assert values["code"] == "CS001"
    assert values["alarm_upper"] == 8.0
    assert values["remark"] is None


def test_cold_storage_missing_threshold():
    """缺阈值字段 → 1001。"""
    payload = dict(_COLD_OK)
    payload.pop("alarm_upper")
    with pytest.raises(ValidationError):
        ColdStorageDTO.from_dict(payload)


def test_vehicle_ok():
    """合法车辆入参：阈值归一为 float。"""
    payload = {
        "plate_no": "沪A00001",
        "carrier": "顺丰",
        "vehicle_type": "冷藏车",
        "alarm_upper": 8,
        "hysteresis_lower": 6,
        "humidity_upper": 85,
        "humidity_lower": 80,
    }
    values = VehicleDTO.from_dict(payload).values
    assert values["plate_no"] == "沪A00001"
    assert values["humidity_lower"] == 80.0
