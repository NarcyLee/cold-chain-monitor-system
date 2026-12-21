"""通知 DTO 测试：已读状态筛选与批量 id 校验。"""

import pytest

from common.exception import ValidationError
from dto.notification_dto import NotificationBatchReadDTO, NotificationQueryDTO


def test_query_blank_means_all():
    """未传 is_read 表示查询全部。"""
    assert NotificationQueryDTO.from_dict({}).is_read is None
    assert NotificationQueryDTO.from_dict({"is_read": ""}).is_read is None


def test_query_accepts_unread_and_read():
    """只接受 0（未读）/ 1（已读）。"""
    assert NotificationQueryDTO.from_dict({"is_read": "0"}).is_read == 0
    assert NotificationQueryDTO.from_dict({"is_read": "1"}).is_read == 1


def test_query_rejects_other_values():
    """其它取值 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        NotificationQueryDTO.from_dict({"is_read": "2"})
    assert exc.value.code == 1001


def test_batch_ids_deduplicated_and_ordered():
    """合法 id 去重后保持首次出现顺序。"""
    dto = NotificationBatchReadDTO.from_dict({"ids": [3, "3", 1]})
    assert dto.ids == [3, 1]


def test_batch_ids_must_not_be_empty():
    """空列表或缺失 → 1001。"""
    for body in ({}, {"ids": []}, {"ids": "1,2"}):
        with pytest.raises(ValidationError):
            NotificationBatchReadDTO.from_dict(body)


def test_batch_ids_must_be_positive_int():
    """0、负数、非数字、布尔值 → 1001。"""
    for item in (0, -1, "x", True):
        with pytest.raises(ValidationError):
            NotificationBatchReadDTO.from_dict({"ids": [item]})


def test_batch_ids_limit():
    """单次超过 100 条 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        NotificationBatchReadDTO.from_dict({"ids": list(range(1, 102))})
    assert "100" in exc.value.message
