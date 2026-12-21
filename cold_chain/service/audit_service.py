"""操作日志审计服务：日志统计概览、分组分布与异常行为检测（只读）。

设计要点：
1. 仅做只读聚合与规则判定，不写入、不删除、不修改 t_operation_log；
2. 复用 audit_model 的参数化聚合查询，口径归一化（小时补零、空数据归零）在此完成；
3. 异常检测为用户行为审计规则，阈值以模块常量表达，不散落在 SQL 中：
   - 高频登录失败（高危）：同一操作人 login_failed 次数达到阈值；
   - 越权访问尝试（中危）：同一操作人存在 forbidden_access 记录；
   - 敏感权限操作（中危）：重置密码、新增/修改账号等敏感操作汇总；
   - 非工作时段操作（低危）：0:00~5:59 时段的操作记录汇总；
4. 审计结果仅含操作人账号等既有日志字段，不返回来源 IP（日志检索接口已做脱敏）。
"""

from model import audit_model

# 高频登录失败阈值：同一操作人在时间范围内 login_failed 次数达到该值即触发告警
_BRUTE_FORCE_THRESHOLD = 3

# 敏感权限操作类型（只读归类，不改变这些操作本身的业务行为）
_SENSITIVE_TYPES = ("reset_password", "create_account", "update_account")

# 导出类操作类型（供概览统计）
_EXPORT_TYPES = ("export_report", "export_quality_pdf")

# 非工作时段区间（小时，含端点）
_NIGHT_START_HOUR = 0
_NIGHT_END_HOUR = 5

# 异常等级排序权重：高危在前、低危在后
_LEVEL_ORDER = {"high": 0, "medium": 1, "low": 2}


def overview(start_time=None, end_time=None):
    """审计概览：日志总数、独立操作人数、登录失败、越权访问、敏感操作、导出次数。"""
    total_logs = audit_model.count_logs(start_time, end_time)
    unique_operators = audit_model.count_distinct_operators(start_time, end_time)
    type_map = {
        row["operation_type"]: row["cnt"]
        for row in audit_model.count_by_type(start_time, end_time)
    }
    return {
        "total_logs": total_logs or 0,
        "unique_operators": unique_operators or 0,
        "login_failed": type_map.get("login_failed", 0),
        "forbidden_access": type_map.get("forbidden_access", 0),
        "sensitive_ops": sum(type_map.get(t, 0) for t in _SENSITIVE_TYPES),
        "export_ops": sum(type_map.get(t, 0) for t in _EXPORT_TYPES),
    }


def group(start_time=None, end_time=None, dimension=None):
    """分组统计：按操作类型/操作人/小时（补零）/日趋势返回 [{'维度键', 'count'}]。

    dimension 缺省时按 operation_type（操作类型分布）返回，与审计概览互补。
    """
    if dimension == "operator":
        rows = audit_model.count_by_operator(start_time, end_time)
        return [{"operator": row["operator"], "count": row["cnt"]} for row in rows]
    if dimension == "hour":
        raw = {
            int(row["hour"]): row["cnt"]
            for row in audit_model.count_by_hour(start_time, end_time)
        }
        return [{"hour": hour, "count": raw.get(hour, 0)} for hour in range(24)]
    if dimension == "day":
        rows = audit_model.count_by_day(start_time, end_time)
        return [{"day": row["day"], "count": row["cnt"]} for row in rows]
    rows = audit_model.count_by_type(start_time, end_time)
    return [
        {"operation_type": row["operation_type"], "count": row["cnt"]} for row in rows
    ]


def _sort_anomalies(items):
    """异常项按等级（high→medium→low）、次数降序、操作人字典序稳定排序。"""
    return sorted(
        items,
        key=lambda item: (
            _LEVEL_ORDER.get(item["level"], 9),
            -item["count"],
            item["operator"],
        ),
    )


def anomalies(start_time=None, end_time=None):
    """异常行为检测：返回 {total, items}，每项含类型/等级/操作人/次数/最近时间/说明。"""
    items = []

    brute_rows = audit_model.find_login_failed_by_operator(
        start_time, end_time, _BRUTE_FORCE_THRESHOLD
    )
    for row in brute_rows:
        items.append(
            {
                "anomaly_type": "brute_force",
                "label": "高频登录失败",
                "level": "high",
                "operator": row["operator"],
                "count": row["cnt"],
                "last_time": row["last_time"],
                "description": "登录失败 %d 次，疑似暴力尝试" % row["cnt"],
            }
        )

    forbidden_rows = audit_model.find_forbidden_by_operator(start_time, end_time)
    for row in forbidden_rows:
        items.append(
            {
                "anomaly_type": "forbidden_access",
                "label": "越权访问尝试",
                "level": "medium",
                "operator": row["operator"],
                "count": row["cnt"],
                "last_time": row["last_time"],
                "description": "越权访问 %d 次，疑似权限试探" % row["cnt"],
            }
        )

    sensitive_rows = audit_model.find_sensitive_ops_by_operator(
        start_time, end_time, _SENSITIVE_TYPES
    )
    for row in sensitive_rows:
        items.append(
            {
                "anomaly_type": "sensitive_ops",
                "label": "敏感权限操作",
                "level": "medium",
                "operator": row["operator"],
                "count": row["cnt"],
                "last_time": row["last_time"],
                "description": "账号/权限敏感操作 %d 次" % row["cnt"],
            }
        )

    night_rows = audit_model.find_night_ops_by_operator(
        start_time, end_time, _NIGHT_START_HOUR, _NIGHT_END_HOUR
    )
    for row in night_rows:
        items.append(
            {
                "anomaly_type": "night_ops",
                "label": "非工作时段操作",
                "level": "low",
                "operator": row["operator"],
                "count": row["cnt"],
                "last_time": row["last_time"],
                "description": "0:00-5:59 时段操作 %d 次" % row["cnt"],
            }
        )

    ordered = _sort_anomalies(items)
    return {"total": len(ordered), "items": ordered}
