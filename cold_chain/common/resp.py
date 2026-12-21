"""统一响应封装：所有接口返回 {code, message, data} 结构。"""


def success(data=None, message="success"):
    """成功响应。"""
    return {"code": 0, "message": message, "data": data}


def fail(code, message, data=None):
    """失败响应，code 取自 error_spec.md。"""
    return {"code": code, "message": message, "data": data}


def page_result(items, total, page=1, page_size=20):
    """分页列表响应结构。"""
    return success(
        {"list": items, "total": total, "page": page, "page_size": page_size}
    )
