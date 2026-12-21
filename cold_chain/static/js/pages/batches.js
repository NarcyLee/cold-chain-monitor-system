/** P04 批次管理页：列表、筛选、新建、入库、出库、详情。 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  var is_operator = user.role === "operator";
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
      modal("outbound-modal").show();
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

  document.getElementById("outbound-submit").addEventListener("click", function () {
    var vehicle_id = document.getElementById("outbound-vehicle").value.trim();
    var location = document.getElementById("outbound-location").value.trim();
    if (!vehicle_id) {
      App.toast("请填写绑定车辆 ID", "warning");
      return;
    }
    window.api
      .post("/batches/" + current_id + "/outbound", {
        vehicle_id: Number(vehicle_id),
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

  load_list();
})(window);
