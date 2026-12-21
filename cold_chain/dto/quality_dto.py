"""质检相关 DTO。"""

from common.enums import QualityResult
from common.exception import InvalidQualityResultError
from common.validators import optional_text, require_not_blank, require_one_of
from dto.base import BaseDTO


class QualitySubmitDTO(BaseDTO):
    """质检提交：批次编号（必填）+ 结论（只允许 pass/fail，非法抛 5002）+ 备注。

    备注是否强制由业务规则层（validate_quality_remark）判定，DTO 仅做归一，
    避免在入参层重复业务规则。
    """

    def __init__(self, batch_no, result, remark):
        self.batch_no = batch_no
        self.result = result
        self.remark = remark

    @classmethod
    def parse(cls, data):
        batch_no = require_not_blank(data.get("batch_no"), "批次编号")
        result = require_one_of(
            data.get("result"),
            "质检结论",
            [QualityResult.PASS, QualityResult.FAIL],
            error_factory=InvalidQualityResultError,
        )
        remark = optional_text(data.get("remark"), max_len=500)
        return cls(batch_no, result, remark)
