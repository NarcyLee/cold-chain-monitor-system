"""统一响应封装单元测试：success / fail / page_result 结构。"""

from common.resp import fail, page_result, success


def test_success_shape():
    """成功响应固定 {code:0, message, data}。"""
    assert success({"a": 1}) == {"code": 0, "message": "success", "data": {"a": 1}}


def test_success_default_data_none():
    """默认 data 为 None。"""
    assert success()["data"] is None


def test_fail_shape():
    """失败响应 data 固定为 None。"""
    assert fail(1003, "权限不足") == {"code": 1003, "message": "权限不足", "data": None}


def test_page_result_shape():
    """分页响应包含 list/total/page/page_size。"""
    body = page_result([1, 2], total=5, page=1, page_size=2)
    assert body["code"] == 0
    assert body["data"] == {"list": [1, 2], "total": 5, "page": 1, "page_size": 2}
