"""pytest 全局配置与公共夹具。

职责：
1. 把 cold_chain 源码目录加入 sys.path，使测试可直接 import common/service/model；
   pytest 从仓库根运行时， tests 目录本身不足以解析这些绝对导入。
2. 提供公共常量夹具（阈值、角色、批次号），供各测试模块复用。
3. 全程不连接真实数据库：所有 model / db 调用由各测试用 monkeypatch 隔离。

注意：本文件与四个测试文件均位于 cold_chain/tests/，不修改任何业务代码。
"""

import sys
from pathlib import Path

import pytest

# cold_chain/tests/conftest.py 的上一级即 cold_chain/，是业务包的导入根
SOURCE_ROOT = Path(__file__).resolve().parents[1]
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from common import rate_limit  # noqa: E402


@pytest.fixture(autouse=True)
def reset_rate_limiter(monkeypatch):
    """每个用例重置登录限流计数，并放宽阈值避免用例间相互影响。"""
    rate_limit.reset()
    monkeypatch.setattr(
        "route.auth_bp.get_rate_limit_config",
        lambda: {"login_max_attempts": 1000, "login_window_seconds": 60},
        raising=False,
    )
    yield
    rate_limit.reset()


# 复现阈值：与 docs/test.md 第 4.1 节、config.md 表 3 一致
TEMP_UPPER = 8.00
TEMP_LOWER = 6.00
HUMIDITY_UPPER = 85.00
HUMIDITY_LOWER = 80.00

# 固定批次号，与 docs/test.md 第 3 章测试数据一致
BATCH_NO = "B20260001"


@pytest.fixture
def temp_profile():
    """温度阈值组 (H_t, L_t)。"""
    return (TEMP_UPPER, TEMP_LOWER)


@pytest.fixture
def humidity_profile():
    """湿度阈值组 (H_h, L_h)。"""
    return (HUMIDITY_UPPER, HUMIDITY_LOWER)


@pytest.fixture
def batch_no():
    """溯源测试使用的批次编号。"""
    return BATCH_NO
