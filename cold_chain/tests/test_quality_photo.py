"""质检照片上传模块单元测试（路线 A-3，接口 71/72）。

分层覆盖：
1. dto 层：批次编号必填、check_id 可选正整数、查询筛选归一；
2. service 层：类型白名单（5006）、大小上限（5007）、批次不存在（3005）、
   安全文件名、落盘与元数据存档、查询透传、照片不存在（5008）；
3. route 层：接口 71 上传仅 inspector、接口 72 查询 inspector+admin 白名单、
   参数透传与错误映射。

全程 monkeypatch model 层、配置与文件落盘，不连数据库、不写真文件、不签发 JWT。
不改变质检结论、三态、现有质检接口与表结构。
"""

import io

import pytest
from flask import Flask, jsonify

from common.exception import (
    BatchNotFoundError,
    BusinessError,
    PhotoNotFoundError,
    PhotoTooLargeError,
    PhotoTypeError,
    ValidationError,
)
from dto.quality_photo_dto import PhotoQueryDTO, PhotoUploadDTO
from route import quality_photo_bp
from service import quality_photo_service


class FakeFile:
    """内存文件桩：实现 seek/tell/save，供 service 校验与落盘测试。"""

    def __init__(self, filename, data=b"x" * 100, mimetype="image/jpeg"):
        self.filename = filename
        self.mimetype = mimetype
        self._data = data
        self._pos = 0
        self.saved_to = None

    def seek(self, offset, whence=0):
        self._pos = len(self._data) + offset if whence == 2 else offset

    def tell(self):
        return self._pos

    def save(self, path):
        self.saved_to = path


# -------------------- dto 层 --------------------


