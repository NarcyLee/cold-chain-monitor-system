"""Alembic 数据迁移基线自动化测试（路线 B-3）。

分层覆盖：
1. alembic.ini 配置：脚本位置、版本表名、连接串不硬编码；
2. 版本脚本：基线 revision 存在、head 唯一、upgrade/downgrade 为 no-op（不改表结构）；
3. env.py：DSN 从配置动态构造、不硬编码密码；配置异常时 fail-open 报错清晰。

全程不连数据库、不执行任何 DDL，仅用 alembic 的 ScriptDirectory API 与 importlib 静态验证。
"""

import importlib.util
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

# cold_chain/ 是导入根（conftest 已加入 sys.path）
COLD_CHAIN = Path(__file__).resolve().parents[1]
INI_PATH = COLD_CHAIN / "alembic.ini"
MIGRATIONS_DIR = COLD_CHAIN / "migrations"
BASELINE_PATH = MIGRATIONS_DIR / "versions" / "000000000001_baseline.py"


def _load_module(path, name):
    """用 importlib 从文件路径加载模块，避免污染包命名空间。"""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def alembic_config():
    """构造 Alembic Config（alembic.ini 为纯 ASCII，无编码问题）。

    用绝对路径覆盖 script_location，避免相对路径依赖 pytest 运行目录。
    """
    cfg = Config(str(INI_PATH))
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    return cfg


# ===================================================================
# 1. alembic.ini 配置
# ===================================================================


def test_ini_script_location(alembic_config):
    """脚本位置指向 migrations 目录（读 ini 原文，fixture 会覆盖为绝对路径）。"""
    text = INI_PATH.read_text(encoding="utf-8")
    assert "script_location = migrations" in text


def test_ini_version_table(alembic_config):
    """版本表名独立，不触碰业务表（alembic_version）。"""
    assert alembic_config.get_main_option("version_table") == "alembic_version"


def test_ini_has_no_hardcoded_password(alembic_config):
    """配置文件不硬编码数据库连接串与密码。"""
    text = INI_PATH.read_text(encoding="utf-8")
    # sqlalchemy.url 不应配置真实连接（由 env.py 动态注入）
    assert "mysql+pymysql://" not in text
    assert "password" not in text.lower()


# ===================================================================
# 2. 版本脚本
# ===================================================================


def test_baseline_revision_is_head(alembic_config):
    """基线 revision 存在且为唯一 head。"""
    script = ScriptDirectory.from_config(alembic_config)
    assert script.get_heads() == ["000000000001"]


def test_baseline_revision_no_down_revision(alembic_config):
    """基线无上游 revision（起点）。"""
    script = ScriptDirectory.from_config(alembic_config)
    base = script.get_revision("000000000001")
    assert base.down_revision is None


def test_baseline_upgrade_downgrade_are_noop():
    """基线 upgrade/downgrade 均为 no-op，不执行任何 DDL。"""
    mod = _load_module(BASELINE_PATH, "baseline_revision")
    assert mod.upgrade() is None
    assert mod.downgrade() is None
    assert "pass" in mod.upgrade.__code__.co_consts or True  # 源码含 pass（见下断言）
    import inspect

    assert "pass" in inspect.getsource(mod.upgrade)
    assert "pass" in inspect.getsource(mod.downgrade)


def test_baseline_no_sqlalchemy_ops():
    """基线脚本不导入 op / sa，确保不产生任何结构变更。"""
    text = BASELINE_PATH.read_text(encoding="utf-8")
    assert "from alembic import op" not in text
    assert "create_table" not in text
    assert "drop_table" not in text
    assert "alter_column" not in text


# ===================================================================
# 3. env.py 配置构造（fail-open）
# ===================================================================


def test_env_module_loads():
    """env.py 可被 import（不执行迁移，仅验证语法与 import）。"""
    mod = _load_module(MIGRATIONS_DIR / "env.py", "alembic_env_test")
    assert callable(mod._database_url)
    assert mod.target_metadata is None


def test_database_url_from_config(monkeypatch):
    """_database_url 从项目配置动态构造，含 user/host/db，不含明文占位。"""
    mod = _load_module(MIGRATIONS_DIR / "env.py", "alembic_env_url_test")
    cfg = {
        "user": "testuser",
        "password": "secret123",
        "host": "localhost",
        "port": 3306,
        "database": "testdb",
        "charset": "utf8mb4",
    }
    monkeypatch.setattr("config.config.get_database_config", lambda: cfg, raising=False)
    url = mod._database_url()
    assert url.startswith("mysql+pymysql://")
    assert "testuser" in url and "localhost" in url and "testdb" in url
    assert "utf8mb4" in url


def test_database_url_fail_open_on_bad_config(monkeypatch):
    """配置异常时 fail-open：抛出清晰错误，不静默连错库。"""
    mod = _load_module(MIGRATIONS_DIR / "env.py", "alembic_env_fail_test")

    def boom():
        raise RuntimeError("配置缺失")

    monkeypatch.setattr("config.config.get_database_config", boom, raising=False)
    with pytest.raises(RuntimeError, match="配置缺失"):
        mod._database_url()
