/**
 * 统一请求层：封装 uni.request，注入 token，按业务 code 分流。
 * 与 Web 端 request.js 口径一致：code=0 返回 data；1002 清会话跳登录；其余抛错。
 */

const BASE_URL = ""; // 演示环境与后端同域；分域部署时在此填写网关地址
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
      url: BASE_URL + "/api" + path + build_query(query),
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
        reject({ code: -1, message: "网络异常，请检查服务是否启动" });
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
      url: BASE_URL + "/api" + path,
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
