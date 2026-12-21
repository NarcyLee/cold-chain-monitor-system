"""质检照片相关 DTO：上传入参与查询筛选。

二进制文件（FileStorage）的类型/大小校验依赖具体文件对象，放在 service 层；
DTO 只校验表单字段：批次编号必填、关联质检单主键可选正整数。
"""

from common.validators import optional_positive_int, require_length
from dto.base import BaseDTO


class PhotoUploadDTO(BaseDTO):
    """照片上传：批次编号（必填限长）+ 可选关联质检单主键。"""

    def __init__(self, batch_no, check_id):
        self.batch_no = batch_no
        self.check_id = check_id

    @classmethod
    def parse(cls, data):
        batch_no = require_length(data.get("batch_no"), "批次编号", min_len=1, max_len=64)
        check_id = optional_positive_int(data.get("check_id"), "关联质检单")
        return cls(batch_no, check_id)


class PhotoQueryDTO(BaseDTO):
    """照片查询：批次编号 / 关联质检单主键均可选。"""

    def __init__(self, batch_no, check_id):
        self.batch_no = batch_no
        self.check_id = check_id

    @classmethod
    def parse(cls, data):
        batch_no = None
        if data.get("batch_no"):
            batch_no = require_length(data.get("batch_no"), "批次编号", max_len=64)
        check_id = optional_positive_int(data.get("check_id"), "关联质检单")
        return cls(batch_no, check_id)

    def to_filters(self):
        """转为 model 层可直接消费的筛选字典。"""
        return {"batch_no": self.batch_no, "check_id": self.check_id}
