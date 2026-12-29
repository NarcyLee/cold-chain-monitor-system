/** P07 质检页：质检员提交结果（BR-02 备注强制）与质检单查询。 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  // 质检录入：质检员与企业负责人可操作；其余角色只读
  var is_inspector = user.role === "inspector" || user.role === "enterprise_owner";
  var PAGE_SIZE = 10;
  var state = { page: 1 };

  function view_link() {
    var no = document.getElementById("q-batch-no").value.trim();
    return no ? "/trace?batch_no=" + encodeURIComponent(no) : "/trace";
  }

  document.getElementById("q-view-link").addEventListener("click", function (event) {
    event.preventDefault();
    window.open(view_link(), "_blank");
  });

  function load_list() {
    window.api
      .get("/quality-checks", { page: state.page, page_size: PAGE_SIZE })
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
        App.toast(err.message || "加载质检单失败", "danger");
      });
  }

  function render_rows(rows) {
    var body = document.getElementById("q-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="5" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
      .map(function (row) {
        return (
          "<tr><td>" + App.escape_html(row.batch_no) + "</td><td>" +
          App.status_badge(row.result, "quality") + "</td><td>" +
          App.escape_html(row.remark || "-") + "</td><td>" +
          App.escape_html(row.inspector) + "</td><td>" +
          App.to_datetime(row.created_at) + "</td></tr>"
        );
      })
      .join("");
  }

  var submit_btn = document.getElementById("q-submit");
  if (is_inspector) {
    submit_btn.classList.remove("d-none");
  }

  submit_btn.addEventListener("click", function () {
    var batch_no = document.getElementById("q-batch-no").value.trim();
    var result = document.getElementById("q-result").value;
    var remark = document.getElementById("q-remark").value.trim();
    if (!batch_no) {
      App.toast("请输入批次编号", "warning");
      return;
    }
    window.api
      .post("/quality-checks", { batch_no: batch_no, result: result, remark: remark })
      .then(function () {
        App.toast("质检结果已提交", "success");
        state.page = 1;
        load_list();
      })
      .catch(function (err) {
        App.toast(err.message || "提交失败", "danger");
      });
  });

  // 导出质检报告 PDF：管理员可见（data-roles 隐藏质检员），带入当前批次编号
  document.getElementById("q-export-pdf").addEventListener("click", function () {
    window.ReportExport.openPdf({
      batchNo: document.getElementById("q-batch-no").value.trim(),
    });
  });

  load_list();
})(window);
