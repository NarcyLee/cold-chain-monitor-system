/**
 * API 网关管理页（FR-19，仅管理员）：展示网关当前配置与访问日志，均为只读。
 * 网关拦截逻辑在后端 before_request/after_request 完成，本页只做查询展示。
 * 依赖 window.App 与 window.api。
 */
(function (window) {
  "use strict";

  var App = window.App;
  var page = 1;
  var pageSize = 20;

  function boolText(value) {
    return value ? "开启" : "关闭";
  }

  function formatBytes(n) {
    if (!n || n <= 0) { return "-"; }
    if (n >= 1024 * 1024) { return (n / 1024 / 1024).toFixed(1) + " MB"; }
    if (n >= 1024) { return (n / 1024).toFixed(1) + " KB"; }
    return n + " B";
  }

  /** 加载网关状态卡片。 */
  function load_status() {
    window.api
      .get("/gateway/status")
      .then(function (data) {
        document.getElementById("gw-enabled").textContent = boolText(data.enabled);
        document.getElementById("gw-rate").textContent = boolText(data.rate_limit_enabled);
        document.getElementById("gw-sec").textContent = boolText(data.security_headers_enabled);
        document.getElementById("gw-log").textContent = boolText(data.access_log_enabled);
        document.getElementById("gw-header").textContent = data.request_id_header || "-";
        document.getElementById("gw-rate-max").textContent =
          data.rate_limit_max + " / " + data.rate_limit_window_seconds + "s";
        document.getElementById("gw-maxlen").textContent = formatBytes(data.max_content_length);
        document.getElementById("gw-blacklist").textContent = data.blacklist_size || 0;
      })
      .catch(function (err) {
        App.toast(err.message || "网关状态加载失败", "danger");
      });
  }

  /** 构造访问日志查询参数。 */
  function build_query() {
    var q = { page: page, page_size: pageSize };
    var ip = document.getElementById("gw-ip").value.trim();
    var code = document.getElementById("gw-status-code").value.trim();
    if (ip) { q.ip = ip; }
    if (code) { q.status_code = code; }
    return q;
  }

  /** 加载网关访问日志表格与分页。 */
  function load_logs() {
    window.api
      .get("/gateway/access-logs", build_query())
      .then(function (data) {
        var rows = (data && data.list) || [];
        var tbody = document.getElementById("gw-log-body");
        if (!rows.length) {
          tbody.innerHTML = '<tr><td colspan="7" class="text-muted">暂无访问日志（访问日志默认关闭）</td></tr>';
        } else {
          tbody.innerHTML = rows
            .map(function (row) {
              var badge = row.status_code >= 400 ? "text-bg-danger" : "text-bg-success";
              return (
                "<tr>" +
                "<td>" + App.escape_html(row.created_at || "-") + "</td>" +
                "<td><code>" + App.escape_html(row.request_id || "-") + "</code></td>" +
                "<td>" + App.escape_html(row.method || "-") + "</td>" +
                "<td>" + App.escape_html(row.path || "-") + "</td>" +
                "<td>" + App.escape_html(row.ip || "-") + "</td>" +
                "<td><span class='badge " + badge + "'>" + row.status_code + "</span></td>" +
                "<td>" + (row.cost_ms || 0) + "</td>" +
                "</tr>"
              );
            })
            .join("");
        }
        App.pagination(document.getElementById("gw-pagination"), data.total || 0, page, pageSize, function (p) {
          page = p;
          load_logs();
        });
      })
      .catch(function (err) {
        App.toast(err.message || "访问日志加载失败", "danger");
      });
  }

  function init() {
    load_status();
    load_logs();

    document.getElementById("gw-filter-form").addEventListener("submit", function (e) {
      e.preventDefault();
      page = 1;
      load_logs();
    });
    document.getElementById("gw-reset").addEventListener("click", function () {
      document.getElementById("gw-ip").value = "";
      document.getElementById("gw-status-code").value = "";
      page = 1;
      load_logs();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})(window);
