"""站内通知 DTO：分页筛选与批量已读入参校验。"""

from common.exception import ValidationError
from common.validators import optional_text
from dto.base import BaseDTO

# 单次批量已读的条数上限，避免超大 IN 列表拖慢数据库
_MAX_BATCH_IDS = 100


class NotificationQueryDTO(BaseDTO):
    """通知列表筛选：is_read 只允许 0（未读）/ 1（已读），缺省为全部。"""

    def __init__(self, is_read):
        self.is_read = is_read

    @classmethod
    def parse(cls, data):
        text = optional_text(data.get("is_read"), max_len=1)
        if text is None:
            return cls(None)
        if text not in ("0", "1"):
            raise ValidationError("已读状态取值非法")
        return cls(int(text))


class NotificationBatchReadDTO(BaseDTO):
    """批量已读：ids 必须为非空正整数列表，去重后不超过上限。"""

    def __init__(self, ids):
        self.ids = ids

    @classmethod
    def parse(cls, data):
        raw = data.get("ids")
        if not isinstance(raw, list) or not raw:
            raise ValidationError("通知 id 列表不能为空")

        ids = []
        for item in raw:
            if isinstance(item, bool):
                raise ValidationError("通知 id 必须为正整数")
            try:
                value = int(item)
            except (TypeError, ValueError):
                raise ValidationError("通知 id 必须为正整数")
            if value <= 0:
                raise ValidationError("通知 id 必须为正整数")
            if value not in ids:
                ids.append(value)

        if len(ids) > _MAX_BATCH_IDS:
            raise ValidationError("单次最多标记 %d 条通知" % _MAX_BATCH_IDS)
        return cls(ids)
