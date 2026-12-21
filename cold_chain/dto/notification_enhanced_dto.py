"""站内通知增强查询 DTO（FR-16）：分类/优先级/已读状态入参校验。

分层职责：DTO 只校验入参合法性，分类与优先级取值来自 constants 单一真源；
已读状态复用原 NotificationQueryDTO 的口径（只允许 0/1），不重复实现。
"""

from common.constants import NOTIFY_CATEGORIES, NOTIFY_PRIORITIES
from common.validators import optional_text, require_one_of
from dto.notification_dto import NotificationQueryDTO


class NotificationEnhancedQueryDTO(NotificationQueryDTO):
    """增强通知筛选：is_read（复用原口径）+ category + priority，均可选。"""

    def __init__(self, is_read, category, priority):
        super().__init__(is_read)
        self.category = category
        self.priority = priority

    @classmethod
    def parse(cls, data):
        base = NotificationQueryDTO.parse(data)
        category = optional_text(data.get("category"), max_len=32)
        if category:
            category = require_one_of(category, "通知分类", NOTIFY_CATEGORIES)
        priority = optional_text(data.get("priority"), max_len=16)
        if priority:
            priority = require_one_of(priority, "通知优先级", NOTIFY_PRIORITIES)
        return cls(base.is_read, category, priority)
