"""温湿度服务：按批次与时间段查询、实时看板数据聚合。

字段与响应结构对齐 api.md 5.6；看板返回点数取自配置，不在代码中硬编码。
"""

from common.exception import BatchNotFoundError, TimeRangeError, ValidationError
from config.config import get_dashboard_config
from model import batch_model, temp_model


def query_env_data(batch_no, start_time, end_time, page, page_size):
    """按批次与时间段查询温湿度；批次不存在 3005，时间段非法 4002。"""
    if not batch_no:
        raise ValidationError("批次编号不能为空")
    if start_time and end_time and start_time > end_time:
        raise TimeRangeError("起始时间不能晚于结束时间")
    if not batch_model.get_batch_by_no(batch_no):
        raise BatchNotFoundError()

    rows = temp_model.query_env_data(batch_no, start_time, end_time, page, page_size)
    total = temp_model.query_env_data_total(batch_no, start_time, end_time)
    return {
        "list": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def dashboard_realtime(batch_no):
    """实时看板：最新值 + 最近 N 条序列（升序）+ 温湿度统计。"""
    limit = get_dashboard_config()["series_limit"]
    recent_rows = temp_model.get_recent_env(batch_no, limit)
    latest_row = temp_model.get_latest_env(batch_no)

    series = [
        {
            "time": row["recorded_at"],
            "temperature": row["temperature"],
            "humidity": row["humidity"],
        }
        for row in reversed(recent_rows)
    ]
    temperatures = [item["temperature"] for item in series]
    humidities = [item["humidity"] for item in series]
    statistics = {
        "temperature_max": max(temperatures) if temperatures else None,
        "temperature_min": min(temperatures) if temperatures else None,
        "humidity_max": max(humidities) if humidities else None,
        "humidity_min": min(humidities) if humidities else None,
    }
    latest = None
    if latest_row:
        latest = {
            "temperature": latest_row["temperature"],
            "humidity": latest_row["humidity"],
            "recorded_at": latest_row["recorded_at"],
        }
    return {
        "batch_no": batch_no,
        "latest": latest,
        "series": series,
        "statistics": statistics,
    }
