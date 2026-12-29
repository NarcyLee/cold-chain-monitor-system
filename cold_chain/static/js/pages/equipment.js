/**
 * P13 设备台账页：设备列表筛选分页、新增/编辑（管理员）、校准到期提醒、
 * 采集质量统计。查询对所有角色只读；维护入口按角色显隐，权限由后端强制。
 * 依赖 window.App（layout/common）与 window.api（request 层）。
 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  // 设备台账维护：系统管理员、企业管理员、企业负责人可见；其余角色只读
  var is_admin =
    user.role === "admin" ||
    user.role === "enterprise_admin" ||
    user.role === "enterprise_owner";
  var PAGE_SIZE = 10;
  var state = { page: 1, code: "", name: "", device_type: "", status: "" };
  var edit_modal = null;

  var TYPE_TEXT = { sensor: "传感器", gateway: "网关", recorder: "记录仪" };
  var STATUS_BADGE = {
    active: '<span class="badge text-bg-success">在用</span>',
    offline: '<span class="badge text-bg-warning">离线</span>',
    fault: '<span class="badge text-bg-danger">故障</span>',
    calibrating: '<span class="badge text-bg-info">校准中</span>',
  };

  function modal() {
    if (!edit_modal) {
      edit_modal = new window.bootstrap.Modal(document.getElementById("edit-modal"));
    }
    return edit_modal;
  }

  /** 加载设备分页列表。 */
  function load_list() {
    var query = { page: state.page, page_size: PAGE_SIZE };
    if (state.code) { query.code = state.code; }
    if (state.name) { query.name = state.name; }
    if (state.device_type) { query.device_type = state.device_type; }
    if (state.status) { query.status = state.status; }
    window.api
      .get("/equipment", query)
      .then(function (data) {
        render_rows(data.list || []);
        App.pagination(
          document.getElementById("pagination"), data.total || 0,
          state.page, PAGE_SIZE,
          function (p) { state.page = p; load_list(); }
        );
      })
      .catch(function (err) { App.toast(err.message || "设备列表加载失败", "danger"); });
  }

  /** 渲染列表行；仅管理员显示编辑按钮。 */
  function render_rows(rows) {
    var body = document.getElementById("equipment-body");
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
        "<td>" + App.escape_html(row.code) + "</td>" +
        "<td>" + App.escape_html(row.name) + "</td>" +
        "<td>" + (TYPE_TEXT[row.device_type] || App.escape_html(row.device_type)) + "</td>" +
        "<td>" + App.escape_html(row.location || "-") + "</td>" +
        "<td>" + App.escape_html(row.zone || "-") + "</td>" +
        "<td>" + (row.current_batch_no ? '<a href="/trace?batch_no=' + encodeURIComponent(row.current_batch_no) + '">' + App.escape_html(row.current_batch_no) + "</a>" : "-") + "</td>" +
        "<td>" + (STATUS_BADGE[row.status] || App.escape_html(row.status)) + "</td>" +
        '<td class="text-end">' + actions + "</td>" +
        "</tr>"
      );
    }).join("");
  }

  /** 加载校准到期提醒。 */
  function load_due() {
    var days = document.getElementById("due-days").value.trim() || "30";
    window.api
      .get("/equipment/calibration-due", { days_ahead: days })
      .then(function (data) {
        var items = data.items || [];
        var box = document.getElementById("due-list");
        if (!items.length) {
          box.innerHTML = '<div class="empty-hint">未来 ' + days + " 天无校准到期设备</div>";
          return;
        }
        box.innerHTML =
          '<ul class="list-group list-group-flush">' +
          items.map(function (item) {
            var flag = item.overdue
              ? '<span class="badge text-bg-danger">已逾期</span>'
              : '<span class="badge text-bg-warning">即将到期</span>';
            return (
              '<li class="list-group-item d-flex justify-content-between align-items-center">' +
              "<span>" + App.escape_html(item.code) + " · " + App.escape_html(item.name) +
              " · 到期 " + App.to_datetime(item.due_at) + "</span>" + flag + "</li>"
            );
          }).join("") +
          "</ul>";
      })
      .catch(function (err) { App.toast(err.message || "校准提醒加载失败", "danger"); });
  }

  /** 加载采集质量统计。 */
  function load_quality() {
    var type = document.getElementById("quality-type").value;
    window.api
      .get("/equipment/quality", type ? { device_type: type } : {})
      .then(function (data) {
        var rows = data || [];
        var body = document.getElementById("quality-body");
        if (!rows.length) {
          body.innerHTML = '<tr><td colspan="5" class="empty-hint">暂无数据</td></tr>';
          return;
        }
        body.innerHTML = rows.map(function (row) {
          return (
            "<tr><td>" + App.escape_html(row.code) + "</td>" +
            "<td>" + App.escape_html(row.name) + "</td>" +
            "<td>" + (row.sample_count || 0) + "</td>" +
            "<td>" + App.to_datetime(row.first_recorded_at) + "</td>" +
            "<td>" + App.to_datetime(row.last_recorded_at) + "</td></tr>"
          );
        }).join("");
      })
      .catch(function (err) { App.toast(err.message || "质量统计加载失败", "danger"); });
  }

  /** 打开新增/编辑弹窗。 */
  function open_edit(row) {
    document.getElementById("edit-title").textContent = row ? "编辑设备" : "新增设备";
    document.getElementById("e-id").value = row ? row.id : "";
    document.getElementById("e-code").value = row ? row.code : "";
    document.getElementById("e-code").disabled = !!row;
    document.getElementById("e-name").value = row ? row.name : "";
    document.getElementById("e-type").value = row ? row.device_type : "sensor";
    document.getElementById("e-status").value = row ? row.status : "active";
    document.getElementById("e-location").value = row ? (row.location || "") : "";
    document.getElementById("e-zone").value = row ? (row.zone || "") : "";
    document.getElementById("e-supplier").value = row ? (row.supplier || "") : "";
    document.getElementById("e-cycle").value = row ? row.calibrate_cycle_days : "365";
    document.getElementById("e-batch").value = row ? (row.current_batch_no || "") : "";
    document.getElementById("e-calibrated").value = "";
    document.getElementById("e-maintenance").value = "";
    document.getElementById("e-remark").value = row ? (row.remark || "") : "";
    modal().show();
  }

  /** 提交新增/编辑。 */
  function submit_edit() {
    var id = document.getElementById("e-id").value;
    var payload = {
      code: document.getElementById("e-code").value.trim(),
      name: document.getElementById("e-name").value.trim(),
      device_type: document.getElementById("e-type").value,
      status: document.getElementById("e-status").value,
      location: document.getElementById("e-location").value.trim(),
      zone: document.getElementById("e-zone").value.trim(),
      supplier: document.getElementById("e-supplier").value.trim(),
      calibrate_cycle_days: Number(document.getElementById("e-cycle").value),
      current_batch_no: document.getElementById("e-batch").value.trim(),
      last_calibrated_at: document.getElementById("e-calibrated").value,
      maintenance_record: document.getElementById("e-maintenance").value.trim(),
      remark: document.getElementById("e-remark").value.trim(),
    };
    if (!payload.code || !payload.name) {
      App.toast("设备编号与名称必填", "warning");
      return;
    }
    var req = id
      ? window.api.put("/equipment/" + id, payload)
      : window.api.post("/equipment", payload);
    req.then(function () {
      modal().hide();
      App.toast(id ? "保存成功" : "新增成功", "success");
      state.page = 1;
      load_list();
    }).catch(function (err) {
      App.toast(err.message || "保存失败", "danger");
    });
  }

  // 事件绑定
  document.getElementById("filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    state.page = 1;
    state.code = document.getElementById("f-code").value.trim();
    state.name = document.getElementById("f-name").value.trim();
    state.device_type = document.getElementById("f-type").value;
    state.status = document.getElementById("f-status").value;
    load_list();
  });
  document.getElementById("equipment-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-action='edit']");
    if (!btn) { return; }
    var id = btn.getAttribute("data-id");
    // 列表仅含部分字段，编辑前按主键取详情，保证维保记录等字段完整
    window.api.get("/equipment/" + id).then(open_edit)
      .catch(function (err) { App.toast(err.message || "加载详情失败", "danger"); });
  });
  document.getElementById("e-submit").addEventListener("click", submit_edit);
  document.getElementById("create-btn").addEventListener("click", function () { open_edit(null); });
  document.getElementById("due-query").addEventListener("click", load_due);
  document.getElementById("quality-query").addEventListener("click", load_quality);

  if (is_admin) {
    document.getElementById("create-btn").classList.remove("d-none");
  }

  load_list();
  load_due();
  load_quality();
})(window);
