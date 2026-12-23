/**
 * 统一请求层：封装 uni.request，注入 token，按业务 code 分流。
 * 与 Web 端 request.js 口径一致：code=0 返回 data；1002 清会话跳登录；其余抛错。
 *
 * 移动端只对接 Flask Web 后端接口：服务器地址保存在本地存储 cc_base_url
 * （登录页填写并校验），所有请求拼接为 <服务器地址>/api/<path>。
 */

const BASE_URL_KEY = "cc_base_url";
const TOKEN_KEY = "cc_token";
const USER_KEY = "cc_user";

export function get_token() {
  return uni.getStorageSync(TOKEN_KEY) || "";
}

export function get_user() {
  try {
    const raw = uni.getStorageSync(USER_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch (e) {
    return {};
  }
}

export function set_session(token, user) {
  uni.setStorageSync(TOKEN_KEY, token);
  uni.setStorageSync(USER_KEY, JSON.stringify(user || {}));
}

export function clear_session() {
  uni.removeStorageSync(TOKEN_KEY);
  uni.removeStorageSync(USER_KEY);
}

/** 规范化服务器地址：空值返回空串，补齐 http:// 并去掉末尾斜杠。 */
export function normalize_base_url(raw) {
  let text = String(raw || "").trim();
  if (!text) {
    return "";
  }
  if (!/^https?:\/\//i.test(text)) {
    text = "http://" + text;
  }
  return text.replace(/\/+$/, "");
}

/** 读取已保存的 Flask 后端服务器地址（未设置返回空串）。 */
export function get_base_url() {
  return normalize_base_url(uni.getStorageSync(BASE_URL_KEY) || "");
}

/** 保存服务器地址到本地存储；传空值则清除。返回规范化后的地址。 */
export function set_base_url(raw) {
  const text = normalize_base_url(raw);
  if (text) {
    uni.setStorageSync(BASE_URL_KEY, text);
  } else {
    uni.removeStorageSync(BASE_URL_KEY);
  }
  return text;
}

function build_query(query) {
  if (!query) {
    return "";
  }
  const parts = [];
  Object.keys(query).forEach((key) => {
    const value = query[key];
    if (value === undefined || value === null || value === "") {
      return;
    }
    parts.push(encodeURIComponent(key) + "=" + encodeURIComponent(value));
  });
  return parts.length ? "?" + parts.join("&") : "";
}

function redirect_login() {
  clear_session();
  const pages = getCurrentPages();
  const current = pages.length ? pages[pages.length - 1].route : "";
  if (current && current.indexOf("login") === -1) {
    uni.reLaunch({ url: "/pages/login/login" });
  }
}

export function request(method, path, data, query) {
  return new Promise((resolve, reject) => {
    const header = { "Content-Type": "application/json" };
    const token = get_token();
    if (token) {
      header.Authorization = "Bearer " + token;
    }
    uni.request({
      url: get_base_url() + "/api" + path + build_query(query),
      method,
      data,
      header,
      success(res) {
        const body = res.data || {};
        if (body.code === 0) {
          resolve(body.data);
          return;
        }
        if (body.code === 1002) {
          redirect_login();
        }
        reject(body);
      },
      fail() {
        reject({ code: -1, message: "网络异常，请检查服务器地址与后端服务是否可用" });
      },
    });
  });
}

/**
 * 文件上传：uni.uploadFile 响应 data 为字符串，需按业务 code 分流。
 * 与 request() 口径一致：code=0 返回 data，1002 清会话跳登录，其余抛错。
 * filePath 为本地临时文件路径，formData 为附加表单字段（如 batch_no）。
 */
export function upload(path, filePath, formData, name) {
  return new Promise((resolve, reject) => {
    const header = {};
    const token = get_token();
    if (token) {
      header.Authorization = "Bearer " + token;
    }
    uni.uploadFile({
      url: get_base_url() + "/api" + path,
      filePath,
      name: name || "file",
      formData: formData || {},
      header,
      success(res) {
        let body = {};
        try {
          body = typeof res.data === "string" ? JSON.parse(res.data) : res.data || {};
        } catch (e) {
          reject({ code: -1, message: "上传响应解析失败" });
          return;
        }
        if (body.code === 0) {
          resolve(body.data);
          return;
        }
        if (body.code === 1002) {
          redirect_login();
        }
        reject(body);
      },
      fail() {
        reject({ code: -1, message: "网络异常，上传失败" });
      },
    });
  });
}

export const api = {
  get: (path, query) => request("GET", path, undefined, query),
  post: (path, data) => request("POST", path, data),
  put: (path, data) => request("PUT", path, data),
  upload: (path, filePath, formData, name) =>
    upload(path, filePath, formData, name),
};
