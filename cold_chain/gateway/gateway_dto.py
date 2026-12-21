"""网关管理接口入参校验：分页与访问日志查询条件。"""

from common.exception import ValidationError
from common.paging import parse_paging
from common.validators import optional_text
from dto.base import BaseDTO


class GatewayLogQueryDTO(BaseDTO):
    """网关访问日志查询条件：分页 + 可选 IP/状态码过滤。"""

    def __init__(self, page, page_size, ip, status_code):
        self.page = page
        self.page_size = page_size
        self.ip = ip
        self.status_code = status_code

    @classmethod
    def parse(cls, data):
        page, page_size = parse_paging(data)
        ip = optional_text(data.get("ip"), max_len=64)
        raw_status = data.get("status_code")
        status_code = None
        if raw_status not in (None, ""):
            try:
                status_code = int(raw_status)
            except (TypeError, ValueError):
                raise ValidationError("状态码必须为整数")
            if status_code < 100 or status_code > 599:
                raise ValidationError("状态码须在 100~599 之间")
        return cls(page, page_size, ip, status_code)
