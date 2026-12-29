/** P06 告警页：列表筛选、确认处理（仅操作员/管理员）与溯源跳转。 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  // 告警确认与备注：操作员、系统管理员、企业管理员、企业负责人可见；质检员仅查看
  var can_confirm =
    user.role === "operator" ||
    user.role === "admin" ||
    user.role === "enterprise_admin" ||
    user.role === "enterprise_owner";
  var PAGE_SIZE = 10;
  var state = { page: 1, status: "", alarm_type: "", batch_no: "" };

  function load_list() {
    var query = { page: state.page, page_size: PAGE_SIZE };
    if (state.status) {
      query.status = state.status;
    }
    if (state.alarm_type) {
      query.alarm_type = state.alarm_type;
    }
    if (state.batch_no) {
      query.batch_no = state.batch_no;
    }
    window.api
      .get("/alarms", query)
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
        App.toast(err.message || "加载告警失败", "danger");
      });
  }

  function action_cell(row) {
    var parts = [
      '<button class="btn btn-sm btn-outline-info" data-trace="' +
        App.escape_html(row.batch_no) + '">溯源</button>',
    ];
    if (can_confirm && row.status === "pending") {
      parts.push(
        '<button class="btn btn-sm btn-outline-success" data-confirm="' + row.id + '">确认</button>'
      );
    }
    return '<div class="d-flex gap-1 justify-content-end">' + parts.join("") + "</div>";
  }

  function render_rows(rows) {
    var body = document.getElementById("alarm-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="8" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
      .map(function (row) {
        return (
          "<tr><td>" + App.escape_html(row.batch_no) + "</td><td>" +
          App.status_badge(row.alarm_type, "alarm_type") + "</td><td>" +
          App.escape_html(row.trigger_value) + "</td><td>" + App.escape_html(row.threshold) +
          "</td><td>" + App.status_badge(row.status, "alarm") + "</td><td>" +
          App.to_datetime(row.triggered_at) + "</td><td>" +
          App.escape_html(row.confirmed_by || "-") + '</td><td class="text-end">' +
          action_cell(row) + "</td></tr>"
        );
      })
      .join("");
  }

  document.getElementById("alarm-body").addEventListener("click", function (event) {
    var trace_btn = event.target.closest("button[data-trace]");
    if (trace_btn) {
      window.location.href =
        "/trace?batch_no=" + encodeURIComponent(trace_btn.getAttribute("data-trace"));
      return;
    }
    var confirm_btn = event.target.closest("button[data-confirm]");
    if (!confirm_btn) {
      return;
    }
    App.confirm("确认该告警已完成处理？").then(function (ok) {
      if (!ok) {
        return;
      }
      // 追加告警处理备注（可选，最多 200 字）；取消输入则放弃本次确认
      var remark = window.prompt("告警处理备注（可选，最多 200 字）", "");
      if (remark === null) {
        return;
      }
      window.api
        .post("/alarms/" + confirm_btn.getAttribute("data-confirm") + "/confirm", {
          remark: remark.trim().slice(0, 200),
        })
        .then(function () {
          App.toast("告警已确认", "success");
          load_list();
        })
        .catch(function (err) {
          App.toast(err.message || "确认失败", "danger");
        });
    });
  });

  document.getElementById("filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    state.page = 1;
    state.status = document.getElementById("filter-status").value;
    state.alarm_type = document.getElementById("filter-type").value;
    state.batch_no = document.getElementById("filter-batch").value.trim();
    load_list();
  });

  load_list();
})(window);
