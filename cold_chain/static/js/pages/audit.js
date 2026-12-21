/**
 * 操作日志审计分析页（仅管理员）：审计概览卡片、分组统计（ECharts 图）、
 * 异常行为审计表。所有数据只读聚合，不修改任何日志记录。
 * 依赖 window.App 与 window.api。
 */
(function (window) {
  "use strict";

  var App = window.App;
  var group_chart = null;

  var DIMENSIONS = {
    operation_type: { label: "操作类型", key: "operation_type" },
    operator: { label: "操作人", key: "operator" },
    hour: { label: "小时", key: "hour" },
    day: { label: "日期", key: "day" },
  };

  var LEVEL_CLASS = { high: "text-bg-danger", medium: "text-bg-warning", low: "text-bg-secondary" };
  var LEVEL_TEXT = { high: "高危", medium: "中危", low: "低危" };

  function init_chart() {
    group_chart = window.echarts.init(document.getElementById("audit-group-chart"));
  }

  /** 构造带时间范围的查询参数。 */
  function build_query() {
    var q = {};
    var start = document.getElementById("audit-start").value;
    var end = document.getElementById("audit-end").value;
    if (start) { q.start_time = start; }
    if (end) { q.end_time = end; }
    return q;
  }

  /** 加载审计概览卡片。 */
  function load_overview() {
    window.api
      .get("/audit/overview", build_query())
      .then(function (data) {
        document.getElementById("audit-total").textContent = data.total_logs || 0;
        document.getElementById("audit-operators").textContent = data.unique_operators || 0;
        document.getElementById("audit-login-failed").textContent = data.login_failed || 0;
        document.getElementById("audit-forbidden").textContent = data.forbidden_access || 0;
        document.getElementById("audit-sensitive").textContent = data.sensitive_ops || 0;
        document.getElementById("audit-export").textContent = data.export_ops || 0;
      })
      .catch(function (err) {
        App.toast(err.message || "审计概览加载失败", "danger");
      });
  }

  /** 加载分组统计并绘图：小时/日趋势用折线，类型/操作人用横向柱状图。 */
  function load_group() {
    var dimension = document.getElementById("audit-dimension").value;
    var meta = DIMENSIONS[dimension];
    window.api
      .get("/audit/group", Object.assign(build_query(), { dimension: dimension }))
      .then(function (data) {
        var rows = Array.isArray(data) ? data : [];
        var labels = rows.map(function (r) { return String(r[meta.key]); });
        var values = rows.map(function (r) { return r.count || 0; });
        var is_line = dimension === "hour" || dimension === "day";
        if (is_line) {
          group_chart.setOption({
            tooltip: { trigger: "axis" },
            grid: { left: 40, right: 20, top: 20, bottom: 40 },
            xAxis: { type: "category", data: labels },
            yAxis: { type: "value" },
            series: [{
              type: "line", smooth: true, data: values,
              itemStyle: { color: "#0dcaf0" }, areaStyle: { opacity: 0.15 },
            }],
          }, true);
        } else {
          group_chart.setOption({
            tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
            grid: { left: 110, right: 20, top: 20, bottom: 30 },
            xAxis: { type: "value" },
            yAxis: { type: "category", data: labels.reverse(), axisLabel: { width: 100, overflow: "truncate" } },
            series: [{ type: "bar", data: values.reverse(), itemStyle: { color: "#0d6efd" } }],
          }, true);
        }
      })
      .catch(function (err) {
        App.toast(err.message || "分组统计加载失败", "danger");
      });
  }

  /** 加载异常行为审计表。 */
  function load_anomalies() {
    window.api
      .get("/audit/anomalies", build_query())
      .then(function (data) {
        var rows = (data && data.items) || [];
        render_anomalies(rows);
      })
      .catch(function (err) {
        App.toast(err.message || "异常审计加载失败", "danger");
      });
  }

  function render_anomalies(rows) {
    var body = document.getElementById("audit-anomaly-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="6" class="empty-hint">暂无异常行为</td></tr>';
      return;
    }
    body.innerHTML = rows.map(function (row) {
      var cls = LEVEL_CLASS[row.level] || "text-bg-secondary";
      var lv = LEVEL_TEXT[row.level] || row.level;
      return (
        "<tr>" +
        '<td><span class="badge ' + cls + '">' + App.escape_html(lv) + "</span></td>" +
        "<td>" + App.escape_html(row.label) + "</td>" +
        "<td>" + App.escape_html(row.operator) + "</td>" +
        "<td>" + App.escape_html(row.count) + "</td>" +
        "<td>" + App.to_datetime(row.last_time) + "</td>" +
        "<td>" + App.escape_html(row.description) + "</td>" +
        "</tr>"
      );
    }).join("");
  }

  function load_all() {
    load_overview();
    load_group();
    load_anomalies();
  }

  document.getElementById("audit-filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    load_all();
  });

  document.getElementById("audit-reset").addEventListener("click", function () {
    document.getElementById("audit-start").value = "";
    document.getElementById("audit-end").value = "";
    load_all();
  });

  document.getElementById("audit-dimension").addEventListener("change", load_group);

  init_chart();
  load_all();
})(window);
