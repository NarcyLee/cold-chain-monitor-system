"""阈值服务单元测试：品类模板 CRUD 与批次阈值三级优先级解析。

覆盖：
1. 模板新增：合法、品类重复（3013）、阈值关系非法（3003）、缺字段（1001）。
2. 模板修改：阈值关系校验、改品类判重、模板不存在（3012）。
3. 三级解析：批次覆盖 > 品类模板 > 档案兜底（逐字段），来源标注正确。
4. 混合来源下最终阈值关系校验；全部缺失抛 3003。
5. 批次模板信息解析 DTO（可选字段缺省）。

全程 monkeypatch model 层与日志写入，不连数据库。断言按异常 code 与解析结果比对。
"""

import pytest

from common.exception import (
    ThresholdConfigError,
    ThresholdTemplateExistsError,
    ThresholdTemplateNotFoundError,
    ValidationError,
)
from service import threshold_service

# 标准 profile 字段
_FIELDS = ("temp_upper", "temp_lower", "humidity_upper", "humidity_lower")

_TEMPLATE_OK = {
    "category": "叶菜类",
    "alarm_upper": 8,
    "hysteresis_lower": 6,
    "humidity_upper": 85,
    "humidity_lower": 80,
    "remark": "基准模板",
}

_ARCHIVE_PROFILE = {
    "temp_upper": 10.0,
    "temp_lower": 7.0,
    "humidity_upper": 90.0,
    "humidity_lower": 85.0,
}


@pytest.fixture(autouse=True)
def stub_models(monkeypatch):
    """替换模板/批次/档案数据访问与日志写入，隔离数据库。"""
    state = {
        "by_category": None,
        "by_id": None,
        "batch": None,
        "archive": dict(_ARCHIVE_PROFILE),
        "inserted": [],
        "updated": [],
    }

    monkeypatch.setattr(
        "model.threshold_template_model.get_template_by_category",
        lambda category: state["by_category"],
    )
    monkeypatch.setattr(
        "model.threshold_template_model.get_template_by_id",
        lambda tid: state["by_id"],
    )
    monkeypatch.setattr(
        "model.threshold_template_model.insert_template",
        lambda data: state["inserted"].append(data) or 1,
    )
    monkeypatch.setattr(
        "model.threshold_template_model.update_template",
        lambda tid, fields: state["updated"].append((tid, fields)) or 1,
    )
    monkeypatch.setattr("model.batch_model.get_batch_by_no", lambda no: state["batch"])
    monkeypatch.setattr(
        "model.archive_model.get_archive_profile", lambda no: state["archive"]
    )
    monkeypatch.setattr(threshold_service, "write_log", lambda *args, **kwargs: None)
    return state


# ---------------- 模板 CRUD ----------------


def test_create_template_ok(stub_models):
    result = threshold_service.create_template(_TEMPLATE_OK, "admin")
    assert result["category"] == "叶菜类"
    assert len(stub_models["inserted"]) == 1
    assert stub_models["inserted"][0]["created_by"] == "admin"


def test_create_template_duplicate(stub_models):
    stub_models["by_category"] = {"id": 1, "category": "叶菜类"}
    with pytest.raises(ThresholdTemplateExistsError) as exc:
        threshold_service.create_template(_TEMPLATE_OK, "admin")
    assert exc.value.code == 3013
    assert stub_models["inserted"] == []


def test_create_template_bad_threshold(stub_models):
    payload = dict(_TEMPLATE_OK, alarm_upper=6, hysteresis_lower=8)
    with pytest.raises(ThresholdConfigError) as exc:
        threshold_service.create_template(payload, "admin")
    assert exc.value.code == 3003
    assert stub_models["inserted"] == []


def test_create_template_missing_field(stub_models):
    payload = dict(_TEMPLATE_OK)
    payload.pop("alarm_upper")
    with pytest.raises(ValidationError) as exc:
        threshold_service.create_template(payload, "admin")
    assert exc.value.code == 1001


def test_update_template_not_found(stub_models):
    with pytest.raises(ThresholdTemplateNotFoundError) as exc:
        threshold_service.update_template(99, {"remark": "x"}, "admin")
    assert exc.value.code == 3012


