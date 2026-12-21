"""结构化日志初始化：非侵入替换根 logger 的 handler，实现 JSON 分级落盘。

设计：
1. init_structured_logging(app) 在应用创建时调用一次，替换根 logger 的 handler
   为按级别分文件的 RotatingFileHandler（INFO/WARNING/ERROR/DEBUG 分文件）；
2. 所有现有 logging.* 调用点无需改动，自动以 JSON 格式落盘；
3. 路径来自 config.get_log_config() 的 system_log_file（相对路径基于项目根），
   同时保留文件名前缀（如 ./logs/system.log → ./logs/system.{level}.log）；
4. fail-open：目录不可写、配置缺失或任何异常时降级为原有 stderr 输出，
   绝不阻断业务请求，也不影响已有业务日志入库（t_operation_log）。

注意：结构化日志是"系统运行日志"的增强，与业务操作日志（t_operation_log）是
两条独立链路，互不干扰；本模块不写数据库。
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import config as config_module
from logging_config.json_formatter import JsonFormatter, RequestIdFilter

# 分级落盘文件后缀与对应级别
_LEVEL_FILES = {
    logging.DEBUG: "debug",
    logging.INFO: "info",
    logging.WARNING: "warning",
    logging.ERROR: "error",
    logging.CRITICAL: "critical",
}

# 单文件大小与备份数，防止日志无限增长
_MAX_BYTES = 5 * 1024 * 1024
_BACKUP_COUNT = 3

# 标识已初始化，避免重复调用重复挂 handler
_initialized = False


def _resolve_log_dir():
    """解析系统日志目录与文件名前缀；配置缺失时返回默认 logs/system.log。"""
    try:
        log_config = config_module.get_log_config()
        path = log_config.get("system_log_file") or "./logs/system.log"
    except Exception:  # noqa: BLE001 - 配置异常 fail-open
        path = "./logs/system.log"
    base = Path(path)
    return base.parent, base.name


def _level_handler(log_dir, name, level):
    """构建单个级别的落盘 handler（带 JSON 格式器与请求 ID 过滤器）。"""
    handler = RotatingFileHandler(
        log_dir / name,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RequestIdFilter())
    return handler


def init_structured_logging(app):
    """非侵入替换根 logger 的 handler 为 JSON 分级落盘，失败时降级 stderr。

    返回是否成功启用结构化日志（供状态展示与测试断言）。
    """
    global _initialized
    if _initialized:
        return True
    try:
        log_dir, base_name = _resolve_log_dir()
        # 兼容 ./logs/system.log 与 log_dir 为相对路径
        resolved_dir = Path(app.root_path).parent / log_dir
        resolved_dir.mkdir(parents=True, exist_ok=True)
        stem = Path(base_name).stem  # system
        suffix = Path(base_name).suffix or ".log"

        root = logging.getLogger()
        for level, level_name in _LEVEL_FILES.items():
            handler = _level_handler(
                resolved_dir, "%s.%s%s" % (stem, level_name, suffix), level
            )
            root.addHandler(handler)
        root.setLevel(logging.DEBUG)

        app.logger.info("结构化日志已启用：JSON 格式、分级落盘、绑定请求 ID")
        _initialized = True
        return True
    except Exception as exc:  # noqa: BLE001 - fail-open：日志组件不阻断业务
        logging.getLogger(__name__).warning("结构化日志初始化失败，降级为标准输出：%s", exc)
        return False


def reset_for_test():
    """仅供测试重置初始化标志，避免用例间相互影响。"""
    global _initialized
    _initialized = False


def structured_logging_status():
    """返回结构化日志状态（供运维/报告，不含敏感信息）。"""
    return {
        "initialized": _initialized,
        "level_files": sorted(set(_LEVEL_FILES.values())),
    }
