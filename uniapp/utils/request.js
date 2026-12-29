/**
 * 统一请求层：封装 uni.request，注入 token，按业务 code 分流。
 *
 * 内部健壮性（request-guard.js 纯函数）：
 * - 参数合法性 / 判空 / 类型校验；
 * - 捕获网络异常、超时、4xx、5xx，内部做分支分流与状态兜底，不向上抛出中断流程；
 * - 后端返回数据非空校验、字段存在性判断，防止解析失败引发内部报错；
 * - 超时熔断（连续失败达阈值后冷却），避免持续等待卡死。
 *
 * 口径不变：code=0 返回 data；1002 清会话跳登录；其余业务错误由页面 catch 归一化对象提示。
 * Web 镜像版：服务地址内置于打包配置（capacitor.config.json appServerUrl），
 * 编译时注入 utils/config.js 的 BUILTIN_BASE_URL，用户无需手动填写。
 */

import { BUILTIN_BASE_URL } from "./config.js";
import {
  DEFAULT_TIMEOUT_MS,
  make_error,
  normalize_base_url,
  normalize_query,
  normalize_response,
  validate_args,
  create_circuit,
} from "./request-guard.js";

const TOKEN_KEY = "cc_token";
const USER_KEY = "cc_user";
const circuit = create_circuit();

export function get_token() {
  try {
    return uni.getStorageSync(TOKEN_KEY) || "";
  } catch (e) {
    return "";
  }
}

