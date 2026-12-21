"""质检照片服务：类型/大小校验、安全落盘、元数据存档与查询。

安全约束：
1. 扩展名白名单（配置），拒绝可执行文件等危险类型，抛 5006；
2. 单文件大小上限（配置），超限抛 5007；
3. 文件名由 uuid 重新生成，绝不使用客户端原始文件名做路径，防路径穿越；
4. 落盘目录相对项目根、由配置提供，不硬编码本机绝对路径。

照片不属于独立流转业务，不改变质检结论、不改三态、不改现有质检接口。
"""

import uuid
from pathlib import Path

from common.exception import (
    BatchNotFoundError,
    PhotoNotFoundError,
    PhotoTooLargeError,
    PhotoTypeError,
)
from config.config import BASE_DIR, get_upload_config
from dto.quality_photo_dto import PhotoQueryDTO, PhotoUploadDTO
from model import batch_model, quality_photo_model
from service.log_service import write_log


def _resolve_upload_dir():
    """解析落盘目录绝对路径：配置相对路径基于项目根，绝对路径直接用。"""
    configured = Path(get_upload_config()["photo_dir"])
    return configured if configured.is_absolute() else BASE_DIR / configured


def _allowed_ext():
    """返回小写扩展名白名单集合。"""
    return {ext.lower() for ext in get_upload_config()["allowed_ext"]}


def _file_ext(filename):
    """从客户端文件名取小写扩展名（不含点），无扩展名返回空串。"""
    if not filename or "." not in filename:
        return ""
    return filename.rsplit(".", 1)[-1].lower()


def validate_photo_file(file_storage):
    """校验文件类型与大小，返回安全扩展名；非法抛 5006/5007。

    大小通过 seek/tell 读取实际字节数，不信任客户端 Content-Length。
    """
    if file_storage is None or not getattr(file_storage, "filename", None):
        raise PhotoTypeError()

    ext = _file_ext(file_storage.filename)
    if ext not in _allowed_ext():
        raise PhotoTypeError()

    max_bytes = get_upload_config()["max_bytes"]
    try:
        file_storage.seek(0, 2)
        size = file_storage.tell()
        file_storage.seek(0)
    except (OSError, ValueError):
        # 无法读取流大小时按超限处理，避免落盘未知大小文件
        raise PhotoTooLargeError()
    if size <= 0 or size > max_bytes:
        raise PhotoTooLargeError()
    return ext, size


def save_photo(form, file_storage, uploader):
    """上传质检照片：校验 → 安全落盘 → 元数据存档，返回记录字典。

    批次不存在抛 3005（与批次详情口径一致）；文件非法抛 5006/5007。
    """
    dto = PhotoUploadDTO.from_dict(form)
    if not batch_model.get_batch_by_no(dto.batch_no):
        raise BatchNotFoundError()

    ext, size = validate_photo_file(file_storage)
    mime_type = getattr(file_storage, "mimetype", None) or ""

    # 安全文件名：uuid 随机，绝不使用客户端原始文件名参与路径
    safe_name = uuid.uuid4().hex + "." + ext
    relative_path = Path(get_upload_config()["photo_dir"]) / safe_name
    target_dir = _resolve_upload_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    file_storage.save(str(target_dir / safe_name))

    payload = {
        "batch_no": dto.batch_no,
        "check_id": dto.check_id,
        "file_name": safe_name,
        "file_path": str(relative_path).replace("\\", "/"),
        "mime_type": mime_type,
        "size_bytes": size,
        "uploader": uploader,
    }
    quality_photo_model.insert_photo(payload)
    write_log(uploader, "upload_quality_photo", dto.batch_no, safe_name)
    return payload


def list_photos(args, page, page_size):
    """照片查询：筛选校验后分页。"""
    dto = PhotoQueryDTO.from_dict(args)
    return quality_photo_model.list_photos(dto.to_filters(), page, page_size)


def list_photos_total(args):
    """照片总数，供分页控件使用。"""
    dto = PhotoQueryDTO.from_dict(args)
    return quality_photo_model.list_photos_total(dto.to_filters())


def get_photo(photo_id):
    """按主键查询照片元数据；不存在抛 5008。"""
    record = quality_photo_model.get_photo_by_id(photo_id)
    if not record:
        raise PhotoNotFoundError()
    return record
