"""通用参数校验器单元测试：覆盖合法分支与各类非法分支。

断言口径：默认非法统一 1001（ValidationError）；结论等专门场景由
``error_factory`` 指定异常（如 5002）。不连数据库，纯函数级测试。
"""

import pytest

from common.exception import InvalidQualityResultError, ValidationError
from common.validators import (
    optional_text,
    require_length,
    require_not_blank,
    require_number,
    require_one_of,
    require_positive_int,
    validate_username,
)


@pytest.mark.parametrize("value", [None, "", "   ", "\t\n"])
def test_require_not_blank_rejects_empty(value):
    """空值或纯空白 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        require_not_blank(value, "字段")
    assert exc.value.code == 1001


def test_require_not_blank_returns_stripped():
    """正常文本返回去首尾空白后的结果。"""
    assert require_not_blank("  abc  ", "字段") == "abc"


def test_require_length_too_short():
    """短于下限 → 1001。"""
    with pytest.raises(ValidationError):
        require_length("ab", "字段", min_len=3)


def test_require_length_too_long():
    """超过上限 → 1001。"""
    with pytest.raises(ValidationError):
        require_length("abcdef", "字段", max_len=3)


def test_require_length_ok():
    """长度在区间内 → 返回去空白文本。"""
    assert require_length("  abc  ", "字段", min_len=2, max_len=5) == "abc"


def test_require_one_of_invalid_default_1001():
    """非法取值默认抛 1001。"""
    with pytest.raises(ValidationError) as exc:
        require_one_of("x", "字段", ["a", "b"])
    assert exc.value.code == 1001


def test_require_one_of_invalid_custom_error():
    """提供 error_factory 时抛指定异常（如 5002）。"""
    with pytest.raises(InvalidQualityResultError) as exc:
        require_one_of(
            "x", "结论", ["pass", "fail"], error_factory=InvalidQualityResultError
        )
    assert exc.value.code == 5002


def test_require_one_of_ok():
    """合法取值返回原值。"""
    assert require_one_of("a", "字段", ["a", "b"]) == "a"


@pytest.mark.parametrize("value", [None, "abc", [], True])
def test_require_number_invalid(value):
    """非数值（含布尔）→ 1001。"""
    with pytest.raises(ValidationError):
        require_number(value, "数值")


def test_require_number_accepts_numeric_string():
    """数值字符串可转换，返回 float。"""
    assert require_number("3.5", "数值") == 3.5


@pytest.mark.parametrize("value", [0, -1, "1.5", "abc", None, True, 2.5])
def test_require_positive_int_invalid(value):
    """零、负数、小数、非数值 → 1001。"""
    with pytest.raises(ValidationError):
        require_positive_int(value, "编号")


def test_require_positive_int_ok():
    """正整数（含数字字符串）→ 返回 int。"""
    assert require_positive_int("7", "编号") == 7


@pytest.mark.parametrize("value", [None, "", "   "])
def test_optional_text_blank_returns_none(value):
    """空值或纯空白 → None。"""
    assert optional_text(value) is None


def test_optional_text_strips():
    """可选文本去首尾空白。"""
    assert optional_text("  x  ") == "x"


@pytest.mark.parametrize("name", ["admin", "operator01", "A_1"])
def test_validate_username_ok(name):
    """合法账号格式。"""
    assert validate_username(name) == name


@pytest.mark.parametrize("name", [None, "", "1abc", "ab", "ab-c", "a" * 33])
def test_validate_username_invalid(name):
    """非法账号：空、数字开头、过短、含非法字符、过长 → 1001。"""
    with pytest.raises(ValidationError):
        validate_username(name)