def test_update_template_bad_threshold(stub_models):
    stub_models["by_id"] = {"id": 1, "category": "叶菜类"}
    with pytest.raises(ThresholdConfigError):
        threshold_service.update_template(
            1, {"alarm_upper": 5, "hysteresis_lower": 7}, "admin"
        )
    assert stub_models["updated"] == []


# ---------------- 三级优先级解析 ----------------


def test_resolve_archive_fallback(stub_models):
    """无批次、无模板 → 档案兜底，来源均为 archive。"""
    result = threshold_service.resolve_thresholds("B1")
    for field in _FIELDS:
        assert result[field] == _ARCHIVE_PROFILE[field]
        assert result["threshold_source"][field] == threshold_service.SOURCE_ARCHIVE


def test_resolve_template_over_archive(stub_models):
    """批次命中品类模板 → 模板覆盖档案，来源为 template。"""
    template = {
        "id": 2,
        "category": "叶菜类",
        "alarm_upper": 8,
        "hysteresis_lower": 6,
        "humidity_upper": 85,
        "humidity_lower": 80,
    }
    stub_models["batch"] = {"batch_no": "B1", "category": "叶菜类", "template_id": None}
    stub_models["by_category"] = template
    result = threshold_service.resolve_thresholds("B1")
    assert result["temp_upper"] == 8
    assert result["humidity_lower"] == 80
    assert result["threshold_source"]["temp_upper"] == threshold_service.SOURCE_TEMPLATE


def test_resolve_batch_override_highest(stub_models):
    """批次覆盖为最高优先级，逐字段覆盖模板与档案。"""
    template = {
        "id": 2,
        "category": "叶菜类",
        "alarm_upper": 8,
        "hysteresis_lower": 6,
        "humidity_upper": 85,
        "humidity_lower": 80,
    }
    stub_models["batch"] = {
        "batch_no": "B1",
        "category": "叶菜类",
        "template_id": 2,
        "override_temp_upper": 7.5,  # 覆盖温度上限，其余走模板
        "override_temp_lower": None,
        "override_humidity_upper": None,
        "override_humidity_lower": None,
    }
    stub_models["by_id"] = template
    result = threshold_service.resolve_thresholds("B1")
    assert result["temp_upper"] == 7.5
    assert (
        result["threshold_source"]["temp_upper"]
        == threshold_service.SOURCE_BATCH_OVERRIDE
    )
    assert result["temp_lower"] == 6  # 模板
    assert result["threshold_source"]["temp_lower"] == threshold_service.SOURCE_TEMPLATE
    assert result["humidity_upper"] == 85  # 模板
    assert result["humidity_lower"] == 80  # 模板


def test_resolve_mixed_source_still_validates(stub_models):
    """混合来源但最终温度 L >= H → 3003。"""
    stub_models["batch"] = {
        "batch_no": "B1",
        "category": None,
        "template_id": None,
        "override_temp_upper": 5,  # 覆盖上限偏低
        "override_temp_lower": None,  # 下限走档案 7 → 5 < 7 非法
        "override_humidity_upper": None,
        "override_humidity_lower": None,
    }
    with pytest.raises(ThresholdConfigError) as exc:
        threshold_service.resolve_thresholds("B1")
    assert exc.value.code == 3003


def test_resolve_no_source_anywhere(stub_models):
    """三级均无阈值 → 3003。"""
    stub_models["archive"] = None
    with pytest.raises(ThresholdConfigError):
        threshold_service.resolve_thresholds("B1")


# ---------------- 批次阈值信息解析 ----------------


def test_parse_batch_threshold_defaults():
    values = threshold_service.parse_batch_threshold({})
    assert values["category"] is None
    assert values["template_id"] is None
    assert values["override_temp_upper"] is None


def test_parse_batch_threshold_values():
    values = threshold_service.parse_batch_threshold(
        {
            "category": "叶菜类",
            "template_id": 2,
            "override_temp_upper": 7.5,
        }
    )
    assert values["category"] == "叶菜类"
    assert values["template_id"] == 2
    assert values["override_temp_upper"] == 7.5
