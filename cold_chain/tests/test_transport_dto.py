"""运输路线 DTO 单元测试：必填、时间顺序与状态取值。"""

import pytest

from common.exception import RouteStatusError, ValidationError
from dto.transport_dto import RouteCreateDTO, RouteStatusDTO


def test_route_create_ok():
    """合法路线入参。"""
    dto = RouteCreateDTO.from_dict(
        {"batch_no": "B1", "origin": "上海", "destination": "杭州"}
    )
    assert dto.values["batch_no"] == "B1"
    assert dto.values["origin"] == "上海"


def test_route_create_missing_field():
    """缺批次编号 → 1001。"""
    with pytest.raises(ValidationError):
        RouteCreateDTO.from_dict({"origin": "上海", "destination": "杭州"})


def test_route_create_bad_time_order():
    """计划到达早于发车 → 1001。"""
    with pytest.raises(ValidationError):
        RouteCreateDTO.from_dict(
            {
                "batch_no": "B1",
                "origin": "上海",
                "destination": "杭州",
                "planned_departure": "2026-12-02T00:00:00",
                "planned_arrival": "2026-12-01T00:00:00",
            }
        )


def test_route_status_ok():
    """合法状态值。"""
    assert RouteStatusDTO.from_dict({"status": "in_progress"}).status == "in_progress"


def test_route_status_invalid():
    """非法状态值 → 3010。"""
    with pytest.raises(RouteStatusError) as exc:
        RouteStatusDTO.from_dict({"status": "unknown"})
    assert exc.value.code == 3010
