"""分页参数校验单元测试：合法取值、非法页码、超上限与字符串输入。"""

import pytest

from common.exception import ValidationError
from common.paging import MAX_PAGE_SIZE, parse_paging


def test_defaults_when_missing():
    """缺省时页码为 1，单页为 20。"""
    assert parse_paging({}) == (1, 20)


def test_accepts_numeric_strings():
    """查询参数以字符串传入时正常转 int。"""
    assert parse_paging({"page": "3", "page_size": "50"}) == (3, 50)


def test_rejects_zero_page():
    """页码为 0 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        parse_paging({"page": "0"})
    assert exc.value.code == 1001


def test_rejects_negative_page_size():
    """单页条数为负 → 1001。"""
    with pytest.raises(ValidationError):
        parse_paging({"page_size": "-5"})


def test_rejects_non_numeric():
    """非数字参数 → 1001，不静默回退默认值。"""
    with pytest.raises(ValidationError):
        parse_paging({"page": "abc"})


def test_rejects_bool():
    """布尔值不被当作整数接受。"""
    with pytest.raises(ValidationError):
        parse_paging({"page": True})


def test_rejects_page_size_over_limit():
    """单页超过上限 → 1001，防止大结果集拖垮数据库。"""
    with pytest.raises(ValidationError):
        parse_paging({"page_size": str(MAX_PAGE_SIZE + 1)})


def test_accepts_max_page_size():
    """恰好等于上限时允许。"""
    assert parse_paging({"page_size": str(MAX_PAGE_SIZE)})[1] == MAX_PAGE_SIZE


def test_custom_max_size():
    """调用方可指定更小的单页上限（如报表内部取数）。"""
    assert parse_paging({"page_size": "10"}, max_size=10) == (1, 10)
