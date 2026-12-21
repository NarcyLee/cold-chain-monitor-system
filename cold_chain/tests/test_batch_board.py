"""批次生命周期看板单元测试：状态分布、状态时间线、筛选分页与权限。

分层覆盖：
1. model 层：count_by_status / list_timeline 的 SQL 结果聚合与时间过滤；
2. service 层：三态补零、总数计算、批次不存在抛 3005；
3. dto 层：状态白名单与时间格式校验；
4. route 层：三个看板接口的参数解析、响应结构与全角色只读放行。

全程 monkeypatch model 层与权限校验，不连数据库、不签发真实 JWT。
不改变三态枚举、不新增流转业务，仅验证查询聚合与展示。
"""

import pytest
from flask import Flask

from common.constants import (
    BATCH_STATUS_IN_STORAGE,
    BATCH_STATUS_IN_TRANSIT,
    BATCH_STATUS_NEW,
)
from common.exception import BatchNotFoundError, ValidationError
from dto.board_dto import BoardQueryDTO, TimelineQueryDTO
from route import batch_bp
from service import batch_service

# -------------------- model 层 --------------------


def test_model_count_by_status(monkeypatch):
    """count_by_status 将数据库分组行聚合为 {status: count} 字典。"""
    monkeypatch.setattr(
        "model.batch_model.execute_query",
        lambda sql, params=(): [
            {"status": BATCH_STATUS_NEW, "count": 2},
            {"status": BATCH_STATUS_IN_STORAGE, "count": 3},
        ],
    )
    from model import batch_model

    result = batch_model.count_by_status()
    assert result == {BATCH_STATUS_NEW: 2, BATCH_STATUS_IN_STORAGE: 3}


def test_model_list_timeline_merges_events(monkeypatch):
    """时间线合并新建与流转事件，映射流转类型到目标状态，按时间升序。"""
    from model import batch_model

    monkeypatch.setattr(
        batch_model,
        "get_batch_by_no",
        lambda no: {
            "batch_no": no,
            "status": BATCH_STATUS_NEW,
            "created_by": "op",
            "created_at": "2026-01-01 08:00:00",
        },
    )
    monkeypatch.setattr(
        batch_model,
        "list_transfers",
        lambda no, start=None, end=None: [
            {
                "operation_type": "inbound",
                "location": "冷库A",
                "operator": "op",
                "vehicle_id": None,
                "created_at": "2026-01-01 09:00:00",
            },
            {
                "operation_type": "outbound",
                "location": "上海",
                "operator": "op",
                "vehicle_id": 9,
                "created_at": "2026-01-01 10:00:00",
            },
        ],
    )
    events = batch_model.list_timeline("B001")
    assert [event["type"] for event in events] == ["new", "inbound", "outbound"]
    assert [event["status"] for event in events] == [
        BATCH_STATUS_NEW,
        BATCH_STATUS_IN_STORAGE,
        BATCH_STATUS_IN_TRANSIT,
    ]
    assert events[2]["vehicle_id"] == 9


def test_model_list_timeline_time_filter(monkeypatch):
    """时间范围过滤：新建事件与流转事件均按闭区间裁剪。"""
    from model import batch_model

    monkeypatch.setattr(
        batch_model,
        "get_batch_by_no",
        lambda no: {
            "batch_no": no,
            "status": BATCH_STATUS_NEW,
            "created_by": "op",
            "created_at": "2026-01-01 08:00:00",
        },
    )
    monkeypatch.setattr(
        batch_model,
        "list_transfers",
        lambda no, start=None, end=None: [
            {
                "operation_type": "inbound",
                "location": "冷库A",
                "operator": "op",
                "vehicle_id": None,
                "created_at": "2026-01-03 09:00:00",
            }
        ],
    )
    events = batch_model.list_timeline(
        "B001", "2026-01-02 00:00:00", "2026-01-04 00:00:00"
    )
    # 新建事件 01-01 早于起始时间被裁剪，仅保留 01-03 的入库事件
    assert [event["type"] for event in events] == ["inbound"]


def test_model_list_timeline_missing_batch(monkeypatch):
    """批次不存在时无新建事件，流转为空，返回空列表。"""
    from model import batch_model

    monkeypatch.setattr(batch_model, "get_batch_by_no", lambda no: None)
    monkeypatch.setattr(
        batch_model, "list_transfers", lambda no, start=None, end=None: []
    )
    assert batch_model.list_timeline("X") == []


# -------------------- service 层 --------------------


def test_status_distribution_fills_all_states(monkeypatch):
    """三态齐全：缺失状态补零，总数按各状态求和。"""
    monkeypatch.setattr(
        "model.batch_model.count_by_status",
        lambda: {BATCH_STATUS_NEW: 2, BATCH_STATUS_IN_TRANSIT: 1},
    )
    result = batch_service.status_distribution()
    assert result["total"] == 3
    assert result["items"] == [
        {"status": BATCH_STATUS_NEW, "count": 2},
        {"status": BATCH_STATUS_IN_STORAGE, "count": 0},
        {"status": BATCH_STATUS_IN_TRANSIT, "count": 1},
    ]


def test_status_distribution_empty(monkeypatch):
    """无批次时三态均为 0，总数 0。"""
    monkeypatch.setattr("model.batch_model.count_by_status", lambda: {})
    result = batch_service.status_distribution()
    assert result["total"] == 0
    assert all(item["count"] == 0 for item in result["items"])


