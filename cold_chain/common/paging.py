"""分页参数统一校验：防止非法页码、超大 page_size 拖垮数据库。

设计目的：
1. 所有列表接口共用同一套分页口径，避免各路由重复写 ``request.args.get``；
2. 非法页码（0、负数、非数字）统一抛 1001，不把异常参数带进 SQL；
3. 单页上限固定为 100，防止通过 ``page_size=999999`` 构造大结果集做资源消耗攻击；
4. OFFSET 由页码与单页条数推导，仅在服务端计算，不接受客户端直接传入。
"""

from common.exception import ValidationError

# 默认单页条数与上限：与 docs/api.md 通用请求约定一致
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def _to_positive_int(raw, default, label):
    """把查询参数转正整数；缺省取默认值，非法值抛 1001。"""
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        raise ValidationError(f"{label}必须为正整数")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValidationError(f"{label}必须为正整数")
    if value < 1:
        raise ValidationError(f"{label}必须为正整数")
    return value


def parse_paging(args, default_size=DEFAULT_PAGE_SIZE, max_size=MAX_PAGE_SIZE):
    """解析并校验 page / page_size，返回 (page, page_size)。

    ``args`` 为 Flask 的 ``request.args``（支持 ``.get`` 的映射即可），便于
    单元测试直接传入普通字典。页码与单页条数均不得小于 1，单页不得超过上限。
    """
    page = _to_positive_int(args.get("page"), 1, "页码")
    page_size = _to_positive_int(args.get("page_size"), default_size, "每页条数")
    if page_size > max_size:
        raise ValidationError(f"每页条数不能超过 {max_size}")
    return page, page_size
