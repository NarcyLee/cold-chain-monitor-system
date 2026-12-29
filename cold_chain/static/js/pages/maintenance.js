/**
 * P18 设备维保工单页（FR-22，新口径：维保申请 + 维保结果合一）：
 * 操作员填写设备与异常描述提交维保申请（不能填写维保结果、不能修改审核状态）；
 * 管理员审核：通过并办结（填写维保内容/结果/维保时间/维保人/下次校准时间，自动回写设备校准信息）
 * 或驳回（须填写审核意见）；管理员可推送校准到期提醒。
 * 依赖 window.App（layout/common）与 window.api（request 层）。
 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  var is_admin =
    user.role === "admin" ||
    user.role === "enterprise_admin" ||
    user.role === "enterprise_owner";
  var can_apply = user.role === "operator" || is_admin;
  var PAGE_SIZE = 10;
  var state = {
    page: 1,
    equipment_id: "",
    review_status: "",
    result: "",
    maintainer: "",
    applicant: "",
  };
  var equipments = {};
  var create_modal = null;
  var review_modal = null;

  var RESULT_BADGE = {
    pass: '<span class="badge text-bg-success">合格</span>',
    fail: '<span class="badge text-bg-danger">不合格</span>',
  };
  var REVIEW_BADGE = {
    pending: '<span class="badge text-bg-warning">待审核</span>',
    completed: '<span class="badge text-bg-success">已办结</span>',
    rejected: '<span class="badge text-bg-danger">驳回</span>',
  };

  function modal_create() {
    if (!create_modal) {
      create_modal = new window.bootstrap.Modal(document.getElementById("create-modal"));
    }
    return create_modal;
  }

  function modal_review() {
    if (!review_modal) {
      review_modal = new window.bootstrap.Modal(document.getElementById("review-modal"));
    }
    return review_modal;
  }

  /** 渲染空值或时间。 */
  function fmt(value) {
    return value ? App.to_datetime(value) : "-";
  }

  /** 加载设备下拉，供筛选与申请弹窗共用。 */
  function load_equipments() {
    return window.api.get("/equipment", { page: 1, page_size: 100 }).then(function (data) {
      var rows = data.list || [];
      var filter_sel = document.getElementById("f-equipment");
      var form_sel = document.getElementById("c-equipment");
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
    if (state.review_status) { query.review_status = state.review_status; }
    if (state.result) { query.result = state.result; }
    if (state.maintainer) { query.maintainer = state.maintainer; }
    if (state.applicant) { query.applicant = state.applicant; }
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

  /** 渲染列表行；仅管理员对待审核工单显示审核按钮。 */
  function render_rows(rows) {
    var body = document.getElementById("order-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="12" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows.map(function (row) {
      var actions = "";
      if (is_admin && row.review_status === "pending") {
        actions = '<button class="btn btn-sm btn-outline-primary" data-action="review" data-id="' + row.id + '">审核</button>';
      }
      return (
        "<tr>" +
        "<td>" + App.escape_html(equipments[row.equipment_id] || ("设备#" + row.equipment_id)) + "</td>" +
        "<td>" + App.escape_html(row.issue) + "</td>" +
        "<td>" + App.escape_html(row.applicant || "-") + "</td>" +
        "<td>" + (REVIEW_BADGE[row.review_status] || App.escape_html(row.review_status)) + "</td>" +
        "<td>" + fmt(row.maintenance_at) + "</td>" +
        "<td>" + App.escape_html(row.maintainer || "-") + "</td>" +
        "<td>" + App.escape_html(row.content || "-") + "</td>" +
        "<td>" + (RESULT_BADGE[row.result] || "-") + "</td>" +
        "<td>" + fmt(row.next_calibration_at) + "</td>" +
        "<td>" + App.escape_html(row.reviewer || "-") + "</td>" +
        "<td>" + App.escape_html(row.review_comment || "-") + "</td>" +
        '<td class="text-end">' + actions + "</td>" +
        "</tr>"
      );
    }).join("");
  }

  /** 打开提交维保申请弹窗（仅设备与异常描述）。 */
  function open_create() {
    var sel = document.getElementById("c-equipment");
    sel.value = sel.options[0] ? sel.options[0].value : "";
    document.getElementById("c-issue").value = "";
    modal_create().show();
  }

  /** 提交维保申请。 */
  function submit_create() {
    var payload = {
      equipment_id: Number(document.getElementById("c-equipment").value),
      issue: document.getElementById("c-issue").value.trim(),
    };
    if (!payload.equipment_id || !payload.issue) {
      App.toast("关联设备与异常描述均为必填", "warning");
      return;
    }
    window.api.post("/maintenance/orders", payload).then(function () {
      modal_create().hide();
      App.toast("维保申请已提交，等待管理员审核", "success");
      state.page = 1;
      load_list();
    }).catch(function (err) {
      App.toast(err.message || "提交失败", "danger");
    });
  }

  /** 根据审核结果切换办结维保字段显隐。 */
  function toggle_review_fields() {
    var status = document.getElementById("r-status").value;
    document.getElementById("r-maintenance-fields").classList.toggle(
      "d-none", status === "rejected"
    );
  }

  /** 打开审核弹窗。 */
  function open_review(id) {
    document.getElementById("r-id").value = id;
    document.getElementById("r-status").value = "completed";
    document.getElementById("r-at").value = "";
    document.getElementById("r-next").value = "";
    document.getElementById("r-maintainer").value = "";
    document.getElementById("r-result").value = "pass";
    document.getElementById("r-content").value = "";
    document.getElementById("r-comment").value = "";
    toggle_review_fields();
    modal_review().show();
  }

  /** 提交审核（办结/驳回）。 */
  function submit_review() {
    var id = document.getElementById("r-id").value;
    var status = document.getElementById("r-status").value;
    var comment = document.getElementById("r-comment").value.trim();
    var payload = {
      review_status: status,
      review_comment: comment || null,
    };
    if (status === "completed") {
      payload.maintenance_at = document.getElementById("r-at").value;
      payload.maintainer = document.getElementById("r-maintainer").value.trim();
      payload.content = document.getElementById("r-content").value.trim();
      payload.result = document.getElementById("r-result").value;
      payload.next_calibration_at = document.getElementById("r-next").value;
      if (!payload.maintenance_at || !payload.maintainer || !payload.content || !payload.next_calibration_at) {
        App.toast("办结须填写维保时间、维保人、维保内容与下次校准时间", "warning");
        return;
      }
    } else if (!comment) {
      App.toast("驳回时必须填写审核意见", "warning");
      return;
    }
    window.api.put("/maintenance/orders/" + id, payload).then(function () {
      modal_review().hide();
      App.toast(status === "completed" ? "已办结并回写设备校准信息" : "已驳回申请", "success");
      load_list();
    }).catch(function (err) {
      App.toast(err.message || "审核失败", "danger");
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
    state.review_status = document.getElementById("f-status").value;
    state.result = document.getElementById("f-result").value;
    state.maintainer = document.getElementById("f-maintainer").value.trim();
    state.applicant = document.getElementById("f-applicant").value.trim();
    load_list();
  });
  document.getElementById("order-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-action='review']");
    if (!btn) { return; }
    open_review(btn.getAttribute("data-id"));
  });
  document.getElementById("create-btn").addEventListener("click", open_create);
  document.getElementById("c-submit").addEventListener("click", submit_create);
  document.getElementById("r-status").addEventListener("change", toggle_review_fields);
  document.getElementById("r-submit").addEventListener("click", submit_review);
  document.getElementById("notify-btn").addEventListener("click", push_notify);

  if (is_admin) {
    document.getElementById("notify-btn").classList.remove("d-none");
  }
  if (can_apply) {
    document.getElementById("create-btn").classList.remove("d-none");
  }

  load_equipments().then(load_list);
})(window);
