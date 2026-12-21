"""JSON 日志格式器：把标准 logging.LogRecord 转为单行 JSON。

非侵入：作为 logging.Formatter 子类挂到根 logger 的 handler 上，现有所有
logging.info/exception 调用无需改动即输出结构化 JSON。

字段：
- time：ISO 8601 时间戳（UTC）
- level：日志级别名（INFO/WARNING/ERROR…）
- logger：记录器名称
- message：格式化后的消息
- request_id：请求追踪 ID（来自网关绑定的 flask.g，无请求上下文时为空串）
- exception：异常栈（仅 ERROR 且含 exc_info 时）

所有访问请求上下文的代码都做防御：无 Flask 请求上下文时 request_id 为空串，
Formatter 不抛异常（fail-open）。
"""

import datetime
import json
import logging

from flask import has_request_context

# 与网关共享请求 ID 的读取口径（单一真源，不重复实现）
from gateway.constants import G_REQUEST_ID


def current_request_id():
    """安全读取当前请求 ID；无请求上下文或异常时返回空串。"""
    try:
        if has_request_context():
            from flask import g

            return getattr(g, G_REQUEST_ID, "") or ""
    except Exception:  # noqa: BLE001 - 日志组件不得抛异常
        return ""
    return ""


class JsonFormatter(logging.Formatter):
    """把 LogRecord 输出为单行 JSON 文本。"""

    def format(self, record):
        """格式化为 JSON；任何异常时回退为最简文本，绝不抛出。"""
        try:
            payload = {
                "time": datetime.datetime.fromtimestamp(
                    record.created, tz=datetime.timezone.utc
                ).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
                "request_id": current_request_id(),
            }
            if record.exc_info:
                payload["exception"] = self.formatException(record.exc_info)
            return json.dumps(payload, ensure_ascii=False)
        except Exception:  # noqa: BLE001 - fail-open：回退为原始消息
            return str(getattr(record, "msg", ""))


class RequestIdFilter(logging.Filter):
    """把请求 ID 注入 LogRecord，供非 JSON 场景或自定义格式使用。"""

    def filter(self, record):
        """注入 request_id 属性（始终返回 True，不过滤日志）。"""
        try:
            record.request_id = current_request_id()
        except Exception:  # noqa: BLE001
            record.request_id = ""
        return True
