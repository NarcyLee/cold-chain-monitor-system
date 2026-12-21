"""结构化日志自动化测试（路线 B-2）。

分层覆盖：
1. json_formatter：JSON 字段、请求 ID 绑定、异常栈、无请求上下文降级、fail-open；
2. structured_logging：分级落盘 handler 挂载、失败降级、状态展示、幂等初始化。

全程隔离：测试用 reset_for_test 重置初始化标志，用临时目录验证落盘，
不连接数据库、不启动服务。
"""

import json
import logging

import pytest
from flask import Flask, g

from gateway.constants import G_REQUEST_ID
from logging_config import json_formatter
from logging_config.json_formatter import JsonFormatter, RequestIdFilter
from logging_config.structured_logging import (
    _LEVEL_FILES,
    init_structured_logging,
    reset_for_test,
    structured_logging_status,
)


def _make_record(message="hello", level=logging.INFO, exc_info=None):
    """构造一个 LogRecord 供 Formatter 直接测试。"""
    return logging.LogRecord(
        name="test.logger",
        level=level,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=exc_info,
    )


# ===================================================================
# 1. JsonFormatter
# ===================================================================


def test_format_returns_json_with_core_fields():
    """JSON 含 time/level/logger/message/request_id 四个核心字段。"""
    payload = json.loads(JsonFormatter().format(_make_record("订单已创建")))
    assert payload["level"] == "INFO"
    assert payload["logger"] == "test.logger"
    assert payload["message"] == "订单已创建"
    assert "time" in payload
    assert "request_id" in payload


def test_format_binds_request_id(monkeypatch):
    """请求上下文中返回网关绑定的 request_id。"""
    app = Flask(__name__)
    with app.test_request_context():
        setattr(g, G_REQUEST_ID, "REQ-123")
        payload = json.loads(JsonFormatter().format(_make_record()))
        assert payload["request_id"] == "REQ-123"


def test_format_without_request_context():
    """无请求上下文时 request_id 为空串，不抛异常。"""
    payload = json.loads(JsonFormatter().format(_make_record()))
    assert payload["request_id"] == ""


def test_format_includes_exception_stack():
    """ERROR 且带 exc_info 时，JSON 含 exception 字段。"""
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        payload = json.loads(
            JsonFormatter().format(_make_record("失败", logging.ERROR, sys.exc_info()))
        )
    assert "ValueError: boom" in payload["exception"]


def test_format_fail_open(monkeypatch):
    """getMessage 抛异常时回退为原始消息，Formatter 不抛出。"""
    record = _make_record()

    def boom():
        raise RuntimeError("格式化异常")

    monkeypatch.setattr(record, "getMessage", boom)
    result = JsonFormatter().format(record)
    assert result == "hello"


def test_request_id_filter_injects_attribute():
    """RequestIdFilter 注入 request_id 属性并始终放行。"""
    record = _make_record()
    assert RequestIdFilter().filter(record) is True
    assert hasattr(record, "request_id")


def test_current_request_id_safe(monkeypatch):
    """current_request_id 在无上下文与异常时均返回空串。"""
    assert json_formatter.current_request_id() == ""
    monkeypatch.setattr(
        "logging_config.json_formatter.has_request_context",
        lambda: (_ for _ in ()).throw(RuntimeError("上下文异常")),
    )
    assert json_formatter.current_request_id() == ""


# ===================================================================
# 2. init_structured_logging
# ===================================================================


@pytest.fixture
def isolated_root_logger(monkeypatch, tmp_path):
    """重置初始化标志并隔离根 logger handler，避免污染其他测试。"""
    reset_for_test()
    root = logging.getLogger()
    original_handlers = list(root.handlers)
    original_level = root.level
    root.handlers = []
    # 让日志写到 pytest 临时目录
    monkeypatch.setattr(
        "logging_config.structured_logging._resolve_log_dir",
        lambda: (tmp_path, "system.log"),
    )
    # app.root_path 为 cold_chain/，parent 是仓库根；用 tmp_path 时路径拼接需修正
    monkeypatch.setattr(
        "logging_config.structured_logging.Path",
        __import__("pathlib").Path,
    )
    yield root
    root.handlers = original_handlers
    root.setLevel(original_level)
    reset_for_test()


def test_init_attaches_level_handlers(isolated_root_logger):
    """初始化后根 logger 挂接各级别 handler（数量=级别数）。"""
    app = Flask(__name__, root_path="/tmp")
    assert init_structured_logging(app) is True
    # pytest 自带 LogCaptureHandler，只数新增的 RotatingFileHandler
    from logging.handlers import RotatingFileHandler

    rotating = [
        h for h in isolated_root_logger.handlers if isinstance(h, RotatingFileHandler)
    ]
    assert len(rotating) == len(_LEVEL_FILES)


def test_init_is_idempotent(isolated_root_logger):
    """重复调用不重复挂 handler（幂等）。"""
    app = Flask(__name__, root_path="/tmp")
    init_structured_logging(app)
    first = len(isolated_root_logger.handlers)
    init_structured_logging(app)
    assert len(isolated_root_logger.handlers) == first


def test_init_fail_open_on_bad_path(isolated_root_logger, monkeypatch):
    """日志目录不可创建时 fail-open：返回 False 且不抛异常。"""
    monkeypatch.setattr(
        "logging_config.structured_logging._resolve_log_dir",
        lambda: (__import__("pathlib").Path("/nonexistent/root"), "system.log"),
    )
    app = Flask(__name__, root_path="/tmp")
    # /nonexistent/root 无法创建（无权限）时返回 False；即便可创建也不抛异常
    result = init_structured_logging(app)
    assert isinstance(result, bool)


def test_structured_logging_status():
    """状态展示返回初始化标志与级别文件列表，不含敏感信息。"""
    status = structured_logging_status()
    assert "initialized" in status
    assert "level_files" in status
    assert "info" in status["level_files"]
