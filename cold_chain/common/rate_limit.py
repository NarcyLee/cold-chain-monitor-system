"""简易请求频率限制：固定窗口计数，防止登录等接口被暴力尝试。

实现约束：
1. 单进程内存计数，不引入 Redis 等外部依赖，适合课程演示与单实例部署；
2. 以 ``(scope, identity)`` 为键，登录接口按来源 IP 计数；
3. 窗口与阈值来自配置，不在代码中写死；
4. 线程安全：多线程测试与 Flask 开发服务器下计数不会互相覆盖。

说明：多实例部署时应替换为集中式存储，本模块在文档中已注明该局限。
"""

import threading
import time

from common.exception import RateLimitError

# 计数状态：key -> (窗口起始时间, 命中次数)
_window_state = {}

# 保护计数状态的互斥锁
_lock = threading.Lock()


def reset():
    """清空全部计数，供测试用例与运维手动重置使用。"""
    with _lock:
        _window_state.clear()


def check_rate_limit(scope, identity, limit, window_seconds):
    """记录一次请求并校验是否超限，超限抛 1006（429）。

    ``limit`` 为窗口内允许的最大请求数；``window_seconds`` 为窗口长度（秒）。
    参数非法时退化为不限制，避免配置错误导致所有请求被拒绝。
    """
    if limit is None or window_seconds is None or limit <= 0 or window_seconds <= 0:
        return True

    key = (scope, identity or "unknown")
    now = time.monotonic()
    with _lock:
        start, count = _window_state.get(key, (now, 0))
        # 窗口过期则重新计数
        if now - start >= window_seconds:
            start, count = now, 0
        count += 1
        _window_state[key] = (start, count)
        if count > limit:
            retry_after = max(1, int(window_seconds - (now - start)) + 1)
            raise RateLimitError(retry_after)
    return True
