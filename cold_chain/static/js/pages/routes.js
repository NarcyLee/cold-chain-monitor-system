/** 运输路线页：列表、筛选、新建与状态更新（操作员/管理员可写，质检员只读）。 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  // 运输路线填写：操作员、管理员与企业负责人可写；企业管理员/质检员只读
  var can_edit =
    user.role === "operator" ||
    user.role === "admin" ||
    user.role === "enterprise_owner";
  var PAGE_SIZE = 10;
  var state = { page: 1, batch_no: "", status: "" };
  var create_modal = null;

  var STATUS_TEXT = { planned: "计划", in_progress: "运输中", completed: "已完成" };
  var STATUS_CLASS = {
    planned: "secondary",
    in_progress: "warning",
    completed: "success",
  };
  var STATUS_VALUES = ["planned", "in_progress", "completed"];

  function load_list() {
    var query = { page: state.page, page_size: PAGE_SIZE };
    if (state.batch_no) {
      query.batch_no = state.batch_no;
    }
    if (state.status) {
      query.status = state.status;
    }
    window.api
      .get("/routes", query)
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

  function status_cell(row) {
    if (!can_edit) {
      return (
        '<span class="badge text-bg-' + (STATUS_CLASS[row.status] || "secondary") + '">' +
        (STATUS_TEXT[row.status] || row.status) + "</span>"
      );
    }
    var options = STATUS_VALUES.map(function (value) {
      return (
        '<option value="' + value + '"' + (value === row.status ? " selected" : "") + ">" +
        STATUS_TEXT[value] + "</option>"
      );
    }).join("");
    return (
      '<select class="form-select form-select-sm" data-status="' + row.id + '">' +
      options + "</select>"
    );
  }

  function render_rows(rows) {
    var body = document.getElementById("route-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="7" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
      .map(function (row) {
        return (
          "<tr><td>" + App.escape_html(row.batch_no) + "</td><td>" +
          App.escape_html(row.origin) + "</td><td>" + App.escape_html(row.destination) +
          "</td><td>" + App.escape_html(row.waypoints || "-") + "</td><td>" +
          status_cell(row) + "</td><td>" + App.escape_html(row.created_by) +
          "</td><td></td></tr>"
        );
      })
      .join("");
  }

  document.getElementById("route-body").addEventListener("change", function (event) {
    var select = event.target.closest("select[data-status]");
    if (!select) {
      return;
    }
    window.api
      .put("/routes/" + select.getAttribute("data-status") + "/status", { status: select.value })
      .then(function () {
        App.toast("状态已更新", "success");
        load_list();
      })
      .catch(function (err) {
        App.toast(err.message || "更新失败", "danger");
        load_list();
      });
  });

  document.getElementById("filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    state.page = 1;
    state.batch_no = document.getElementById("filter-batch").value.trim();
    state.status = document.getElementById("filter-status").value;
    load_list();
  });

  if (can_edit) {
    document.getElementById("create-btn").classList.remove("d-none");
  }

  document.getElementById("create-btn").addEventListener("click", function () {
    var fields = [
      "route-batch",
      "route-origin",
      "route-destination",
      "route-waypoints",
      "route-departure",
      "route-arrival",
      "route-remark",
    ];
    fields.forEach(function (id) {
      document.getElementById(id).value = "";
    });
    if (!create_modal) {
      create_modal = new window.bootstrap.Modal(document.getElementById("create-modal"));
    }
    create_modal.show();
  });

  document.getElementById("create-submit").addEventListener("click", function () {
    var payload = {
      batch_no: document.getElementById("route-batch").value.trim(),
      origin: document.getElementById("route-origin").value.trim(),
      destination: document.getElementById("route-destination").value.trim(),
      waypoints: document.getElementById("route-waypoints").value.trim(),
      planned_departure: document.getElementById("route-departure").value,
      planned_arrival: document.getElementById("route-arrival").value,
      remark: document.getElementById("route-remark").value.trim(),
    };
    if (!payload.batch_no || !payload.origin || !payload.destination) {
      App.toast("批次编号、起点、终点必填", "warning");
      return;
    }
    window.api
      .post("/routes", payload)
      .then(function () {
        create_modal.hide();
        App.toast("新增成功", "success");
        state.page = 1;
        load_list();
      })
      .catch(function (err) {
        App.toast(err.message || "新增失败", "danger");
      });
  });

  load_list();
})(window);
