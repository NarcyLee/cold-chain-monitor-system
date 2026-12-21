/**
 * P12 批次生命周期看板页：状态分布统计（卡片 + ECharts 饼图）、批次筛选分页列表、
 * 单批次状态时间线，以及与溯源页、操作日志页的联动。全角色只读，不改变业务状态。
 * 依赖 window.App（layout/common）与 window.api（request 层）。
 */
(function (window) {
  "use strict";

  var App = window.App;
  var PAGE_SIZE = 10;
  var STATUS = [
    { key: "new", label: "新建", color: "#6c757d", card: "sum-new" },
    { key: "in_storage", label: "在库", color: "#0d6efd", card: "sum-in-storage" },
    { key: "in_transit", label: "转运中", color: "#0dcaf0", card: "sum-in-transit" },
  ];
  var state = {
    page: 1,
    batch_no: "",
    product_name: "",
    status: "",
    start_time: "",
    end_time: "",
  };
  var status_chart = null;

  /** 初始化 ECharts 饼图实例。 */
  function init_chart() {
    status_chart = window.echarts.init(document.getElementById("status-chart"));
  }

  /** 加载状态分布：填充统计卡片，并按三态绘制饼图（缺失状态也显示）。 */
  function load_summary() {
    window.api
      .get("/batches/board/summary")
      .then(function (data) {
        var items = data.items || [];
        document.getElementById("sum-total").textContent = data.total || 0;
        items.forEach(function (item) {
          var meta = STATUS.filter(function (s) { return s.key === item.status; })[0];
          if (meta) {
            document.getElementById(meta.card).textContent = item.count || 0;
          }
        });
        render_chart(items);
      })
      .catch(function (err) {
        App.toast(err.message || "状态分布加载失败", "danger");
      });
  }

  /** 绘制状态分布饼图：按固定三态顺序展示，含数量与百分比。 */
  function render_chart(items) {
    var by_status = {};
    items.forEach(function (item) { by_status[item.status] = item.count || 0; });
    var series_data = STATUS.map(function (s) {
      return {
        name: s.label,
        value: by_status[s.key] || 0,
        itemStyle: { color: s.color },
      };
    });
    status_chart.setOption({
      tooltip: { trigger: "item", formatter: "{b}：{c} 批（{d}%）" },
      legend: { bottom: 0, data: STATUS.map(function (s) { return s.label; }) },
      series: [
        {
          name: "批次状态分布",
          type: "pie",
          radius: ["45%", "70%"],
          center: ["50%", "45%"],
          avoidLabelOverlap: true,
          label: { show: true, formatter: "{b} {c}" },
          data: series_data,
        },
      ],
    });
  }

  /** 构造当前筛选的查询参数（空值由 request 层自动忽略）。 */
  function build_query() {
    var query = { page: state.page, page_size: PAGE_SIZE };
    if (state.batch_no) { query.batch_no = state.batch_no; }
    if (state.product_name) { query.product_name = state.product_name; }
    if (state.status) { query.status = state.status; }
    if (state.start_time) { query.start_time = state.start_time; }
    if (state.end_time) { query.end_time = state.end_time; }
    return query;
  }

  /** 加载筛选分页列表。 */
  function load_list() {
    window.api
      .get("/batches/board/list", build_query())
      .then(function (data) {
        render_rows(data.list || []);
        App.pagination(
          document.getElementById("pagination"),
          data.total || 0,
          state.page,
          PAGE_SIZE,
          function (p) { state.page = p; load_list(); }
        );
      })
      .catch(function (err) {
        App.toast(err.message || "批次列表加载失败", "danger");
      });
  }

  /** 渲染列表行；时间线按钮与溯源/操作日志联动由此进入。 */
  function render_rows(rows) {
    var body = document.getElementById("board-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="6" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows.map(function (row) {
      var no = App.escape_html(row.batch_no);
      var actions =
        '<button class="btn btn-sm btn-outline-primary" data-action="timeline" data-no="' + no + '">时间线</button>' +
        '<button class="btn btn-sm btn-outline-info" data-action="trace" data-no="' + no + '">溯源</button>' +
        '<a class="btn btn-sm btn-outline-secondary" data-roles="admin" href="/accounts?tab=logs&keyword=' +
        encodeURIComponent(row.batch_no) + '">操作日志</a>';
      return (
        "<tr>" +
        "<td>" + no + "</td>" +
        "<td>" + App.escape_html(row.product_name) + "</td>" +
        "<td>" + App.status_badge(row.status, "batch") + "</td>" +
        "<td>" + App.escape_html(row.created_by) + "</td>" +
        "<td>" + App.to_datetime(row.created_at) + "</td>" +
        '<td class="text-end"><div class="d-flex gap-1 justify-content-end">' + actions + "</div></td>" +
        "</tr>"
      );
    }).join("");
  }

  /** 打开单批次状态时间线弹窗。 */
  function open_timeline(batch_no) {
    window.api
      .get("/batches/board/timeline", { batch_no: batch_no })
      .then(function (data) {
        document.getElementById("timeline-title").textContent = "状态时间线 · " + data.batch_no;
        render_timeline(data.events || []);
        var footer = document.getElementById("timeline-footer");
        // 溯源入口对所有角色开放；操作日志仅管理员可见（与 log_bp 权限一致）
        if (!footer.querySelector("[data-timeline-trace]")) {
          var trace = document.createElement("a");
          trace.className = "btn btn-sm btn-outline-info me-auto";
          trace.setAttribute("data-timeline-trace", "1");
          trace.setAttribute("data-roles", "all");
          trace.textContent = "查看完整溯源";
          footer.insertBefore(trace, footer.firstChild);
          var log = document.createElement("a");
          log.className = "btn btn-sm btn-outline-secondary me-2";
          log.setAttribute("data-roles", "admin");
          log.textContent = "操作日志";
          footer.insertBefore(log, footer.querySelector("[data-bs-dismiss]"));
        }
        footer.querySelector("[data-timeline-trace]").href =
          "/trace?batch_no=" + encodeURIComponent(data.batch_no);
        footer.querySelectorAll('[data-roles="admin"]').forEach(function (el) {
          if (el.textContent === "操作日志") {
            el.href = "/accounts?tab=logs&keyword=" + encodeURIComponent(data.batch_no);
          }
        });
        window.bootstrap.Modal.getOrCreateInstance(document.getElementById("timeline-modal")).show();
      })
      .catch(function (err) {
        App.toast(err.message || "时间线加载失败", "danger");
      });
  }

  /** 渲染竖向时间轴：每条事件含时间、类型、目标状态、地点、操作人。 */
  function render_timeline(events) {
    var body = document.getElementById("timeline-body");
    if (!events.length) {
      body.innerHTML = '<div class="empty-hint">暂无时间线数据</div>';
      return;
    }
    var type_text = { new: "新建", inbound: "入库", outbound: "出库转运" };
    body.innerHTML =
      '<ul class="list-group list-group-flush">' +
      events.map(function (e) {
        var text = type_text[e.type] || e.type || "-";
        var extra = e.location ? " · " + App.escape_html(e.location) : "";
        if (e.vehicle_id) { extra += " · 车辆 ID " + App.escape_html(e.vehicle_id); }
        return (
          '<li class="list-group-item">' +
          '<div class="d-flex justify-content-between align-items-center">' +
          "<span><strong>" + text + "</strong>" + extra + "</span>" +
          App.status_badge(e.status, "batch") +
          "</div>" +
          '<div class="small text-muted">' +
          App.to_datetime(e.time) + " · 操作人：" + App.escape_html(e.operator || "-") +
          "</div></li>"
        );
      }).join("") +
      "</ul>";
  }

  // 列表事件委托：时间线弹窗、溯源跳转
  document.getElementById("board-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-action]");
    if (!btn) { return; }
    var action = btn.getAttribute("data-action");
    var no = btn.getAttribute("data-no");
    if (action === "timeline") {
      open_timeline(no);
    } else if (action === "trace") {
      window.location.href = "/trace?batch_no=" + encodeURIComponent(no);
    }
  });

  // 筛选表单
  document.getElementById("filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    state.page = 1;
    state.batch_no = document.getElementById("filter-batch-no").value.trim();
    state.product_name = document.getElementById("filter-product").value.trim();
    state.status = document.getElementById("filter-status").value;
    state.start_time = document.getElementById("filter-start").value;
    state.end_time = document.getElementById("filter-end").value;
    load_list();
  });

  init_chart();
  load_summary();
  load_list();
})(window);
