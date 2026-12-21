/**
 * 质检照片上传纯函数工具（与页面解耦，便于 Node 单测）。
 *
 * 不调用 uni / api，不发起请求；只负责表单构造、URL 拼装与扩展名前置校验。
 * 真正的类型/大小校验以后端为准（5006/5007），前端仅做体验层预校验。
 */

/** 默认允许扩展名，与后端 config 的 allowed_ext 默认值一致。 */
export const DEFAULT_ALLOWED_EXT = ["jpg", "jpeg", "png", "gif", "webp"];

/**
 * 构造上传表单字段。checkId 为空时不带该字段，避免后端收到 "undefined"。
 */
export function buildPhotoForm(batchNo, checkId) {
  const form = { batch_no: batchNo || "" };
  if (checkId !== undefined && checkId !== null && checkId !== "") {
    form.check_id = String(checkId);
  }
  return form;
}

/** 取文件名小写扩展名（不含点），无扩展名返回空串。 */
export function fileExt(filename) {
  if (!filename || filename.indexOf(".") === -1) {
    return "";
  }
  return filename.split(".").pop().toLowerCase();
}

/**
 * 前端扩展名前置校验；允许集合默认取 DEFAULT_ALLOWED_EXT。
 * 仅体验层拦截，后端仍以白名单为准。
 */
export function isSupportedExt(filename, allowed) {
  const list = allowed || DEFAULT_ALLOWED_EXT;
  return list.indexOf(fileExt(filename)) !== -1;
}

/**
 * 由后端返回的 file_path 拼出静态访问 URL。
 * 后端 file_path 形如 "uploads/quality/<safe_name>"；静态路由为
 * "/uploads/quality/<safe_name>"。仅取最后一段文件名，避免路径穿越。
 * baseUrl 为空时返回根相对路径。
 */
export function photoUrl(filePath, baseUrl) {
  if (!filePath) {
    return "";
  }
  const name = String(filePath).split("/").pop().split("\\").pop();
  const path = "/uploads/quality/" + name;
  return (baseUrl || "") + path;
}