def test_batch_timeline_not_found(monkeypatch):
    """批次不存在 → 3005。"""
    monkeypatch.setattr("model.batch_model.get_batch_by_no", lambda no: None)
    with pytest.raises(BatchNotFoundError) as exc:
        batch_service.batch_timeline("X")
    assert exc.value.code == 3005


def test_batch_timeline_ok(monkeypatch):
    """批次存在 → 返回批次编号与事件列表。"""
    monkeypatch.setattr(
        "model.batch_model.get_batch_by_no", lambda no: {"batch_no": no}
    )
    monkeypatch.setattr(
        "model.batch_model.list_timeline",
        lambda no, start=None, end=None: [{"type": "new", "status": BATCH_STATUS_NEW}],
    )
    result = batch_service.batch_timeline("B001")
    assert result["batch_no"] == "B001"
    assert len(result["events"]) == 1


# -------------------- dto 层 --------------------


def test_board_query_rejects_invalid_status():
    """非法状态 → 1001，不带入数据层。"""
    with pytest.raises(ValidationError) as exc:
        BoardQueryDTO.from_dict({"status": "archived"})
    assert exc.value.code == 1001


def test_board_query_accepts_valid_status():
    """合法三态与空状态均通过校验。"""
    assert BoardQueryDTO.from_dict({"status": BATCH_STATUS_IN_STORAGE}).status == (
        BATCH_STATUS_IN_STORAGE
    )
    assert BoardQueryDTO.from_dict({}).status is None


def test_timeline_query_requires_batch_no():
    """时间线缺批次编号 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        TimelineQueryDTO.from_dict({"start_time": "2026-01-01"})
    assert exc.value.code == 1001


# -------------------- route 层 --------------------


@pytest.fixture
def board_client(monkeypatch):
    """构造仅注册 batch 蓝图的轻量应用，替换权限校验为全角色放行。

    注册与 app.py 一致的 BusinessError 处理器，使参数校验失败按真实响应体
    （code/message/http_status）返回，贴近生产行为。
    """
    from flask import jsonify

    from common.exception import BusinessError

    app = Flask(__name__)
    app.register_blueprint(batch_bp.batch_bp)
    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, roles: {"username": "inspector", "role": "inspector"},
    )

    @app.errorhandler(BusinessError)
    def handle_business_error(error):
        return jsonify(error.to_response()), error.http_status

    app.config["TESTING"] = True
    return app.test_client()


def test_board_summary_route(board_client, monkeypatch):
    """状态分布接口：返回 total/items。"""
    monkeypatch.setattr(
        "service.batch_service.status_distribution",
        lambda: {"total": 1, "items": [{"status": "new", "count": 1}]},
    )
    resp = board_client.get("/api/batches/board/summary")
    assert resp.status_code == 200
    assert resp.get_json()["data"]["total"] == 1


def test_board_list_route_passes_filters(board_client, monkeypatch):
    """看板列表：筛选条件与分页参数正确传给 service。"""
    seen = {}

    def fake_list(filters, page, page_size):
        seen.update({"filters": filters, "page": page, "page_size": page_size})
        return [{"batch_no": "B001", "status": "new"}]

    monkeypatch.setattr("service.batch_service.list_batches", fake_list)
    monkeypatch.setattr("service.batch_service.list_batches_total", lambda filters: 1)
    resp = board_client.get(
        "/api/batches/board/list?status=new&batch_no=B001&page=2&page_size=5"
    )
    body = resp.get_json()
    assert body["data"]["total"] == 1
    assert seen["filters"]["status"] == "new"
    assert seen["filters"]["batch_no"] == "B001"
    assert (seen["page"], seen["page_size"]) == (2, 5)


def test_board_list_route_invalid_status(board_client, monkeypatch):
    """非法状态 → 1001，不触达 service。"""
    monkeypatch.setattr(
        "service.batch_service.list_batches",
        lambda *args: pytest.fail("不应触达 service"),
    )
    resp = board_client.get("/api/batches/board/list?status=archived")
    assert resp.get_json()["code"] == 1001


def test_board_timeline_route(board_client, monkeypatch):
    """时间线接口：批次编号与时间范围传给 service，返回事件列表。"""
    seen = {}

    def fake_timeline(batch_no, start, end):
        seen.update({"batch_no": batch_no, "start": start, "end": end})
        return {"batch_no": batch_no, "events": [{"type": "new"}]}

    monkeypatch.setattr("service.batch_service.batch_timeline", fake_timeline)
    resp = board_client.get(
        "/api/batches/board/timeline?batch_no=B001&start_time=2026-01-01"
    )
    body = resp.get_json()
    assert body["data"]["batch_no"] == "B001"
    assert seen["batch_no"] == "B001"
    assert seen["start"] == "2026-01-01 00:00:00"


def test_board_timeline_route_permission_logged(board_client, monkeypatch):
    """全角色只读：check_permission 以三角色白名单被调用（越权由公共层拦截留日志）。"""
    seen = {}

    def fake_check(token, roles):
        seen["roles"] = roles
        return {"username": "inspector", "role": "inspector"}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    monkeypatch.setattr(
        "service.batch_service.batch_timeline",
        lambda no, start, end: {"batch_no": no, "events": []},
    )
    resp = board_client.get("/api/batches/board/timeline?batch_no=B001")
    assert resp.get_json()["code"] == 0
    assert set(seen["roles"]) == {"admin", "operator", "inspector"}
