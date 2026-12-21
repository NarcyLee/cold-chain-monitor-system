"""网关常量与内置默认配置（单一真源）。

这些默认值是 fail-open 的兜底：config.ini 缺失或读取失败时，网关使用本模块
的默认配置，保证业务请求不被网关自身阻断。生产环境可通过 config.ini 的
[gateway] 段覆盖（见 config.ini.example）。
"""

# 网关默认配置：保守、透明，不干扰现有业务
DEFAULT_GATEWAY_CONFIG = {
    # 网关总开关：默认开启，但下列限流/日志等增强项默认关闭
    "enabled": True,
    # 请求追踪 ID 的请求头名称
    "request_id_header": "X-Request-ID",
    # 全局限流开关：默认关闭，避免影响现有测试与单实例演示
    "rate_limit_enabled": False,
    # 全局限流：窗口内单 IP 允许的最大请求数
    "rate_limit_max": 300,
    # 全局限流窗口长度（秒）
    "rate_limit_window_seconds": 60,
    # 请求体最大字节数（默认 2MB，测试请求体远小于此）
    "max_content_length": 2 * 1024 * 1024,
    # 安全响应头开关
    "security_headers_enabled": True,
    # 网关访问日志开关：默认关闭，避免测试环境写库
    "access_log_enabled": False,
    # 访问日志落点：file=本地日志，database=写 t_gateway_access_log，both=两者
    "access_log_target": "file",
    # IP 黑名单（逗号分隔），默认空
    "ip_blacklist": "",
}

# 网关拦截只针对 /api 前缀请求，页面路由（HTML）不拦截
GATEWAY_PATH_PREFIX = "/api"

# 请求追踪 ID 存入 flask.g 的属性名
G_REQUEST_ID = "gateway_request_id"
G_START_TIME = "gateway_start_time"

# 全局限流的作用域标识（与登录限流区分）
RATE_LIMIT_SCOPE = "gateway_global"
