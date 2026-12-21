"""统计报表服务：跨批次聚合统计，提供概览、分组统计与趋势三类只读数据。

设计要点：
1. 与 report_service（单批次明细导出）定位不同：本模块面向经营看板，做跨批次
   的聚合统计，不产生 CSV/PDF，不写操作日志（纯查询）；
2. 复用 stat_model 的聚合查询，口径归一化（缺失补零、浮点保留两位）在此完成；
3. 不改动任何业务规则与数据表，统计用到的状态/结论取值均来自 constants 单一真源；
4. 全角色只读：统计口径不含敏感信息（无密码、无私有配置），三角色均可查看。
"""

from common.constants import (
    ALARM_TYPE_HUMIDITY,
    ALARM_TYPE_TEMP,
    BATCH_STATUS_IN_STORAGE,
    BATCH_STATUS_IN_TRANSIT,
    BATCH_STATUS_NEW,
    RESULT_FAIL,
    RESULT_PASS,
)
from model import stat_model

# 固定展示顺序，保证前端渲染稳定（缺失项补零）
_BATCH_STATUSES = (
    (BATCH_STATUS_NEW, "新建"),
    (BATCH_STATUS_IN_STORAGE, "在库"),
    (BATCH_STATUS_IN_TRANSIT, "转运中"),
)
_ALARM_TYPES = (
    (ALARM_TYPE_TEMP, "温度"),
    (ALARM_TYPE_HUMIDITY, "湿度"),
)
_QUALITY_RESULTS = (
    (RESULT_PASS, "合格"),
    (RESULT_FAIL, "不合格"),
)


def _round(value, digits=2):
    """浮点保留指定位数；None 归一为 0.0，便于前端展示。"""
    if value is None:
        return 0.0
    return round(float(value), digits)


def _count_map(rows, key_field, count_field="cnt"):
    """把 [{key, cnt}] 转为 {key: count}，方便补零。"""
    return {row[key_field]: row[count_field] for row in rows}


def overview(start_time=None, end_time=None):
    """经营概览：批次总数、告警总数、质检合格率、温湿度均值等核心指标。

    所有指标由现有表聚合，不落地、不写库；合格率按 pass/(pass+fail) 计算，
    无质检单时为 0。
    """
    status_map = _count_map(
        stat_model.count_batches_by_status(start_time, end_time), "status"
    )
    alarm_status_map = _count_map(
        stat_model.count_alarms_by_status(start_time, end_time), "status"
    )
    quality_map = _count_map(
        stat_model.count_quality_by_result(start_time, end_time), "result"
    )
    env = stat_model.avg_env_by_batch(start_time, end_time)

    batch_total = sum(status_map.values())
    alarm_total = sum(alarm_status_map.values())
    alarm_pending = alarm_status_map.get("pending", 0)
    quality_pass = quality_map.get(RESULT_PASS, 0)
    quality_fail = quality_map.get(RESULT_FAIL, 0)
    quality_total = quality_pass + quality_fail
    pass_rate = round(quality_pass * 100.0 / quality_total, 2) if quality_total else 0.0

    return {
        "batch_total": batch_total,
        "alarm_total": alarm_total,
        "alarm_pending": alarm_pending,
        "quality_total": quality_total,
        "quality_pass": quality_pass,
        "quality_fail": quality_fail,
        "pass_rate": pass_rate,
        "avg_temperature": _round(env.get("avg_temp")),
        "avg_humidity": _round(env.get("avg_humidity")),
        "max_temperature": _round(env.get("max_temp")),
        "min_temperature": _round(env.get("min_temp")),
        "env_samples": env.get("samples", 0) or 0,
    }


def batch_status(start_time=None, end_time=None):
    """批次状态分布：三态齐全（缺失补零），含总数。"""
    raw = _count_map(stat_model.count_batches_by_status(start_time, end_time), "status")
    items = [
        {"status": code, "label": label, "count": raw.get(code, 0)}
        for code, label in _BATCH_STATUSES
    ]
    return {"total": sum(item["count"] for item in items), "items": items}


def by_category(start_time=None, end_time=None):
    """按品类统计批次数量，返回 [{category, count}]（已按数量降序）。"""
    rows = stat_model.count_batches_by_category(start_time, end_time)
    return [{"category": row["category"], "count": row["cnt"]} for row in rows]


def by_cold_storage(start_time=None, end_time=None):
    """按入库冷库统计批次数量，返回 [{cold_storage, count}]。"""
    rows = stat_model.count_batches_by_cold_storage(start_time, end_time)
    return [{"cold_storage": row["cold_storage"], "count": row["cnt"]} for row in rows]


def alarm_distribution(start_time=None, end_time=None):
    """告警类型分布：温度/湿度齐全（缺失补零）。"""
    raw = _count_map(
        stat_model.count_alarms_by_type(start_time, end_time), "alarm_type"
    )
    return [
        {"alarm_type": code, "label": label, "count": raw.get(code, 0)}
        for code, label in _ALARM_TYPES
    ]


def quality_distribution(start_time=None, end_time=None):
    """质检结论分布：合格/不合格齐全（缺失补零）。"""
    raw = _count_map(stat_model.count_quality_by_result(start_time, end_time), "result")
    return [
        {"result": code, "label": label, "count": raw.get(code, 0)}
        for code, label in _QUALITY_RESULTS
    ]


def daily_trend(start_time=None, end_time=None):
    """批次新建日趋势，返回 [{day, count}]。"""
    rows = stat_model.count_daily_trend(start_time, end_time)
    return [{"day": row["day"], "count": row["cnt"]} for row in rows]
