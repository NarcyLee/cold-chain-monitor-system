"""批次生命周期相关 DTO：新建、入库、出库。"""

from common.validators import optional_text, require_length, require_positive_int
from dto.base import BaseDTO


class BatchCreateDTO(BaseDTO):
    """新建批次：批次编号 + 产品名称（均必填，限长）。"""

    def __init__(self, batch_no, product_name):
        self.batch_no = batch_no
        self.product_name = product_name

    @classmethod
    def parse(cls, data):
        batch_no = require_length(data.get("batch_no"), "批次编号", min_len=1, max_len=32)
        product_name = require_length(
            data.get("product_name"), "产品名称", min_len=1, max_len=64
        )
        return cls(batch_no, product_name)


class BatchInboundDTO(BaseDTO):
    """入库登记：入库位置（可选，对应冷库名称用于阈值溯源）。"""

    def __init__(self, location):
        self.location = location

    @classmethod
    def parse(cls, data):
        location = optional_text(data.get("location"), max_len=64)
        return cls(location)


class BatchOutboundDTO(BaseDTO):
    """出库转运：绑定车辆（必填正整数）+ 目的地（可选）。"""

    def __init__(self, vehicle_id, location):
        self.vehicle_id = vehicle_id
        self.location = location

    @classmethod
    def parse(cls, data):
        vehicle_id = require_positive_int(data.get("vehicle_id"), "绑定车辆")
        location = optional_text(data.get("location"), max_len=64)
        return cls(vehicle_id, location)


class BatchLookupDTO(BaseDTO):
    """扫码质检轻量查询：批次编号（路径参数，必填限长）。

    仅校验入参合法性，不判定业务规则；批次是否存在由 service 层按既有
    口径抛 3005，与批次详情查询一致。复用 require_length 统一校验口径，
    不新增第二套编号校验实现。
    """

    def __init__(self, batch_no):
        self.batch_no = batch_no

    @classmethod
    def parse(cls, data):
        batch_no = require_length(data.get("batch_no"), "批次编号", min_len=1, max_len=64)
        return cls(batch_no)
