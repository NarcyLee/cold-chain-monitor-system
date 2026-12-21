"""登录限流单元测试：窗口内放行、超限 1006、窗口过期重置与作用域隔离。"""

import pytest

from common import rate_limit
from common.exception import RateLimitError


def test_allows_requests_within_limit():
    """窗口内未超限时连续放行。"""
    rate_limit.reset()
    assert rate_limit.check_rate_limit("login", "1.1.1.1", 3, 60) is True
    assert rate_limit.check_rate_limit("login", "1.1.1.1", 3, 60) is True
    assert rate_limit.check_rate_limit("login", "1.1.1.1", 3, 60) is True


def test_blocks_request_over_limit():
    """超过阈值抛 1006（429），并携带重试秒数。"""
    rate_limit.reset()
    for _ in range(2):
        rate_limit.check_rate_limit("login", "1.1.1.1", 2, 60)
    with pytest.raises(RateLimitError) as exc:
        rate_limit.check_rate_limit("login", "1.1.1.1", 2, 60)
    assert exc.value.code == 1006
    assert exc.value.http_status == 429
    assert exc.value.retry_after >= 1


def test_window_expiry_resets_counter(monkeypatch):
    """窗口过期后计数清零，重新放行。"""
    rate_limit.reset()
    clock = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock[0])

    assert rate_limit.check_rate_limit("login", "ip", 1, 10) is True
    with pytest.raises(RateLimitError):
        rate_limit.check_rate_limit("login", "ip", 1, 10)

    # 窗口推进 10 秒以上，重新计数
    clock[0] += 11
    assert rate_limit.check_rate_limit("login", "ip", 1, 10) is True


def test_identity_and_scope_are_isolated():
    """不同 IP、不同作用域互不影响。"""
    rate_limit.reset()
    for _ in range(2):
        rate_limit.check_rate_limit("login", "ip-a", 2, 60)
    assert rate_limit.check_rate_limit("login", "ip-b", 2, 60) is True
    assert rate_limit.check_rate_limit("other", "ip-a", 2, 60) is True


def test_invalid_limit_disables_check():
    """配置非法（非正数）时退化为不限制，避免误伤全部请求。"""
    rate_limit.reset()
    assert rate_limit.check_rate_limit("login", "ip", 0, 60) is True
    assert rate_limit.check_rate_limit("login", "ip", 10, 0) is True


def test_reset_clears_state():
    """reset 清空计数，供测试与运维使用。"""
    rate_limit.reset()
    rate_limit.check_rate_limit("login", "ip", 1, 60)
    rate_limit.reset()
    assert rate_limit.check_rate_limit("login", "ip", 1, 60) is True
