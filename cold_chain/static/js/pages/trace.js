/** P08 溯源页：按批次编号串联五类数据（基础/流转/温湿度/告警/质检）。 */
(function (window) {
  "use strict";

  var App = window.App;
  var chart = null;

  function fmt_time(value) {
    return value ? String(value).replace("T", " ") : "";
  }

  function render_base(batch) {
    var el = document.getElementById("trace-base");
    if (!batch) {
      el.innerHTML = '<div class="empty-hint">暂无数据</div>';
      return;
    }
    el.innerHTML =
      '<div class="row g-2">' +
      '<div class="col-md-4"><strong>批次编号：</strong>' + App.escape_html(batch.batch_no) + "</div>" +
      '<div class="col-md-4"><strong>品名：</strong>' + App.escape_html(batch.product_name) + "</div>" +
      '<div class="col-md-4"><strong>状态：</strong>' + App.status_badge(batch.status, "batch") + "</div>" +
      '<div class="col-md-4"><strong>创建人：</strong>' + App.escape_html(batch.created_by) + "</div>" +
      '<div class="col-md-4"><strong>创建时间：</strong>' + App.to_datetime(batch.created_at) + "</div>" +
      "</div>";
  }

  function render_transfers(list) {
    var el = document.getElementById("trace-transfers");
    if (!list.length) {
      el.innerHTML = '<div class="empty-hint">暂无数据</div>';
      return;
    }
    el.innerHTML =
      '<ul class="list-group">' +
      list
        .map(function (t) {
          var type_text = t.operation_type === "inbound" ? "入库" : "出库";
          var extra = t.vehicle_id ? "，车辆 ID " + t.vehicle_id : "";
          return (
            '<li class="list-group-item">' + App.to_datetime(t.created_at) + " · " +
            type_text + " · " + App.escape_html(t.location || "-") + extra + "</li>"
          );
        })
        .join("") +
      "</ul>";
  }

  function render_chart(list) {
    if (!chart) {
      chart = window.echarts.init(document.getElementById("trace-chart"));
    }
    chart.setOption(
      {
        tooltip: { trigger: "axis" },
        legend: { data: ["温度", "湿度"] },
        grid: { left: 56, right: 56, top: 44, bottom: 40 },
        xAxis: {
          type: "category",
          boundaryGap: false,
          data: list.map(function (r) {
            return fmt_time(r.recorded_at);
          }),
        },
        yAxis: [
          { type: "value", name: "温度(℃)" },
          { type: "value", name: "湿度(%)" },
        ],
        series: [
          {
            name: "温度",
            type: "line",
            smooth: true,
            showSymbol: false,
            data: list.map(function (r) {
              return r.temperature;
            }),
          },
          {
            name: "湿度",
            type: "line",
            smooth: true,
            showSymbol: false,
            yAxisIndex: 1,
            data: list.map(function (r) {
              return r.humidity;
            }),
          },
        ],
      },
      true
    );
  }

  function render_alarms(list) {
    var el = document.getElementById("trace-alarms");
    if (!list.length) {
      el.innerHTML = '<div class="empty-hint">暂无数据</div>';
      return;
    }
    el.innerHTML =
      '<div class="table-responsive"><table class="table table-sm mb-0"><thead><tr>' +
      "<th>类型</th><th>触发值</th><th>阈值</th><th>状态</th><th>触发时间</th>" +
      "</tr></thead><tbody>" +
      list
        .map(function (a) {
          return (
            "<tr><td>" + App.status_badge(a.alarm_type, "alarm_type") + "</td><td>" +
            App.escape_html(a.trigger_value) + "</td><td>" + App.escape_html(a.threshold) +
            "</td><td>" + App.status_badge(a.status, "alarm") + "</td><td>" +
            App.to_datetime(a.triggered_at) + "</td></tr>"
          );
        })
        .join("") +
      "</tbody></table></div>";
  }

  function render_quality(list) {
    var el = document.getElementById("trace-quality");
    if (!list.length) {
      el.innerHTML = '<div class="empty-hint">暂无数据</div>';
      return;
    }
    el.innerHTML =
      '<div class="table-responsive"><table class="table table-sm mb-0"><thead><tr>' +
      "<th>结论</th><th>备注</th><th>质检员</th><th>时间</th></tr></thead><tbody>" +
      list
        .map(function (q) {
          return (
            "<tr><td>" + App.status_badge(q.result, "quality") + "</td><td>" +
            App.escape_html(q.remark || "-") + "</td><td>" + App.escape_html(q.inspector) +
            "</td><td>" + App.to_datetime(q.created_at) + "</td></tr>"
          );
        })
        .join("") +
      "</tbody></table></div>";
  }

  /** 渲染关联采集设备：按批次从设备台账反查，无绑定时提示。 */
  function render_equipment(list) {
    var el = document.getElementById("trace-equipment");
    if (!list || !list.length) {
      el.innerHTML = '<div class="empty-hint">该批次暂无关联采集设备</div>';
      return;
    }
    var type_text = { sensor: "传感器", gateway: "网关", recorder: "记录仪" };
    el.innerHTML =
      '<div class="table-responsive"><table class="table table-sm mb-0"><thead><tr>' +
      "<th>设备编号</th><th>名称</th><th>类型</th><th>位置</th><th>库区</th><th>状态</th></tr></thead><tbody>" +
      list.map(function (eq) {
        return (
          "<tr><td>" + App.escape_html(eq.code) + "</td><td>" + App.escape_html(eq.name) +
          "</td><td>" + (type_text[eq.device_type] || App.escape_html(eq.device_type)) +
          "</td><td>" + App.escape_html(eq.location || "-") + "</td><td>" +
          App.escape_html(eq.zone || "-") + "</td><td>" + App.escape_html(eq.status) + "</td></tr>"
        );
      }).join("") +
      "</tbody></table></div>";
  }

  /** 追加：全链路流转流水线展示，串联批次基础→入库→出库→车辆+路线→签收 */
  function render_pipeline(data) {
    var el = document.getElementById("trace-pipeline");
    if (!el) {
      return;
    }
    var batch = data.batch || {};
    var inbound = data.inbound;
    var outbound = data.outbound;
    var vehicle = data.vehicle;
    var routes = data.routes || [];
    var steps = [
      {
        label: "批次基础",
        text: batch.batch_no
          ? batch.product_name + "（" + App.status_badge(batch.status, "batch") + "）"
          : "-",
      },
      {
        label: "入库冷库",
        text: inbound
          ? App.to_datetime(inbound.created_at) + " · " + App.escape_html(inbound.location || "-")
          : "暂无入库记录",
      },
      {
        label: "出库记录",
        text: outbound
          ? App.to_datetime(outbound.created_at) + " · " + App.escape_html(outbound.location || "-")
          : "暂无出库记录",
      },
      {
        label: "分配车辆",
        text: vehicle
          ? App.escape_html(vehicle.plate_no) +
            (vehicle.carrier ? "（" + App.escape_html(vehicle.carrier) + "）" : "") +
            " · " + App.escape_html(vehicle.status || "-")
          : "暂未分配车辆",
      },
      {
        label: "运输路线",
        text: routes.length
          ? routes
              .map(function (r) {
                var sign = r.status === "completed"
                  ? " · 已签收（" + App.escape_html(r.signed_by || "-") + "，" +
                    App.to_datetime(r.signed_at) + "）"
                  : " · " + App.escape_html(r.status || "-");
                return (
                  App.escape_html(r.origin) + " → " + App.escape_html(r.destination) +
                  (r.waypoints ? "（途经：" + App.escape_html(r.waypoints) + "）" : "") + sign
                );
              })
              .join("<br>")
          : "暂无运输路线",
      },
      {
        label: "监测与质检",
        text: "温湿度、告警、质检记录见上方对应区块",
      },
    ];
    el.innerHTML =
      '<ul class="list-group">' +
      steps
        .map(function (s) {
          return (
            '<li class="list-group-item">' +
            "<strong>" + s.label + "：</strong>" + s.text +
            "</li>"
          );
        })
        .join("") +
      "</ul>";
  }

  function query() {
    var no = document.getElementById("trace-batch").value.trim();
    if (!no) {
      App.toast("请输入批次编号", "warning");
      return;
    }
    window.api
      .get("/trace/" + encodeURIComponent(no))
      .then(function (data) {
        document.getElementById("trace-result").classList.remove("d-none");
        render_base(data.batch);
        render_transfers(data.transfers || []);
        render_chart(data.env_data || []);
        render_alarms(data.alarms || []);
        render_quality(data.quality_checks || []);
        render_equipment(data.equipment || []);
        // 追加：异步加载流水线区块，失败不影响原有溯源展示
        window.api
          .get("/trace/" + encodeURIComponent(no) + "/pipeline")
          .then(render_pipeline)
          .catch(function () {
            var el = document.getElementById("trace-pipeline");
            if (el) {
              el.innerHTML = '<div class="empty-hint">流水线信息暂不可用</div>';
            }
          });
      })
      .catch(function (err) {
        document.getElementById("trace-result").classList.add("d-none");
        App.toast(err.message || "查询失败", "danger");
      });
  }

  document.getElementById("trace-form").addEventListener("submit", function (event) {
    event.preventDefault();
    query();
  });

  // 全链路溯源报告 PDF 导出（接口 69）：用当前输入的批次编号预填弹窗，
  // 后端按角色强制拦截（管理员/操作员可导出，质检员 1003）。
  var pdf_btn = document.getElementById("trace-pdf-btn");
  if (pdf_btn) {
    pdf_btn.addEventListener("click", function () {
      window.ReportExport.openTracePdf({
        batchNo: document.getElementById("trace-batch").value.trim(),
      });
    });
  }

  var params = new window.URLSearchParams(window.location.search);
  var preset = params.get("batch_no");
  if (preset) {
    document.getElementById("trace-batch").value = preset;
    query();
  }
})(window);
