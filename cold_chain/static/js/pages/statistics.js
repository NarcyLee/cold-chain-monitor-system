/**
 * 统计报表中心页：经营概览卡片、分组统计（ECharts 柱状/饼图）、批次新建趋势折线图。
 * 全角色只读，不改变任何业务状态。依赖 window.App 与 window.api。
 */
(function (window) {
  "use strict";

  var App = window.App;
  var group_chart = null;
  var trend_chart = null;

  var DIMENSIONS = {
    batch_status: { label: "批次状态", key: "status", value: "count", name: "status" },
    category: { label: "品类", key: "category", value: "count", name: "category" },
    cold_storage: { label: "入库冷库", key: "cold_storage", value: "count", name: "cold_storage" },
    alarm_type: { label: "告警类型", key: "alarm_type", value: "count", name: "alarm_type" },
    quality_result: { label: "质检结论", key: "result", value: "count", name: "result" },
    daily_trend: { label: "日期", key: "day", value: "count", name: "day" },
  };

  function init_charts() {
    group_chart = window.echarts.init(document.getElementById("stat-group-chart"));
    trend_chart = window.echarts.init(document.getElementById("stat-trend-chart"));
  }

  /** 构造带时间范围的查询参数。 */
  function build_query() {
    var q = {};
    var start = document.getElementById("stat-start").value;
    var end = document.getElementById("stat-end").value;
    if (start) { q.start_time = start; }
    if (end) { q.end_time = end; }
    return q;
  }

  /** 加载经营概览卡片。 */
  function load_overview() {
    window.api
      .get("/statistics/overview", build_query())
      .then(function (data) {
        document.getElementById("stat-batch-total").textContent = data.batch_total || 0;
        document.getElementById("stat-alarm-total").textContent = data.alarm_total || 0;
        document.getElementById("stat-alarm-pending").textContent = data.alarm_pending || 0;
        document.getElementById("stat-pass-rate").textContent = (data.pass_rate || 0) + "%";
        document.getElementById("stat-avg-temp").textContent = data.avg_temperature || 0;
        document.getElementById("stat-avg-humidity").textContent = data.avg_humidity || 0;
      })
      .catch(function (err) {
        App.toast(err.message || "概览加载失败", "danger");
      });
  }

  /** 加载分组统计并绘制图表：状态/结论用饼图，其余用柱状图。 */
  function load_group() {
    var dimension = document.getElementById("stat-dimension").value;
    var meta = DIMENSIONS[dimension];
    window.api
      .get("/statistics/group", Object.assign(build_query(), { dimension: dimension }))
      .then(function (data) {
        var rows = Array.isArray(data) ? data : data.items || [];
        var pie = dimension === "batch_status" || dimension === "quality_result";
        var labels = rows.map(function (r) {
          return r.label || r[meta.key] || "-";
        });
        var values = rows.map(function (r) { return r.count || 0; });
        if (pie) {
          group_chart.setOption({
            tooltip: { trigger: "item", formatter: "{b}：{c}（{d}%）" },
            legend: { bottom: 0 },
            series: [{
              type: "pie", radius: ["40%", "68%"], center: ["50%", "45%"],
              label: { show: true, formatter: "{b} {c}" },
              data: rows.map(function (r, i) {
                return { name: labels[i], value: values[i] };
              }),
            }],
          }, true);
        } else {
          group_chart.setOption({
            tooltip: { trigger: "axis" },
            grid: { left: 40, right: 20, top: 20, bottom: 50 },
            xAxis: { type: "category", data: labels, axisLabel: { rotate: 25 } },
            yAxis: { type: "value" },
            series: [{ type: "bar", data: values, itemStyle: { color: "#0d6efd" } }],
          }, true);
        }
      })
      .catch(function (err) {
        App.toast(err.message || "分组统计加载失败", "danger");
      });
  }

  /** 加载批次新建趋势折线图。 */
  function load_trend() {
    window.api
      .get("/statistics/trend", build_query())
      .then(function (data) {
        var rows = Array.isArray(data) ? data : [];
        trend_chart.setOption({
          tooltip: { trigger: "axis" },
          grid: { left: 40, right: 20, top: 20, bottom: 50 },
          xAxis: { type: "category", data: rows.map(function (r) { return r.day; }) },
          yAxis: { type: "value" },
          series: [{
            type: "line", smooth: true,
            data: rows.map(function (r) { return r.count || 0; }),
            itemStyle: { color: "#0dcaf0" },
            areaStyle: { opacity: 0.15 },
          }],
        }, true);
      })
      .catch(function (err) {
        App.toast(err.message || "趋势加载失败", "danger");
      });
  }

  function load_all() {
    load_overview();
    load_group();
    load_trend();
  }

  document.getElementById("stat-filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    load_all();
  });

  document.getElementById("stat-reset").addEventListener("click", function () {
    document.getElementById("stat-start").value = "";
    document.getElementById("stat-end").value = "";
    load_all();
  });

  document.getElementById("stat-dimension").addEventListener("change", load_group);

  init_charts();
  load_all();
})(window);
