/**
 * 请求模块内部健壮性校验（纯函数，不依赖 uni，便于单测）。
 *
 * 职责：
 * 1. 参数合法性 / 判空 / 类型校验，杜绝非法入参引发 TypeError 中断流程；
 * 2. HTTP 4xx / 5xx 状态分流映射为统一业务错误码，状态兜底；
 * 3. 后端响应安全解析、非空与字段存在性判断，防止解析失败内部报错；
 * 4. 超时熔断状态机：连续网络/5xx 失败达到阈值后冷却，避免持续等待卡死。
 */

export const ALLOWED_METHODS = ["GET", "POST", "PUT", "DELETE"];
export const DEFAULT_TIMEOUT_MS = 8000;
export const CIRCUIT_FAIL_THRESHOLD = 5;
export const CIRCUIT_COOLDOWN_MS = 15000;

/** 类型判断辅助 */
function is_plain_object(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

/** 内部统一错误对象：保证结构稳定，页面 catch 可安全读取 code/message */
export function make_error(code, message, http_status) {
  return {
    code: typeof code === "number" ? code : -1,
    message: String(message || "请求异常，请稍后重试"),
    http_status: typeof http_status === "number" ? http_status : 0,
  };
}

/** 规范化服务地址：仅允许 http(s)，否则返回空串 */
export function normalize_base_url(raw) {
  const text = String(raw === undefined || raw === null ? "" : raw).trim();
  if (!/^https?:\/\/[^\s/]+/i.test(text)) {
    return "";
  }
  return text.replace(/\/+$/, "");
}

/**
 * 请求参数合法性 / 判空 / 类型校验。
 * 返回 { ok:true } 或 { ok:false, error }，绝不抛异常。
 */
export function validate_args(method, path, data, query, base_url) {
  const upper = String(method === undefined || method === null ? "" : method).toUpperCase();
  if (ALLOWED_METHODS.indexOf(upper) === -1) {
    return { ok: false, error: make_error(-1, "非法请求方法") };
  }
  if (typeof path !== "string" || path.trim() === "" || path.charAt(0) !== "/") {
    return { ok: false, error: make_error(-1, "非法请求路径") };
  }
  if (data !== undefined && data !== null && typeof data !== "object" && typeof data !== "string") {
    return { ok: false, error: make_error(-1, "请求体类型非法") };
  }
  if (query !== undefined && query !== null && !is_plain_object(query)) {
    return { ok: false, error: make_error(-1, "查询参数类型非法") };
  }
  if (!normalize_base_url(base_url)) {
    return { ok: false, error: make_error(-1, "服务地址非法或未配置") };
  }
  return { ok: true, method: upper };
}

/** 查询串构造：判空、跳过空值、安全编码，非法入参返回空串 */
export function normalize_query(query) {
  if (!is_plain_object(query)) {
    return "";
  }
  const parts = [];
  Object.keys(query).forEach(function (key) {
    const value = query[key];
    if (value === undefined || value === null || value === "") {
      return;
    }
    try {
      parts.push(encodeURIComponent(key) + "=" + encodeURIComponent(String(value)));
    } catch (e) {
      /* 单个参数编码失败不影响其余参数 */
    }
  });
  return parts.length ? "?" + parts.join("&") : "";
}

/** HTTP 状态码分流：非 2xx 映射为统一错误码；2xx 返回 null */
export function classify_http_status(status_code) {
  const status = Number(status_code);
  if (!isFinite(status) || status < 200 || status >= 300) {
    if (status === 401) {
      return make_error(1002, "登录状态已失效，请重新登录", status);
    }
    if (status === 403) {
      return make_error(1003, "权限不足", status);
    }
    if (status === 429) {
      return make_error(1006, "请求过于频繁，请稍后重试", status);
    }
    if (status >= 500 || status === 0) {
      return make_error(1005, "服务端暂时不可用，请稍后重试", status);
    }
    return make_error(1004, "请求资源不可用（" + (status || "无响应") + "）", status);
  }
  return null;
}

/** 安全解析响应体：字符串尝试 JSON.parse，异常或空值兜底 {}，不抛异常 */
export function parse_body(raw) {
  if (raw === undefined || raw === null || raw === "") {
    return {};
  }
  if (typeof raw === "string") {
    try {
      const parsed = JSON.parse(raw);
      return is_plain_object(parsed) ? parsed : {};
    } catch (e) {
      return {};
    }
  }
  return is_plain_object(raw) ? raw : {};
}

/**
 * 统一解析后端响应：非空校验 + 字段存在性判断 + 业务 code 分流。
 * 返回 { ok:true, data } 或 { ok:false, error }，绝不抛异常。
 */
export function normalize_response(raw_body, http_status) {
  const status_err = classify_http_status(http_status);
  const body = parse_body(raw_body);
  if (!is_plain_object(body) || Object.keys(body).length === 0) {
    return { ok: false, error: status_err || make_error(-1, "响应内容为空或格式错误", http_status) };
  }
  const code = body.code;
  if (typeof code !== "number") {
    return { ok: false, error: status_err || make_error(-1, "响应缺少有效业务码", http_status) };
  }
  if (code === 0) {
    // 字段存在性兜底：data 缺失时返回空对象，避免页面读取 data.list 抛内部错误
    const data = body.data === undefined || body.data === null ? {} : body.data;
    return { ok: true, data: data };
  }
  const message = typeof body.message === "string" && body.message ? body.message : "操作失败";
  return { ok: false, error: make_error(code, message, http_status) };
}

/** 超时熔断状态机：连续失败达阈值后进入冷却，冷却期内直接短路返回兜底 */
export function create_circuit(options) {
  const cfg = options || {};
  const threshold = typeof cfg.threshold === "number" ? cfg.threshold : CIRCUIT_FAIL_THRESHOLD;
  const cooldown = typeof cfg.cooldown === "number" ? cfg.cooldown : CIRCUIT_COOLDOWN_MS;
  const now_fn = typeof cfg.now === "function" ? cfg.now : function () { return Date.now(); };
  let failures = 0;
  let opened_until = 0;

  return {
    allow: function () {
      if (opened_until > 0 && now_fn() < opened_until) {
        return false;
      }
      if (opened_until > 0 && now_fn() >= opened_until) {
        // 冷却结束，进入半开状态，放行一次探测
        opened_until = 0;
        failures = 0;
      }
      return true;
    },
    record_success: function () {
      failures = 0;
      opened_until = 0;
    },
    record_failure: function () {
      failures += 1;
      if (failures >= threshold) {
        opened_until = now_fn() + cooldown;
      }
    },
    state: function () {
      return { failures: failures, opened: opened_until > now_fn(), opened_until: opened_until };
    },
  };
}
