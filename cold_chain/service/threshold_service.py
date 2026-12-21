"""阈值服务：品类模板维护 + 批次阈值三级优先级解析。

三级优先级（逐字段判定，高优先级非空即覆盖低优先级）：
    1) 批次覆盖字段 override_*（最高，仅新建批次时可写入）
    2) 品类阈值模板（按 template_id 或 category 命中）
    3) 档案兜底：仓储段冷库 / 转运段车辆（既有 archive_model 逻辑）

设计要点：
1. 阈值大小关系（L < H）统一复用 archive_service.validate_threshold_group，
   本模块不重复实现校验规则，符合"同一业务逻辑仅保留一种实现"；
2. 解析结果保留 monitor_service 需要的四个键（temp_upper/temp_lower/
   humidity_upper/humidity_lower），另加 threshold_source 标注每个字段来源，
   便于溯源与前端展示"当前生效阈值来自哪一级"；
3. 任何字段在三级中都为空时无法判定，抛 3003（阈值配置缺失/非法）。
"""

from common.exception import (
    ThresholdConfigError,
    ThresholdTemplateExistsError,
    ThresholdTemplateNotFoundError,
)
from dto.threshold_dto import BatchThresholdDTO, ThresholdTemplateDTO
from model import archive_model, batch_model, threshold_template_model
from service import archive_service
from service.log_service import write_log

# 解析结果标准键 -> 说明，供逐字段合并与来源标注
_PROFILE_FIELDS = (
    "temp_upper",
    "temp_lower",
    "humidity_upper",
    "humidity_lower",
)

# 标准键 -> 模板表字段名（模板与档案字段命名不同，需显式映射）
_PROFILE_TO_TEMPLATE = {
    "temp_upper": "alarm_upper",
    "temp_lower": "hysteresis_lower",
    "humidity_upper": "humidity_upper",
    "humidity_lower": "humidity_lower",
}

# 标准键 -> 批次覆盖字段名
_PROFILE_TO_OVERRIDE = {
    "temp_upper": "override_temp_upper",
    "temp_lower": "override_temp_lower",
    "humidity_upper": "override_humidity_upper",
    "humidity_lower": "override_humidity_lower",
}

# 来源取值，供前端展示
SOURCE_BATCH_OVERRIDE = "batch_override"
SOURCE_TEMPLATE = "template"
SOURCE_ARCHIVE = "archive"


# ---------------- 品类阈值模板维护 ----------------


def _check_category_unique(category, exclude_id=None):
    """品类唯一校验：命中的模板主键不是排除值时抛 3013。"""
    existing = threshold_template_model.get_template_by_category(category)
    if existing and existing["id"] != exclude_id:
        raise ThresholdTemplateExistsError()


def create_template(data, operator):
    """新增品类模板：DTO 校验 → 阈值关系校验 → 品类判重 → 写库。"""
    values = ThresholdTemplateDTO.from_dict(data).values
    archive_service.validate_all_thresholds(values)
    _check_category_unique(values["category"])
    values["created_by"] = operator
    threshold_template_model.insert_template(values)
    write_log(operator, "create_threshold_template", values["category"], "")
    return values


def update_template(template_id, fields, operator):
    """修改品类模板：改阈值须满足大小关系，改品类须唯一。"""
    current = threshold_template_model.get_template_by_id(template_id)
    if not current:
        raise ThresholdTemplateNotFoundError()
    threshold_keys = (
        "alarm_upper",
        "hysteresis_lower",
        "humidity_upper",
        "humidity_lower",
    )
    if any(key in fields for key in threshold_keys):
        archive_service.validate_all_thresholds(fields)
    if "category" in fields and fields["category"] != current["category"]:
        _check_category_unique(fields["category"], exclude_id=template_id)
    threshold_template_model.update_template(template_id, fields)
    write_log(operator, "update_threshold_template", f"id={template_id}", "")
    return fields


def list_templates(page, page_size):
    """分页查询品类模板。"""
    return threshold_template_model.list_templates(page, page_size)


def list_templates_total():
    """品类模板总数，供分页控件使用。"""
    return threshold_template_model.list_templates_total()


def get_template(template_id):
    """模板详情；不存在抛 3012。"""
    template = threshold_template_model.get_template_by_id(template_id)
    if not template:
        raise ThresholdTemplateNotFoundError()
    return template


# ---------------- 批次阈值三级解析 ----------------


def resolve_template_for_batch(batch):
    """按批次信息解析命中的品类模板：template_id 优先，其次 category。"""
    template_id = batch.get("template_id")
    if template_id:
        template = threshold_template_model.get_template_by_id(template_id)
        if template:
            return template
    category = batch.get("category")
    if category:
        return threshold_template_model.get_template_by_category(category)
    return None


def _merge_thresholds(archive, template, batch):
    """逐字段按三级优先级合并，返回带来源标注的 profile。

    ``archive`` 可能为 None（批次尚未入库），此时该级字段视为缺失。
    ``batch`` 可能为 None（溯源历史数据无覆盖信息），此时跳过覆盖级。
    最终对每个字段执行高低阈值关系校验，保证混合来源下仍然满足 L < H。
    """
    archive = archive or {}
    batch = batch or {}
    template = template or {}

    resolved = {}
    source = {}
    for field in _PROFILE_FIELDS:
        override_value = batch.get(_PROFILE_TO_OVERRIDE[field])
        template_value = template.get(_PROFILE_TO_TEMPLATE[field])
        archive_value = archive.get(field)

        if override_value is not None:
            resolved[field] = override_value
            source[field] = SOURCE_BATCH_OVERRIDE
        elif template_value is not None:
            resolved[field] = template_value
            source[field] = SOURCE_TEMPLATE
        elif archive_value is not None:
            resolved[field] = archive_value
            source[field] = SOURCE_ARCHIVE
        else:
            # 三级均无该阈值，无法判定（配置缺失归 3003，与阈值非法同类）
            raise ThresholdConfigError(f"批次阈值无法解析：{field} 三级来源均缺失")

    # 混合来源下再次校验大小关系，复用统一校验器
    archive_service.validate_threshold_group(
        resolved["temp_upper"], resolved["temp_lower"], "温度"
    )
    archive_service.validate_threshold_group(
        resolved["humidity_upper"], resolved["humidity_lower"], "湿度"
    )

    resolved["threshold_source"] = source
    return resolved


def resolve_thresholds(batch_no):
    """按【批次覆盖 → 品类模板 → 档案兜底】解析批次生效阈值。

    档案兜底沿用 archive_model.get_archive_profile（仓储冷库 / 转运车辆），
    保持既有判定语义；本函数在批次维度叠加模板与覆盖两级。
    """
    archive = archive_model.get_archive_profile(batch_no)
    batch = batch_model.get_batch_by_no(batch_no)
    template = resolve_template_for_batch(batch) if batch else None
    return _merge_thresholds(archive, template, batch)


def describe_batch_thresholds(batch_no):
    """供溯源/前端展示：返回批次生效阈值及来源，不触发判定。"""
    return resolve_thresholds(batch_no)


def parse_batch_threshold(data):
    """新建批次时解析可选阈值信息（DTO 校验），供 batch_service 复用。"""
    return BatchThresholdDTO.from_dict(data).values
