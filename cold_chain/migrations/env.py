"""Alembic 环境脚本：动态读取项目数据库配置，管理版本表。

设计约束（路线 B-3）：
1. 连接串不硬编码：从 config.get_database_config() 读取，敏感信息仍走 config.ini；
2. fail-open：本脚本只在显式运行 alembic 命令时执行，不接入 app.py 启动流程，
   迁移工具本身不影响正常业务运行；配置缺失时给出清晰错误，不静默连错库；
3. 只管理 alembic_version 版本表，不触碰任何业务表结构；
4. 基线 revision 为 no-op（见 versions/ 下基线脚本），已有库用 stamp head 标记。

离线模式（--sql）用 config.ini 的 DSN 生成 SQL；在线模式用同步引擎连接。
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from config import config as config_module

# Alembic Config 对象，提供 .ini 中的值。
# 用 getattr 防御：直接 import 本模块（如单元测试）时 context 无 config 属性，
# 此时跳过日志配置；真实 alembic 命令运行时 context.config 存在，行为不变。
alembic_config = getattr(context, "config", None)

# 配置 Python 日志（若 .ini 中定义了日志段）
if alembic_config is not None and alembic_config.config_file_name is not None:
    fileConfig(alembic_config.config_file_name)

# 元数据：本项目基线不导入业务模型（no-op 迁移），仅保留 target_metadata 占位
# 便于后续 autogenerate 时接入；当前为 None，避免误生成改动业务表的迁移。
target_metadata = None


def _database_url():
    """从项目配置构造 SQLAlchemy 连接串（密码来自 config.ini，不落盘到本文件）。"""
    cfg = config_module.get_database_config()
    return "mysql+pymysql://%s:%s@%s:%s/%s?charset=%s" % (
        cfg["user"],
        cfg["password"],
        cfg["host"],
        cfg["port"],
        cfg["database"],
        cfg["charset"],
    )


def run_migrations_offline():
    """离线模式：把迁移渲染为 SQL 文本，不建立真实连接。"""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table="alembic_version",
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """在线模式：建立同步引擎连接并执行迁移。"""
    connectable = create_engine(_database_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table="alembic_version",
        )
        with context.begin_transaction():
            context.run_migrations()


# 仅在真实 alembic 命令上下文（config 存在）时执行迁移；
# 直接 import 本模块（单元测试/静态检查）时跳过，避免误连数据库。
if alembic_config is not None:
    if context.is_offline_mode():
        run_migrations_offline()
    else:
        run_migrations_online()
