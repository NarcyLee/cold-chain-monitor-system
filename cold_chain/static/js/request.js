/**
 * 统一请求层：封装 fetch，注入 token，按业务 code 分流。
 * - code=0：返回 data；
 * - code=1002：清除会话并跳转登录页；
 * - 其余：抛出包含 code/message 的错误，由调用方提示 message。
 */
(function (window) {
  "use strict";

  var TOKEN_KEY = "cc_token";
  var USER_KEY = "cc_user";

  function get_token() {
    return window.localStorage.getItem(TOKEN_KEY) || "";
  }

  function get_user() {
    try {
      return JSON.parse(window.localStorage.getItem(USER_KEY) || "{}");
    } catch {
      return {};
    }
  }

  function set_session(token, user) {
    window.localStorage.setItem(TOKEN_KEY, token);
    window.localStorage.setItem(USER_KEY, JSON.stringify(user || {}));
  }

  function clear_session() {
    window.localStorage.removeItem(TOKEN_KEY);
    window.localStorage.removeItem(USER_KEY);
  }

  function redirect_login() {
    clear_session();
    if (window.location.pathname !== "/login") {
      window.location.href = "/login";
    }
  }

  function build_query(query) {
    if (!query) {
      return "";
    }
    var parts = [];
    Object.keys(query).forEach(function (key) {
      var value = query[key];
      if (value === undefined || value === null || value === "") {
        return;
      }
      parts.push(encodeURIComponent(key) + "=" + encodeURIComponent(value));
    });
    return parts.length ? "?" + parts.join("&") : "";
  }

  async function request(method, path, body, query) {
    var headers = { "Content-Type": "application/json" };
    var token = get_token();
    if (token) {
      headers.Authorization = "Bearer " + token;
    }
    var options = { method: method, headers: headers };
    if (body !== undefined && body !== null) {
      options.body = JSON.stringify(body);
    }

    var resp;
    try {
      resp = await window.fetch("/api" + path + build_query(query), options);
    } catch {
      throw { code: -1, message: "网络异常，请确认后端服务已启动" };
    }

    var data;
    try {
      data = await resp.json();
    } catch {
      throw { code: -1, message: "响应解析失败" };
    }

    if (data.code === 0) {
      return data.data;
    }
    if (data.code === 1002) {
      redirect_login();
    }
    throw data;
  }

  function parse_filename(disposition) {
    var matched = /filename="?([^";]+)"?/.exec(disposition || "");
    return matched ? matched[1] : "report";
  }

  /**
   * 下载二进制文件（如 CSV 报表）：
   * 正常时按 Content-Disposition 触发浏览器保存；后端返回 JSON 业务错误时
   * 解析出 code/message 抛出，由调用方提示。
   */
  async function download(path, query) {
    var headers = {};
    var token = get_token();
    if (token) {
      headers.Authorization = "Bearer " + token;
    }
    var resp;
    try {
      resp = await window.fetch("/api" + path + build_query(query), {
        headers: headers,
      });
    } catch {
      throw { code: -1, message: "网络异常，请确认后端服务已启动" };
    }

    var content_type = resp.headers.get("Content-Type") || "";
    // 支持两类二进制下载：CSV 汇总报表与 PDF 质检报告；其余按业务错误解析
    var is_download =
      content_type.indexOf("text/csv") !== -1 ||
      content_type.indexOf("application/pdf") !== -1;
    if (!is_download) {
      var error_data;
      try {
        error_data = await resp.json();
      } catch {
        throw { code: -1, message: "导出失败" };
      }
      if (error_data.code === 1002) {
        redirect_login();
      }
      throw error_data;
    }

    var blob = await resp.blob();
    var url = window.URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = parse_filename(resp.headers.get("Content-Disposition"));
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  }

  /**
   * 文件上传（头像/照片）：FormData 自动带 multipart 边界，不能手动设置 Content-Type。
   * 响应仍按统一 code 分流：0 返回 data，1002 清会话跳登录，其余抛业务错误。
   */
  async function upload(path, form_data) {
    var headers = {};
    var token = get_token();
    if (token) {
      headers.Authorization = "Bearer " + token;
    }
    var resp;
    try {
      resp = await window.fetch("/api" + path, {
        method: "POST",
        headers: headers,
        body: form_data,
      });
    } catch {
      throw { code: -1, message: "网络异常，请确认后端服务已启动" };
    }
    var data;
    try {
      data = await resp.json();
    } catch {
      throw { code: -1, message: "响应解析失败" };
    }
    if (data.code === 0) {
      return data.data;
    }
    if (data.code === 1002) {
      redirect_login();
    }
    throw data;
  }

  window.session = {
    get_token: get_token,
    get_user: get_user,
    set_session: set_session,
    clear_session: clear_session,
    redirect_login: redirect_login,
  };

  window.api = {
    get: function (path, query) {
      return request("GET", path, null, query);
    },
    post: function (path, body, query) {
      return request("POST", path, body, query);
    },
    put: function (path, body, query) {
      return request("PUT", path, body, query);
    },
    del: function (path, query) {
      return request("DELETE", path, null, query);
    },
    download: download,
    upload: upload,
  };
})(window);
