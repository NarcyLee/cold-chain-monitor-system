/** P05 温湿度看板页：ECharts 实时看板（3s 刷新）与历史曲线。 */
(function (window) {
  "use strict";

  var App = window.App;
  var REFRESH_MS = 3000; // 对应 config.md 的 refresh_seconds=3，集中在此定义
  var realtime_chart = null;
  var history_chart = null;
  var refresh_timer = null;

  function init_charts() {
    realtime_chart = window.echarts.init(document.getElementById("realtime-chart"));
    history_chart = window.echarts.init(document.getElementById("history-chart"));
  }

  function base_option() {
    return {
      tooltip: { trigger: "axis" },
      legend: { data: ["温度", "湿度"] },
      grid: { left: 56, right: 56, top: 44, bottom: 40 },
      xAxis: { type: "category", boundaryGap: false, data: [] },
      yAxis: [
        { type: "value", name: "温度(℃)" },
        { type: "value", name: "湿度(%)" },
      ],
      series: [
        { name: "温度", type: "line", smooth: true, showSymbol: false, data: [] },
        {
          name: "湿度",
          type: "line",
          smooth: true,
          showSymbol: false,
          yAxisIndex: 1,
          data: [],
        },
      ],
    };
  }

  function fmt_time(value) {
    return value ? String(value).replace("T", " ") : "";
  }

  function batch_no() {
    return document.getElementById("batch-no").value.trim();
  }

  function load_realtime() {
    var no = batch_no();
    if (!no) {
      return;
    }
    window.api
      .get("/dashboard/realtime", { batch_no: no })
      .then(function (data) {
        var latest = data.latest || {};
        document.getElementById("latest-temp").textContent =
          latest.temperature != null ? latest.temperature + " ℃" : "-";
        document.getElementById("latest-humidity").textContent =
          latest.humidity != null ? latest.humidity + " %" : "-";
        document.getElementById("latest-time").textContent =
          fmt_time(latest.recorded_at) || "-";

        var series = data.series || [];
        var option = base_option();
        option.xAxis.data = series.map(function (p) {
          return fmt_time(p.time);
        });
        option.series[0].data = series.map(function (p) {
          return p.temperature;
        });
        option.series[1].data = series.map(function (p) {
          return p.humidity;
        });
        realtime_chart.setOption(option, true);
      })
      .catch(function (err) {
        App.toast(err.message || "加载实时数据失败", "danger");
      });
  }

  function load_history() {
    var no = batch_no();
    if (!no) {
      App.toast("请输入批次编号", "warning");
      return;
    }
    var query = { batch_no: no, page: 1, page_size: 200 };
    var start = document.getElementById("start-time").value;
    var end = document.getElementById("end-time").value;
    if (start) {
      query.start_time = start;
    }
    if (end) {
      query.end_time = end;
    }
    window.api
      .get("/env-data", query)
      .then(function (data) {
        render_history(data.list || []);
      })
      .catch(function (err) {
        App.toast(err.message || "加载历史数据失败", "danger");
      });
  }

  function render_history(list) {
    var body = document.getElementById("history-body");
    if (!list.length) {
      body.innerHTML = '<tr><td colspan="4" class="empty-hint">暂无数据</td></tr>';
    } else {
      body.innerHTML = list
        .map(function (row) {
          return (
            "<tr><td>" + App.to_datetime(row.recorded_at) + "</td><td>" +
            App.escape_html(row.temperature) + "</td><td>" +
            App.escape_html(row.humidity) + "</td><td>" +
            App.escape_html(row.source) + "</td></tr>"
          );
        })
        .join("");
    }

    var option = base_option();
    option.xAxis.data = list.map(function (row) {
      return fmt_time(row.recorded_at);
    });
    option.series[0].data = list.map(function (row) {
      return row.temperature;
    });
    option.series[1].data = list.map(function (row) {
      return row.humidity;
    });
    history_chart.setOption(option, true);
  }

  function stop_refresh() {
    if (refresh_timer) {
      window.clearInterval(refresh_timer);
      refresh_timer = null;
    }
  }

  function start_refresh() {
    stop_refresh();
    refresh_timer = window.setInterval(load_realtime, REFRESH_MS);
  }

  function switch_view(view) {
    var tabs = document.querySelectorAll("#view-tabs .nav-link");
    Array.prototype.forEach.call(tabs, function (btn) {
      btn.classList.toggle("active", btn.getAttribute("data-view") === view);
    });
    document.getElementById("view-realtime").classList.toggle("d-none", view !== "realtime");
    document.getElementById("view-history").classList.toggle("d-none", view !== "history");
    if (view === "realtime") {
      load_realtime();
      start_refresh();
    } else {
      stop_refresh();
      history_chart.resize();
    }
  }

  document.getElementById("view-tabs").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-view]");
    if (btn) {
      switch_view(btn.getAttribute("data-view"));
    }
  });

  document.getElementById("filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var active = document.querySelector("#view-tabs .nav-link.active");
    if (active && active.getAttribute("data-view") === "history") {
      load_history();
    } else {
      load_realtime();
      start_refresh();
    }
  });

  // 导出当前批次与当前筛选时间段的汇总报表
  document.getElementById("export-btn").addEventListener("click", function () {
    window.ReportExport.open({
      batchNo: document.getElementById("batch-no").value.trim(),
      startTime: document.getElementById("start-time").value,
      endTime: document.getElementById("end-time").value,
    });
  });

  var params = new window.URLSearchParams(window.location.search);
  var preset = params.get("batch_no");
  if (preset) {
    document.getElementById("batch-no").value = preset;
  }

  init_charts();
  window.addEventListener("resize", function () {
    if (realtime_chart) {
      realtime_chart.resize();
    }
    if (history_chart) {
      history_chart.resize();
    }
  });

  if (preset) {
    load_realtime();
    start_refresh();
  }
})(window);
