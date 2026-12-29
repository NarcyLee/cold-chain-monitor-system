"""批次流转流水线服务：空闲车辆查询、出库调度（车辆+路线绑定）与签收。

分层说明：
- 仅新增业务函数，不改动 batch_service / archive_service / transport_service 中
  任何既有函数，保证原有接口行为与 931 条基线测试完全不变；
- 三态枚举（new/in_storage/in_transit）不变，签收仅释放车辆并完成运输路线，
  不新增批次状态、不改变流转顺序校验；
- 车辆状态（idle/transporting）作为"同一车辆同一时间只能绑定一个在运批次"的
  主互斥：原子占位 assign_vehicle 成功才继续，异常时补偿释放；
- 全部数据访问经 model 层参数化查询并自动带租户过滤。
"""

from common.constants import (
    BATCH_STATUS_IN_TRANSIT,
    ROUTE_STATUS_IN_PROGRESS,
    TRANSFER_OUTBOUND,
)
from common.exception import (
    BatchNotFoundError,
    NoIdleVehicleError,
    SignOffNotAllowedError,
    ThresholdConfigError,
    VehicleOccupiedError,
)
from common.validators import EPSILON
from dto.dispatch_dto import DispatchDTO, SignOffDTO, VehicleFilterDTO
from model import archive_model, batch_model, transport_model
from service import threshold_service
from service.batch_service import validate_transfer
from service.log_service import write_log


def _required_range(filters):
    """解析筛选所需的货物温湿度要求区间；手动指定优先，其次取批次生效区间。

    返回 (temp_lower, temp_upper, humidity_lower, humidity_upper)，任一边界为 None
    表示该侧不约束；批次生效阈值复用 threshold_service 三级解析
    （覆盖 → 品类模板 → 档案兜底），三级均缺失（3003）时降级为不筛选。
    """
    keys = ("temp_lower", "temp_upper", "humidity_lower", "humidity_upper")
    result = {k: filters.get(k) for k in keys}
    if any(result[k] is None for k in keys) and filters.get("batch_id"):
        batch = batch_model.get_batch_by_id(filters["batch_id"])
        if batch:
            try:
                profile = threshold_service.describe_batch_thresholds(batch["batch_no"])
            except ThresholdConfigError:
                profile = {}
            for k in keys:
                if result[k] is None:
                    result[k] = profile.get(k)
    return tuple(result[k] for k in keys)


def _interval_within(veh_lower, veh_upper, req_lower, req_upper):
    """判定车辆运行带 [veh_lower, veh_upper] 是否落在要求区间 [req_lower, req_upper] 内。

    车辆运行带以车辆档案的滞环阈值带 [hysteresis_lower, alarm_upper] 表示；
    仅当车辆带下界 ≥ 要求下界且上界 ≤ 要求上界时视为适合（不过冷也不过热）。
    要求区间某侧为 None 时不约束该侧；车辆缺对应阈值字段则不满足。
    """
    if req_lower is not None:
        if veh_lower is None or float(veh_lower) < float(req_lower) - EPSILON:
            return False
    if req_upper is not None:
        if veh_upper is None or float(veh_upper) > float(req_upper) + EPSILON:
            return False
    return True


def _vehicle_fits(vehicle, temp_lower, temp_upper, humidity_lower, humidity_upper):
    """判定车辆运行温湿度带是否整体落在货物要求区间内。"""
    if not _interval_within(
        vehicle.get("hysteresis_lower"),
        vehicle.get("alarm_upper"),
        temp_lower,
        temp_upper,
    ):
        return False
    return _interval_within(
        vehicle.get("humidity_lower"),
        vehicle.get("humidity_upper"),
        humidity_lower,
        humidity_upper,
    )


def available_vehicles(filters=None):
    """查询本企业空闲车辆，供出库调度下拉与温湿度区间筛选。

    无筛选条件时返回全部本企业空闲车辆（与既有行为完全一致）；
    传入 batch_id 或手动温湿度区间时，按「车辆运行带 ⊆ 货物要求区间」筛选
    适合车辆（不过冷也不过热）；调节中的车辆不出现在可选列表中。
    """
    vehicles = archive_model.list_idle_vehicles()
    if not filters:
        return vehicles
    values = VehicleFilterDTO.from_dict(filters).values
    req = _required_range(values)
    if all(v is None for v in req):
        return vehicles
    return [v for v in vehicles if _vehicle_fits(v, *req)]


