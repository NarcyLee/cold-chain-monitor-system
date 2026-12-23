/**
 * P18 设备维保工单页（FR-22）：工单筛选分页、新增/编辑（管理员）、
 * 校准到期提醒推送（管理员）。管理员可增改，操作员只读，权限由后端强制校验。
 * 依赖 window.App（layout/common）与 window.api（request 层）。
 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  var is_admin = user.role === "admin";
  var PAGE_SIZE = 10;
  var state = {
    page: 1,
    equipment_id: "",
    status: "",
    result: "",
    maintainer: "",
  };
  var equipments = {};
  var edit_modal = null;

  var RESULT_BADGE = {
    pass: '<span class="badge text-bg-success">合格</span>',
    fail: '<span class="badge text-bg-danger">不合格</span>',
  };
  var STATUS_BADGE = {
    pending: '<span class="badge text-bg-warning">待维保</span>',
    completed: '<span class="badge text-bg-success">已完成</span>',
  };

  function modal() {
    if (!edit_modal) {
      edit_modal = new window.bootstrap.Modal(document.getElementById("edit-modal"));
    }
    return edit_modal;
  }

  /** 把数据库 DATETIME 转为 datetime-local 控件所需格式。 */
  function to_local(value) {
    if (!value) { return ""; }
    return String(value).replace(" ", "T").slice(0, 16);
  }

  /** 加载设备下拉，供筛选与弹窗共用。 */
  function load_equipments() {
    return window.api.get("/equipment", { page: 1, page_size: 100 }).then(function (data) {
      var rows = data.list || [];
      var filter_sel = document.getElementById("f-equipment");
      var form_sel = document.getElementById("m-equipment");
      filter_sel.innerHTML = '<option value="">全部设备</option>';
      form_sel.innerHTML = "";
      rows.forEach(function (row) {
        equipments[row.id] = row.code + " · " + row.name;
        filter_sel.innerHTML +=
          '<option value="' + row.id + '">' + App.escape_html(equipments[row.id]) + "</option>";
        form_sel.innerHTML +=
          '<option value="' + row.id + '">' + App.escape_html(equipments[row.id]) + "</option>";
      });
    }).catch(function (err) {
      App.toast(err.message || "设备列表加载失败", "danger");
    });
  }

  /** 加载工单分页列表。 */
  function load_list() {
    var query = { page: state.page, page_size: PAGE_SIZE };
    if (state.equipment_id) { query.equipment_id = state.equipment_id; }
    if (state.status) { query.status = state.status; }
    if (state.result) { query.result = state.result; }
    if (state.maintainer) { query.maintainer = state.maintainer; }
    window.api
      .get("/maintenance/orders", query)
      .then(function (data) {
        render_rows(data.list || []);
        App.pagination(
          document.getElementById("pagination"), data.total || 0,
          state.page, PAGE_SIZE,
          function (p) { state.page = p; load_list(); }
        );
      })
      .catch(function (err) { App.toast(err.message || "工单列表加载失败", "danger"); });
  }

  /** 渲染列表行；仅管理员显示编辑按钮。 */
  function render_rows(rows) {
    var body = document.getElementById("order-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="8" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows.map(function (row) {
      var actions = "";
      if (is_admin) {
        actions = '<button class="btn btn-sm btn-outline-primary" data-action="edit" data-id="' + row.id + '">编辑</button>';
      }
      return (
        "<tr>" +
        "<td>" + App.escape_html(equipments[row.equipment_id] || ("设备#" + row.equipment_id)) + "</td>" +
        "<td>" + App.to_datetime(row.maintenance_at) + "</td>" +
        "<td>" + App.escape_html(row.maintainer) + "</td>" +
        "<td>" + App.escape_html(row.content) + "</td>" +
        "<td>" + (RESULT_BADGE[row.result] || App.escape_html(row.result)) + "</td>" +
        "<td>" + App.to_datetime(row.next_calibration_at) + "</td>" +
        "<td>" + (STATUS_BADGE[row.status] || App.escape_html(row.status)) + "</td>" +
        '<td class="text-end">' + actions + "</td>" +
        "</tr>"
      );
    }).join("");
  }

  /** 打开新增/编辑弹窗。 */
  function open_edit(row) {
    document.getElementById("edit-title").textContent = row ? "编辑维保工单" : "新增维保工单";
    document.getElementById("m-id").value = row ? row.id : "";
    var sel = document.getElementById("m-equipment");
    sel.value = row ? String(row.equipment_id) : (sel.options[0] ? sel.options[0].value : "");
    document.getElementById("m-maintainer").value = row ? row.maintainer : "";
    document.getElementById("m-at").value = row ? to_local(row.maintenance_at) : "";
    document.getElementById("m-next").value = row ? to_local(row.next_calibration_at) : "";
    document.getElementById("m-result").value = row ? row.result : "pass";
    document.getElementById("m-status").value = row ? row.status : "completed";
    document.getElementById("m-content").value = row ? (row.content || "") : "";
    modal().show();
  }

  /** 提交新增/编辑。 */
  function submit_edit() {
    var id = document.getElementById("m-id").value;
    var payload = {
      equipment_id: Number(document.getElementById("m-equipment").value),
      maintainer: document.getElementById("m-maintainer").value.trim(),
      maintenance_at: document.getElementById("m-at").value,
      next_calibration_at: document.getElementById("m-next").value,
      result: document.getElementById("m-result").value,
      status: document.getElementById("m-status").value,
      content: document.getElementById("m-content").value.trim(),
    };
    if (!payload.equipment_id || !payload.maintainer || !payload.maintenance_at || !payload.next_calibration_at || !payload.content) {
      App.toast("设备、维保人、维保时间、下次校准时间与维保内容均为必填", "warning");
      return;
    }
    var req = id
      ? window.api.put("/maintenance/orders/" + id, payload)
      : window.api.post("/maintenance/orders", payload);
    req.then(function () {
      modal().hide();
      App.toast(id ? "保存成功" : "新增成功", "success");
      state.page = 1;
      load_list();
    }).catch(function (err) {
      App.toast(err.message || "保存失败", "danger");
    });
  }

  /** 触发校准到期提醒推送。 */
  function push_notify() {
    window.api.post("/maintenance/calibration-notify", {}).then(function (data) {
      App.toast("已推送 " + (data.pushed || 0) + " 条校准到期提醒", "success");
    }).catch(function (err) {
      App.toast(err.message || "推送失败", "danger");
    });
  }

  // 事件绑定
  document.getElementById("filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    state.page = 1;
    state.equipment_id = document.getElementById("f-equipment").value;
    state.status = document.getElementById("f-status").value;
    state.result = document.getElementById("f-result").value;
    state.maintainer = document.getElementById("f-maintainer").value.trim();
    load_list();
  });
  document.getElementById("order-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-action='edit']");
    if (!btn) { return; }
    var id = btn.getAttribute("data-id");
    window.api.get("/maintenance/orders/" + id).then(open_edit)
      .catch(function (err) { App.toast(err.message || "加载详情失败", "danger"); });
  });
  document.getElementById("m-submit").addEventListener("click", submit_edit);
  document.getElementById("create-btn").addEventListener("click", function () { open_edit(null); });
  document.getElementById("notify-btn").addEventListener("click", push_notify);

  if (is_admin) {
    document.getElementById("create-btn").classList.remove("d-none");
    document.getElementById("notify-btn").classList.remove("d-none");
  }

  load_equipments().then(load_list);
})(window);