export function get_user() {
  try {
    const raw = uni.getStorageSync(USER_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch (e) {
    return {};
  }
}

export function set_session(token, user) {
  try {
    uni.setStorageSync(TOKEN_KEY, String(token || ""));
    uni.setStorageSync(USER_KEY, JSON.stringify(user || {}));
  } catch (e) {
    /* 本地存储不可用时静默降级，不中断登录流程 */
  }
}

export function clear_session() {
  try {
    uni.removeStorageSync(TOKEN_KEY);
    uni.removeStorageSync(USER_KEY);
  } catch (e) {
    /* ignore */
  }
}

/** 读取内置服务地址（打包配置注入，用户无需填写）。 */
export function get_base_url() {
  return normalize_base_url(BUILTIN_BASE_URL);
}

function redirect_login() {
  clear_session();
  try {
    const pages = getCurrentPages();
    const current = pages.length ? pages[pages.length - 1].route : "";
    if (current && current.indexOf("login") === -1) {
      uni.reLaunch({ url: "/pages/login/login" });
    }
  } catch (e) {
    /* ignore */
  }
}

/**
 * 统一请求入口：任何参数/网络/超时/状态/解析异常均在内部兜底为归一化错误对象，
 * 永不向上抛出未捕获异常中断业务流程。
 */
export function request(method, path, data, query) {
  return new Promise(function (resolve, reject) {
    // 1) 参数合法性 / 判空 / 类型校验
    const valid = validate_args(method, path, data, query, get_base_url());
    if (!valid.ok) {
      reject(valid.error);
      return;
    }
    // 2) 超时熔断：冷却期内直接短路返回兜底，避免持续等待卡死
    if (!circuit.allow()) {
      reject(make_error(1005, "服务暂时不可用，已触发熔断保护，请稍后重试", 0));
      return;
    }

    const header = { "Content-Type": "application/json" };
    const token = get_token();
    if (token) {
      header.Authorization = "Bearer " + token;
    }
    const url = get_base_url() + "/api" + path + normalize_query(query);
    let settled = false;
    function finish(fn, value) {
      if (settled) {
        return;
      }
      settled = true;
      if (timer) {
        clearTimeout(timer);
      }
      fn(value);
    }
    // 3) 超时熔断兜底：原生 timeout 之外再加定时器，防止 WebView 不触发超时回调
    const timer = setTimeout(function () {
      circuit.record_failure();
      finish(reject, make_error(-1, "请求超时，请稍后重试", 0));
    }, DEFAULT_TIMEOUT_MS);

    try {
      uni.request({
        url: url,
        method: valid.method,
        data: data,
        header: header,
        timeout: DEFAULT_TIMEOUT_MS,
        success: function (res) {
          const result = normalize_response(res && res.data, res && res.statusCode);
          if (result.ok) {
            circuit.record_success();
            finish(resolve, result.data);
            return;
          }
          // 仅网络/5xx/无响应计入熔断，业务码错误（如 2001/1003）不计入
          const code = result.error.code;
          if (code === 1005 || code === 1004 || code === -1) {
            circuit.record_failure();
          }
          if (code === 1002) {
            redirect_login();
          }
          finish(reject, result.error);
        },
        fail: function (err) {
          circuit.record_failure();
          const msg = err && err.errMsg && /timeout/i.test(err.errMsg)
            ? "请求超时，请稍后重试"
            : "网络异常，请检查服务是否可用";
          finish(reject, make_error(-1, msg, 0));
        },
      });
    } catch (e) {
      // 4) 同步异常兜底（如 uni.request 不可用）
      circuit.record_failure();
      finish(reject, make_error(-1, "请求发起失败，请稍后重试", 0));
    }
  });
}

/**
 * 文件上传：uni.uploadFile 响应 data 为字符串，内部安全解析与分支兜底，口径同 request()。
 */
export function upload(path, filePath, formData, name) {
  return new Promise(function (resolve, reject) {
    const base = get_base_url();
    if (!base || typeof path !== "string" || path.charAt(0) !== "/" || !filePath) {
      reject(make_error(-1, "上传参数非法"));
      return;
    }
    if (!circuit.allow()) {
      reject(make_error(1005, "服务暂时不可用，已触发熔断保护，请稍后重试", 0));
      return;
    }
    const header = {};
    const token = get_token();
    if (token) {
      header.Authorization = "Bearer " + token;
    }
    let settled = false;
    function finish(fn, value) {
      if (settled) {
        return;
      }
      settled = true;
      if (timer) {
        clearTimeout(timer);
      }
      fn(value);
    }
    const timer = setTimeout(function () {
      circuit.record_failure();
      finish(reject, make_error(-1, "上传超时，请稍后重试", 0));
    }, DEFAULT_TIMEOUT_MS);

    try {
      uni.uploadFile({
        url: base + "/api" + path,
        filePath: filePath,
        name: name || "file",
        formData: formData && typeof formData === "object" ? formData : {},
        header: header,
        timeout: DEFAULT_TIMEOUT_MS,
        success: function (res) {
          const result = normalize_response(res && res.data, res && res.statusCode);
          if (result.ok) {
            circuit.record_success();
            finish(resolve, result.data);
            return;
          }
          const code = result.error.code;
          if (code === 1005 || code === 1004 || code === -1) {
            circuit.record_failure();
          }
          if (code === 1002) {
            redirect_login();
          }
          finish(reject, result.error);
        },
        fail: function () {
          circuit.record_failure();
          finish(reject, make_error(-1, "网络异常，上传失败"));
        },
      });
    } catch (e) {
      circuit.record_failure();
      finish(reject, make_error(-1, "上传发起失败，请稍后重试"));
    }
  });
}

/**
 * 二进制下载（CSV 报表 / PDF 报告）：与 Web 端 window.api.download 口径一致。
 * 携带 Bearer token 请求二进制内容，按 Content-Disposition 文件名触发浏览器/WebView 下载；
 * 后端返回 JSON 业务错误时解析为统一错误对象拒绝。
 */
export function download_file(path, query, fallback_name) {
  return new Promise(function (resolve, reject) {
    const base = get_base_url();
    if (!base || typeof path !== "string" || path.charAt(0) !== "/") {
      reject(make_error(-1, "下载参数非法", 0));
      return;
    }
    if (typeof fetch !== "function") {
      reject(make_error(-1, "当前环境不支持文件下载，请在电脑端导出", 0));
      return;
    }
    const token = get_token();
    const headers = {};
    if (token) {
      headers.Authorization = "Bearer " + token;
    }
    fetch(base + "/api" + path + normalize_query(query), { headers: headers })
      .then(function (resp) {
        const content_type = (resp.headers && resp.headers.get("Content-Type")) || "";
        const is_file =
          content_type.indexOf("text/csv") !== -1 ||
          content_type.indexOf("application/pdf") !== -1 ||
          content_type.indexOf("application/octet-stream") !== -1;
        if (!is_file) {
          return resp
            .json()
            .then(function (body) {
              const err = make_error(
                body && body.code != null ? body.code : -1,
                (body && body.message) || "导出失败",
                resp.status
              );
              if (err.code === 1002) {
                redirect_login();
              }
              throw err;
            })
            .catch(function (e) {
              if (e && e.code !== undefined) {
                throw e;
              }
              throw make_error(-1, "导出失败", resp.status);
            });
        }
        let name = fallback_name || "report";
        const matched = /filename="?([^";]+)"?/.exec(
          (resp.headers && resp.headers.get("Content-Disposition")) || ""
        );
        if (matched && matched[1]) {
          try {
            name = decodeURIComponent(matched[1]);
          } catch (e) {
            name = matched[1];
          }
        }
        return resp.blob().then(function (blob) {
          const url = window.URL.createObjectURL(blob);
          const link = document.createElement("a");
          link.href = url;
          link.download = name;
          document.body.appendChild(link);
          link.click();
          document.body.removeChild(link);
          setTimeout(function () {
            window.URL.revokeObjectURL(url);
          }, 1000);
          return { filename: name };
        });
      })
      .then(resolve)
      .catch(reject);
  });
}

export const api = {
  get: (path, query) => request("GET", path, undefined, query),
  post: (path, data) => request("POST", path, data),
  put: (path, data) => request("PUT", path, data),
  upload: (path, filePath, formData, name) =>
    upload(path, filePath, formData, name),
  download: (path, query, fallback_name) =>
    download_file(path, query, fallback_name),
};