def dispatch_outbound(batch_id, data, operator):
    """出库调度：校验空闲车辆与路线，绑定车辆+路线并推进批次到 in_transit。

    流程：
    1) 批次存在且处于 in_storage（复用既有状态顺序校验，异常抛 3005 / 3006）；
    2) DTO 校验车辆与路线必填项；
    3) 本企业无空闲车辆 → 3014；指定车辆非空闲或已被占用 → 3015；
    4) 原子占位车辆（idle → transporting），并创建运输路线、写入关联
       vehicle_id 与 route_id 的出库流转记录；任一后续异常补偿释放车辆。
    """
    batch = batch_model.get_batch_by_id(batch_id)
    if not batch:
        raise BatchNotFoundError()
    # 出库目标状态为 in_transit，复用既有状态顺序校验（new→in_storage→in_transit）
    validate_transfer(batch["status"], BATCH_STATUS_IN_TRANSIT)

    dto = DispatchDTO.from_dict(data)
    values = dto.values

    # 车牌号绑定：按车牌在本企业空闲车辆档案中解析出 vehicle_id，串上车辆档案；
    # 车牌不存在 / 非本企业 / 非空闲 → 3015，保证与按 ID 绑定同等校验强度。
    if values.get("plate_no"):
        matched = archive_model.get_idle_vehicle_by_plate(values["plate_no"])
        if not matched:
            raise VehicleOccupiedError()
        values["vehicle_id"] = matched["id"]

    idle_vehicles = archive_model.list_idle_vehicles()
    if not idle_vehicles:
        raise NoIdleVehicleError()
    idle_ids = {row["id"] for row in idle_vehicles}
    if values["vehicle_id"] not in idle_ids:
        raise VehicleOccupiedError()
    if archive_model.vehicle_has_in_transit_batch(values["vehicle_id"]):
        raise VehicleOccupiedError()

    # 原子占位：并发下仅有一个请求能把 idle 置为 transporting
    if archive_model.assign_vehicle(values["vehicle_id"]) == 0:
        raise VehicleOccupiedError()

    try:
        route_data = {
            "batch_no": batch["batch_no"],
            "origin": values["origin"],
            "destination": values["destination"],
            "waypoints": values["waypoints"],
            "status": ROUTE_STATUS_IN_PROGRESS,
            "remark": values["location"],
            "created_by": operator,
        }
        transport_model.insert_route(route_data)
        route = transport_model.get_latest_route_by_batch(batch["batch_no"])
        route_id = route["id"] if route else None

        transfer = {
            "batch_no": batch["batch_no"],
            "operation_type": TRANSFER_OUTBOUND,
            "location": values["location"] or values["destination"],
            "vehicle_id": values["vehicle_id"],
            "operator": operator,
            "route_id": route_id,
        }
        batch_model.dispatch_with_route(batch_id, BATCH_STATUS_IN_TRANSIT, transfer)
        write_log(operator, "dispatch_outbound", batch["batch_no"], "")
    except Exception:
        # 补偿释放车辆占位，避免车辆永久停留在 transporting
        archive_model.release_vehicle(values["vehicle_id"])
        raise

    return {
        "batch": batch,
        "transfer": transfer,
        "vehicle_id": values["vehicle_id"],
        "route": route,
    }


def sign_off(batch_id, data, operator):
    """签收完成：释放车辆（transporting → idle）并将运输路线置为 completed。

    不改变批次三态；仅对转运中、且存在在运车辆与未完成路线的批次生效，
    否则抛 3016。重复签收同样按 3016 拦截。
    """
    batch = batch_model.get_batch_by_id(batch_id)
    if not batch:
        raise BatchNotFoundError()
    if batch["status"] != BATCH_STATUS_IN_TRANSIT:
        raise SignOffNotAllowedError()

    SignOffDTO.from_dict(data or {})
    transfer = batch_model.get_latest_outbound_transfer(batch["batch_no"])
    if not transfer or not transfer.get("vehicle_id"):
        raise SignOffNotAllowedError()
    route_id = transfer.get("route_id")
    if not route_id:
        raise SignOffNotAllowedError()
    route = transport_model.get_route_by_id(route_id)
    if not route or route.get("status") == "completed":
        raise SignOffNotAllowedError()

    archive_model.release_vehicle(transfer["vehicle_id"])
    transport_model.complete_route(route_id, operator)
    write_log(operator, "sign_off", batch["batch_no"], "")
    return {
        "batch_no": batch["batch_no"],
        "vehicle_id": transfer["vehicle_id"],
        "route_id": route_id,
        "status": "completed",
        "signed_by": operator,
    }