def test_upload_dto_requires_batch_no():
    """批次编号缺失 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        PhotoUploadDTO.from_dict({})
    assert exc.value.code == 1001


def test_upload_dto_optional_check_id():
    """check_id 可选，非法（非正整数）→ 1001。"""
    dto = PhotoUploadDTO.from_dict({"batch_no": "B001"})
    assert dto.check_id is None
    with pytest.raises(ValidationError):
        PhotoUploadDTO.from_dict({"batch_no": "B001", "check_id": "abc"})


def test_query_dto_optional_filters():
    """查询筛选可空，合法值归一化。"""
    dto = PhotoQueryDTO.from_dict({})
    assert dto.batch_no is None and dto.check_id is None
    dto2 = PhotoQueryDTO.from_dict({"batch_no": "B001", "check_id": "3"})
    assert dto2.to_filters() == {"batch_no": "B001", "check_id": 3}


# -------------------- service 层 --------------------


def _cfg(allowed=("jpg", "jpeg", "png", "gif", "webp"), max_bytes=1024):
    return {
        "photo_dir": "uploads/quality",
        "max_bytes": max_bytes,
        "allowed_ext": allowed,
    }


def test_validate_file_rejects_bad_type(monkeypatch):
    """危险扩展名（exe）→ 5006。"""
    monkeypatch.setattr(quality_photo_service, "get_upload_config", lambda: _cfg())
    with pytest.raises(PhotoTypeError) as exc:
        quality_photo_service.validate_photo_file(FakeFile("a.exe"))
    assert exc.value.code == 5006


def test_validate_file_rejects_no_file(monkeypatch):
    """无文件 → 5006。"""
    monkeypatch.setattr(quality_photo_service, "get_upload_config", lambda: _cfg())
    with pytest.raises(PhotoTypeError):
        quality_photo_service.validate_photo_file(None)


def test_validate_file_rejects_oversize(monkeypatch):
    """超过大小上限 → 5007。"""
    monkeypatch.setattr(
        quality_photo_service, "get_upload_config", lambda: _cfg(max_bytes=50)
    )
    with pytest.raises(PhotoTooLargeError) as exc:
        quality_photo_service.validate_photo_file(FakeFile("a.png", data=b"x" * 100))
    assert exc.value.code == 5007


def test_validate_file_ok(monkeypatch):
    """合法 jpg 返回扩展名与字节数。"""
    monkeypatch.setattr(quality_photo_service, "get_upload_config", lambda: _cfg())
    ext, size = quality_photo_service.validate_photo_file(
        FakeFile("photo.JPG", data=b"x" * 100)
    )
    assert ext == "jpg"
    assert size == 100


def test_save_photo_batch_not_found(monkeypatch, tmp_path):
    """批次不存在 → 3005，不落盘。"""
    monkeypatch.setattr(quality_photo_service, "get_upload_config", lambda: _cfg())
    monkeypatch.setattr("model.batch_model.get_batch_by_no", lambda no: None)
    with pytest.raises(BatchNotFoundError) as exc:
        quality_photo_service.save_photo(
            {"batch_no": "X"}, FakeFile("a.jpg"), "inspector01"
        )
    assert exc.value.code == 3005


def test_save_photo_success(monkeypatch, tmp_path):
    """上传成功：安全文件名落盘 + 元数据存档，返回字段完整。"""
    monkeypatch.setattr(quality_photo_service, "get_upload_config", lambda: _cfg())
    monkeypatch.setattr(quality_photo_service, "_resolve_upload_dir", lambda: tmp_path)
    monkeypatch.setattr(
        "model.batch_model.get_batch_by_no", lambda no: {"batch_no": no}
    )
    seen = {}

    def fake_insert(data):
        seen["data"] = data
        return 1

    monkeypatch.setattr("model.quality_photo_model.insert_photo", fake_insert)
    monkeypatch.setattr(quality_photo_service, "write_log", lambda *a: None)

    f = FakeFile("../../evil.jpg", data=b"x" * 100)
    result = quality_photo_service.save_photo(
        {"batch_no": "B001", "check_id": "5"}, f, "inspector01"
    )
    assert result["batch_no"] == "B001"
    assert result["check_id"] == 5
    # 安全文件名：uuid.扩展名，不含原始路径片段
    assert result["file_name"].endswith(".jpg")
    assert "evil" not in result["file_name"]
    assert ".." not in result["file_name"]
    assert f.saved_to.endswith(result["file_name"])
    assert seen["data"]["uploader"] == "inspector01"
    assert seen["data"]["size_bytes"] == 100


def test_list_photos_passes_filters(monkeypatch):
    """查询条件与分页透传 model。"""
    seen = {}

    def fake_list(filters, page, page_size):
        seen.update(filters=filters, page=page, page_size=page_size)
        return [{"id": 1}]

    monkeypatch.setattr("model.quality_photo_model.list_photos", fake_list)
    monkeypatch.setattr("model.quality_photo_model.list_photos_total", lambda f: 1)
    quality_photo_service.list_photos({"batch_no": "B001"}, 2, 5)
    assert seen["filters"]["batch_no"] == "B001"
    assert (seen["page"], seen["page_size"]) == (2, 5)


def test_get_photo_not_found(monkeypatch):
    """照片不存在 → 5008。"""
    monkeypatch.setattr("model.quality_photo_model.get_photo_by_id", lambda i: None)
    with pytest.raises(PhotoNotFoundError) as exc:
        quality_photo_service.get_photo(999)
    assert exc.value.code == 5008


# -------------------- route 层 --------------------


@pytest.fixture
def photo_client(monkeypatch):
    """仅注册照片蓝图的轻量应用，替换权限校验为放行并记录 roles。"""
    app = Flask(__name__)
    app.register_blueprint(quality_photo_bp.quality_photo_bp)
    seen = {}

    def fake_check(token, roles):
        seen["roles"] = roles
        return {"username": "inspector01", "role": "inspector"}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)

    @app.errorhandler(BusinessError)
    def handle_business_error(error):
        return jsonify(error.to_response()), error.http_status

    app.config["TESTING"] = True
    app._seen = seen
    return app.test_client(), seen


def test_upload_route_success(photo_client, monkeypatch):
    """接口 71：multipart 上传成功，权限白名单仅 inspector。"""
    client, seen = photo_client
    monkeypatch.setattr(
        "service.quality_photo_service.save_photo",
        lambda form, file, uploader: {
            "batch_no": form.get("batch_no"),
            "file_name": "x.jpg",
            "uploader": uploader,
        },
    )
    resp = client.post(
        "/api/quality-photos",
        data={"batch_no": "B001", "file": (io.BytesIO(b"x" * 10), "a.jpg")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    assert resp.get_json()["data"]["batch_no"] == "B001"
    assert seen["roles"] == ["inspector"]


def test_upload_route_type_error(photo_client, monkeypatch):
    """接口 71：service 抛 5006 映射为 400。"""
    client, _ = photo_client

    def boom(form, file, uploader):
        raise PhotoTypeError()

    monkeypatch.setattr("service.quality_photo_service.save_photo", boom)
    resp = client.post(
        "/api/quality-photos",
        data={"batch_no": "B001", "file": (io.BytesIO(b"x"), "a.exe")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 5006


def test_list_route_reader_whitelist(photo_client, monkeypatch):
    """接口 72：查询白名单 inspector+admin，参数分页透传。"""
    client, seen = photo_client
    seen_payload = {}

    def fake_list(args, page, page_size):
        seen_payload.update(args=dict(args), page=page, page_size=page_size)
        return [{"id": 1}]

    monkeypatch.setattr("service.quality_photo_service.list_photos", fake_list)
    monkeypatch.setattr("service.quality_photo_service.list_photos_total", lambda a: 1)
    resp = client.get("/api/quality-photos?batch_no=B001&page=2&page_size=5")
    assert resp.status_code == 200
    assert resp.get_json()["data"]["total"] == 1
    assert set(seen["roles"]) == {"inspector", "admin"}
    assert seen_payload["args"]["batch_no"] == "B001"
    assert (seen_payload["page"], seen_payload["page_size"]) == (2, 5)


def test_list_route_total_map(photo_client, monkeypatch):
    """接口 72：service 抛参数校验错误（1001）按统一映射返回。"""
    client, _ = photo_client

    def boom(*a):
        raise ValidationError()

    monkeypatch.setattr("service.quality_photo_service.list_photos", boom)
    resp = client.get("/api/quality-photos?check_id=abc")
    assert resp.get_json()["code"] == 1001
