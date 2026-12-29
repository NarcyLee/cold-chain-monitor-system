/** P04 批次管理页：列表、筛选、新建、入库、出库、详情。 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  // 批次流转业务操作：操作员与企业负责人可执行；企业管理员/质检员只读
  var is_operator = user.role === "operator" || user.role === "enterprise_owner";
  // 车辆分配与签收：操作员、管理员、企业负责人可操作；企业管理员/质检员只读
  var can_dispatch =
    user.role === "operator" ||
    user.role === "admin" ||
    user.role === "enterprise_owner";
  var PAGE_SIZE = 10;
  var state = { page: 1, batch_no: "", status: "" };
  var modals = {};
  var current_id = null;

  function modal(id) {
    if (!modals[id]) {
      modals[id] = new window.bootstrap.Modal(document.getElementById(id));
    }
    return modals[id];
  }

  function load_list() {
    var query = { page: state.page, page_size: PAGE_SIZE };
    if (state.batch_no) {
      query.batch_no = state.batch_no;
    }
    if (state.status) {
      query.status = state.status;
    }
    window.api
      .get("/batches", query)
      .then(function (data) {
        render_rows(data.list || []);
        App.pagination(
          document.getElementById("pagination"),
          data.total || 0,
          state.page,
          PAGE_SIZE,
          function (p) {
            state.page = p;
            load_list();
          }
        );
      })
      .catch(function (err) {
        App.toast(err.message || "加载失败", "danger");
      });
  }

  function action_buttons(row) {
    var parts = [
      '<button class="btn btn-sm btn-outline-secondary" data-action="detail" data-id="' + row.id + '">详情</button>',
      '<button class="btn btn-sm btn-outline-info" data-action="curve" data-no="' + App.escape_html(row.batch_no) + '">曲线</button>',
    ];
    if (is_operator && row.status === "new") {
      parts.push('<button class="btn btn-sm btn-outline-primary" data-action="inbound" data-id="' + row.id + '">入库</button>');
    }
    if (is_operator && row.status === "in_storage") {
      parts.push('<button class="btn btn-sm btn-outline-warning" data-action="outbound" data-id="' + row.id + '">出库</button>');
    }
    if (can_dispatch && row.status === "in_transit") {
      parts.push('<button class="btn btn-sm btn-outline-success" data-action="sign" data-id="' + row.id + '">签收</button>');
    }
    return '<div class="d-flex gap-1 justify-content-end">' + parts.join("") + "</div>";
  }

  function render_rows(rows) {
    var body = document.getElementById("batch-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="6" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
      .map(function (row) {
        return (
          "<tr>" +
          "<td>" + App.escape_html(row.batch_no) + "</td>" +
          "<td>" + App.escape_html(row.product_name) + "</td>" +
          "<td>" + App.status_badge(row.status, "batch") + "</td>" +
          "<td>" + App.escape_html(row.created_by) + "</td>" +
          "<td>" + App.to_datetime(row.created_at) + "</td>" +
          '<td class="text-end">' + action_buttons(row) + "</td>" +
          "</tr>"
        );
      })
      .join("");
  }

  function open_detail(id) {
    window.api
      .get("/batches/" + id)
      .then(function (data) {
        render_detail(data);
        modal("detail-modal").show();
      })
      .catch(function (err) {
        App.toast(err.message || "加载详情失败", "danger");
      });
  }

  function render_detail(data) {
    var container = document.getElementById("detail-body");
    var batch = data.batch;
    if (!batch) {
      container.innerHTML = '<div class="empty-hint">批次不存在</div>';
      return;
    }
    var transfers = data.transfers || [];
    var html =
      '<div class="row mb-3 g-2">' +
      '<div class="col-md-6"><strong>批次编号：</strong>' + App.escape_html(batch.batch_no) + "</div>" +
      '<div class="col-md-6"><strong>品名：</strong>' + App.escape_html(batch.product_name) + "</div>" +
      '<div class="col-md-6"><strong>状态：</strong>' + App.status_badge(batch.status, "batch") + "</div>" +
      '<div class="col-md-6"><strong>创建人：</strong>' + App.escape_html(batch.created_by) + "</div>" +
      "</div><h6>流转记录</h6>";
    if (!transfers.length) {
      html += '<div class="empty-hint">暂无流转记录</div>';
    } else {
      html += '<ul class="list-group">';
      transfers.forEach(function (t) {
        var type_text = t.operation_type === "inbound" ? "入库" : "出库";
        var extra = t.vehicle_id ? "，车辆 ID " + t.vehicle_id : "";
        html +=
          '<li class="list-group-item">' +
          App.to_datetime(t.created_at) + " · " + type_text + " · " +
          App.escape_html(t.location || "-") + extra +
          "</li>";
      });
      html += "</ul>";
    }
    container.innerHTML = html;
  }

  // 列表操作事件委托
  document.getElementById("batch-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-action]");
    if (!btn) {
      return;
    }
    var action = btn.getAttribute("data-action");
    if (action === "detail") {
      open_detail(btn.getAttribute("data-id"));
    } else if (action === "curve") {
      window.location.href = "/monitor?batch_no=" + encodeURIComponent(btn.getAttribute("data-no"));
    } else if (action === "inbound") {
      current_id = btn.getAttribute("data-id");
      document.getElementById("inbound-location").value = "";
      modal("inbound-modal").show();
    } else if (action === "outbound") {
      current_id = btn.getAttribute("data-id");
      document.getElementById("outbound-vehicle").value = "";
      document.getElementById("outbound-location").value = "";
      document.getElementById("dispatch-batch-filter").checked = true;
      ["dispatch-temp-lower", "dispatch-temp-upper", "dispatch-hum-lower", "dispatch-hum-upper"].forEach(function (id) {
        document.getElementById(id).value = "";
      });
      load_idle_vehicles();
      load_adjust_vehicles();
      load_adjustments();
      modal("outbound-modal").show();
    } else if (action === "sign") {
      current_id = btn.getAttribute("data-id");
      App.confirm("确认该批次已签收完成？签收后车辆将恢复空闲。").then(function (ok) {
        if (!ok) {
          return;
        }
        window.api
          .post("/batches/" + current_id + "/sign", {})
          .then(function () {
            App.toast("签收成功", "success");
            load_list();
          })
          .catch(function (err) {
            App.toast(err.message || "签收失败", "danger");
          });
      });
    }
  });

  if (is_operator) {
    document.getElementById("create-btn").classList.remove("d-none");
  }

  document.getElementById("filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    state.page = 1;
    state.batch_no = document.getElementById("filter-batch-no").value.trim();
    state.status = document.getElementById("filter-status").value;
    load_list();
  });

  document.getElementById("create-btn").addEventListener("click", function () {
    document.getElementById("create-batch-no").value = "";
    document.getElementById("create-product-name").value = "";
    modal("create-modal").show();
  });

  document.getElementById("create-submit").addEventListener("click", function () {
    var batch_no = document.getElementById("create-batch-no").value.trim();
    var product_name = document.getElementById("create-product-name").value.trim();
    if (!batch_no || !product_name) {
      App.toast("批次编号与品名必填", "warning");
      return;
    }
    window.api
      .post("/batches", { batch_no: batch_no, product_name: product_name })
      .then(function () {
        modal("create-modal").hide();
        App.toast("新建成功", "success");
        state.page = 1;
        load_list();
      })
      .catch(function (err) {
        App.toast(err.message || "新建失败", "danger");
      });
  });

  document.getElementById("inbound-submit").addEventListener("click", function () {
    var location = document.getElementById("inbound-location").value.trim();
    window.api
      .post("/batches/" + current_id + "/inbound", { location: location })
      .then(function () {
        modal("inbound-modal").hide();
        App.toast("入库成功", "success");
        load_list();
      })
      .catch(function (err) {
        App.toast(err.message || "入库失败", "danger");
      });
  });

  // 追加：按车牌号在本企业空闲车辆档案中解析车辆主键，保持旧 /outbound 接口契约不变
  var idle_vehicle_cache = [];
  function find_idle_vehicle_by_plate(plate_no) {
    for (var i = 0; i < idle_vehicle_cache.length; i++) {
      if (idle_vehicle_cache[i].plate_no === plate_no) {
        return idle_vehicle_cache[i];
      }
    }
    return null;
  }

  document.getElementById("outbound-submit").addEventListener("click", function () {
    var plate_no = document.getElementById("outbound-vehicle").value.trim();
    var location = document.getElementById("outbound-location").value.trim();
    if (!plate_no) {
      App.toast("请填写或选择绑定车辆车牌号", "warning");
      return;
    }
    var vehicle = find_idle_vehicle_by_plate(plate_no);
    if (!vehicle) {
      App.toast("车牌号不在本企业空闲车辆档案中，请先筛选或新增车辆", "warning");
      return;
    }
    window.api
      .post("/batches/" + current_id + "/outbound", {
        vehicle_id: vehicle.id,
        location: location,
      })
      .then(function () {
        modal("outbound-modal").hide();
        App.toast("出库成功", "success");
        load_list();
      })
      .catch(function (err) {
        App.toast(err.message || "出库失败", "danger");
      });
  });

  // 导出报表：默认带入当前筛选的批次编号，可在弹窗中修改时间范围
  document.getElementById("export-btn").addEventListener("click", function () {
    window.ReportExport.open({
      batchNo: document.getElementById("filter-batch-no").value.trim(),
    });
  });

  // 导出质检报告 PDF：管理员与操作员可见（质检员由 data-roles 隐藏，后端二次拦截）
  document.getElementById("export-pdf-btn").addEventListener("click", function () {
    window.ReportExport.openPdf({
      batchNo: document.getElementById("filter-batch-no").value.trim(),
    });
  });

  // 追加：加载本企业空闲车辆（支持按温湿度阈值筛选），下拉与车牌号候选均与车辆档案串接
  function load_idle_vehicles() {
    var select = document.getElementById("dispatch-vehicle");
    var datalist = document.getElementById("vehicle-plate-options");
    var hint = document.getElementById("dispatch-vehicle-hint");
    var filter_hint = document.getElementById("dispatch-filter-hint");
    var submit = document.getElementById("dispatch-submit");
    var query = {};
    if (document.getElementById("dispatch-batch-filter").checked && current_id) {
      query.batch_id = current_id;
    }
    var range = [
      ["dispatch-temp-lower", "temp_lower"],
      ["dispatch-temp-upper", "temp_upper"],
      ["dispatch-hum-lower", "humidity_lower"],
      ["dispatch-hum-upper", "humidity_upper"],
    ];
    range.forEach(function (pair) {
      var val = document.getElementById(pair[0]).value.trim();
      if (val) { query[pair[1]] = val; }
    });
    window.api
      .get("/vehicles/available", query)
      .then(function (list) {
        list = list || [];
        idle_vehicle_cache = list;
        select.innerHTML = list
          .map(function (v) {
            return (
              '<option value="' + App.escape_html(v.plate_no) + '">' +
              App.escape_html(v.plate_no) +
              (v.carrier ? "（" + App.escape_html(v.carrier) + "）" : "") +
              "</option>"
            );
          })
          .join("");
        datalist.innerHTML = list
          .map(function (v) {
            return '<option value="' + App.escape_html(v.plate_no) + '"></option>';
          })
          .join("");
        submit.disabled = list.length === 0;
        hint.textContent = list.length
          ? "仅显示本企业空闲车辆（已排除调节中车辆）；同一车辆同一时间只能绑定一个在运批次。"
          : "本企业暂无符合条件的空闲车辆，可放宽货物温湿度区间、提前申请调节车辆或新增车辆。";
        filter_hint.textContent =
          "共筛出 " + list.length + " 辆适合车辆；口径：车辆运行温湿度带整体落在货物要求区间内（不过冷也不过热），手动区间优先于批次生效区间。";
      })
      .catch(function (err) {
        select.innerHTML = "";
        datalist.innerHTML = "";
        idle_vehicle_cache = [];
        submit.disabled = true;
        hint.textContent = err.message || "空闲车辆加载失败";
      });
  }

  var filter_btn = document.getElementById("dispatch-filter-btn");
  if (filter_btn) {
    filter_btn.addEventListener("click", load_idle_vehicles);
  }
  var batch_filter = document.getElementById("dispatch-batch-filter");
  if (batch_filter) {
    batch_filter.addEventListener("change", load_idle_vehicles);
  }

  // 追加：出库并调度（按车牌号分配空闲车辆 + 绑定运输路线）
  var dispatch_btn = document.getElementById("dispatch-submit");
  if (dispatch_btn) {
    dispatch_btn.addEventListener("click", function () {
      var plate_no = document.getElementById("dispatch-vehicle").value;
      var origin = document.getElementById("dispatch-origin").value.trim();
      var destination = document.getElementById("dispatch-destination").value.trim();
      var waypoints = document.getElementById("dispatch-waypoints").value.trim();
      if (!plate_no) {
        App.toast("请选择空闲车辆车牌号", "warning");
        return;
      }
      if (!origin || !destination) {
        App.toast("运输起点与终点必填", "warning");
        return;
      }
      window.api
        .post("/batches/" + current_id + "/dispatch", {
          plate_no: plate_no,
          origin: origin,
          destination: destination,
          waypoints: waypoints,
          location: destination,
        })
        .then(function () {
          modal("outbound-modal").hide();
          App.toast("出库调度成功", "success");
          load_list();
        })
        .catch(function (err) {
          App.toast(err.message || "出库调度失败", "danger");
        });
    });
  }

  // 追加：车辆温湿度调节申请（提前申请调节，完成后车辆可用）
  var can_adjust = can_dispatch; // 与出库调度同角色：操作员、管理员、企业负责人

  function load_adjust_vehicles() {
    var select = document.getElementById("adjust-vehicle");
    if (!select) { return; }
    window.api
      .get("/vehicles/available")
      .then(function (list) {
        list = list || [];
        select.innerHTML = list
          .map(function (v) {
            return (
              '<option value="' + v.id + '">' + App.escape_html(v.plate_no) +
              (v.carrier ? "（" + App.escape_html(v.carrier) + "）" : "") +
              "</option>"
            );
          })
          .join("");
      })
      .catch(function () { select.innerHTML = ""; });
  }

  function load_adjustments() {
    var box = document.getElementById("adjust-list");
    if (!box) { return; }
    window.api
      .get("/vehicle-adjustments", { page: 1, page_size: 20 })
      .then(function (data) {
        var rows = (data && data.list) || [];
        if (!rows.length) {
          box.innerHTML = '<div class="form-text">暂无调节申请</div>';
          return;
        }
        box.innerHTML =
          '<div class="form-text mb-1">调节申请：</div>' +
          rows.map(function (r) {
            var badge = r.status === "completed"
              ? '<span class="badge text-bg-success">调节完成</span>'
              : '<span class="badge text-bg-warning">调节中</span>';
            var done = r.status === "adjusting" && can_adjust
              ? ' <button class="btn btn-sm btn-outline-success ms-1" data-adjust-done="' + r.id + '">完成调节</button>'
              : "";
            return (
              '<div class="d-flex align-items-center flex-wrap gap-1 mb-1 small">' +
              "<span>车辆#" + r.vehicle_id + "</span>" +
              "<span>目标 " + App.escape_html(r.target_temp_lower) + "~" + App.escape_html(r.target_temp_upper) + "℃ / " +
              App.escape_html(r.target_humidity_lower) + "~" + App.escape_html(r.target_humidity_upper) + "%</span>" +
              badge + done +
              "</div>"
            );
          }).join("");
      })
      .catch(function () { box.innerHTML = ""; });
  }

  var adjust_submit = document.getElementById("adjust-submit");
  if (adjust_submit) {
    adjust_submit.addEventListener("click", function () {
      var vehicle_id = document.getElementById("adjust-vehicle").value;
      var t_lower = document.getElementById("adjust-temp-lower").value.trim();
      var t_upper = document.getElementById("adjust-temp-upper").value.trim();
      var h_lower = document.getElementById("adjust-hum-lower").value.trim();
      var h_upper = document.getElementById("adjust-hum-upper").value.trim();
      if (!vehicle_id || !t_lower || !t_upper || !h_lower || !h_upper) {
        App.toast("请选择车辆并填写完整目标温湿度区间", "warning");
        return;
      }
      window.api
        .post("/vehicle-adjustments", {
          vehicle_id: Number(vehicle_id),
          batch_id: current_id ? Number(current_id) : null,
          target_temp_lower: Number(t_lower),
          target_temp_upper: Number(t_upper),
          target_humidity_lower: Number(h_lower),
          target_humidity_upper: Number(h_upper),
        })
        .then(function () {
          App.toast("调节申请已提交，调节完成前该车辆不可出库", "success");
          load_adjustments();
          load_idle_vehicles();
        })
        .catch(function (err) {
          App.toast(err.message || "调节申请提交失败", "danger");
        });
    });
  }

  var adjust_list = document.getElementById("adjust-list");
  if (adjust_list) {
    adjust_list.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-adjust-done]");
      if (!btn) { return; }
      window.api
        .post("/vehicle-adjustments/" + btn.getAttribute("data-adjust-done") + "/complete", {})
        .then(function () {
          App.toast("调节完成，车辆可用", "success");
          load_adjustments();
          load_idle_vehicles();
        })
        .catch(function (err) {
          App.toast(err.message || "完成调节失败", "danger");
        });
    });
  }

  load_list();
})(window);
