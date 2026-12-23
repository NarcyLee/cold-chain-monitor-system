/** P19 邀请码与成员管理页（FR-23）：企业超级管理员生成一次性邀请码并管理本企业成员。 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  var ROLE_TEXT = { operator: "仓库操作员", inspector: "质检员", enterprise_admin: "企业超级管理员" };
  var PAGE_SIZE = 10;
  var state = { page: 1, username: "" };

  if (user.role !== "enterprise_admin") {
    App.toast("仅企业超级管理员可访问本页", "warning");
    window.location.href = "/dashboard";
    return;
  }

  function load_info() {
    window.api.get("/enterprise/info").then(function (data) {
      document.getElementById("ent-name").textContent = data.name || "-";
      document.getElementById("ent-contact").textContent = data.contact_person || "-";
      document.getElementById("ent-phone").textContent = data.contact_phone || "-";
    }).catch(function (err) {
      App.toast(err.message || "企业信息加载失败", "danger");
    });
  }

  function load_invites() {
    window.api.get("/enterprise/invites").then(function (rows) {
      var body = document.getElementById("invite-body");
      var list = rows || [];
      if (!list.length) {
        body.innerHTML = '<tr><td colspan="7" class="empty-hint">暂无邀请码</td></tr>';
        return;
      }
      body.innerHTML = list.map(function (row) {
        var status = row.consumed
          ? '<span class="badge text-bg-secondary">已使用</span>'
          : '<span class="badge text-bg-success">未使用</span>';
        return (
          "<tr>" +
          "<td><code>" + App.escape_html(row.invite_code) + "</code></td>" +
          "<td>" + App.escape_html(ROLE_TEXT[row.target_role] || row.target_role) + "</td>" +
          "<td>" + App.to_datetime(row.expires_at) + "</td>" +
          "<td>" + status + "</td>" +
          "<td>" + App.escape_html(row.consumed_by || "-") + "</td>" +
          "<td>" + App.escape_html(row.created_by || "-") + "</td>" +
          "<td>" + App.to_datetime(row.created_at) + "</td>" +
          "</tr>"
        );
      }).join("");
    }).catch(function (err) {
      App.toast(err.message || "邀请码列表加载失败", "danger");
    });
  }

  function load_members() {
    var query = { page: state.page, page_size: PAGE_SIZE };
    if (state.username) { query.username = state.username; }
    window.api.get("/enterprise/members", query).then(function (data) {
      var rows = data.list || [];
      var body = document.getElementById("member-body");
      if (!rows.length) {
        body.innerHTML = '<tr><td colspan="5" class="empty-hint">暂无成员</td></tr>';
      } else {
        body.innerHTML = rows.map(function (row) {
          var status = row.status === 1
            ? '<span class="badge text-bg-success">启用</span>'
            : '<span class="badge text-bg-secondary">禁用</span>';
          var next = row.status === 1 ? 0 : 1;
          var toggle_text = row.status === 1 ? "禁用" : "启用";
          return (
            "<tr>" +
            "<td>" + App.escape_html(row.username) + "</td>" +
            "<td>" + App.escape_html(ROLE_TEXT[row.role] || row.role) + "</td>" +
            "<td>" + status + "</td>" +
            "<td>" + App.to_datetime(row.created_at) + "</td>" +
            '<td class="text-end">' +
            '<button class="btn btn-sm btn-outline-primary me-1" data-action="toggle" data-id="' +
            row.id + '" data-status="' + next + '">' + toggle_text + "</button>" +
            '<button class="btn btn-sm btn-outline-warning" data-action="reset" data-id="' +
            row.id + '" data-username="' + App.escape_html(row.username) + '">重置密码</button>' +
            "</td></tr>"
          );
        }).join("");
      }
      App.pagination(
        document.getElementById("member-pagination"),
        data.total || 0,
        state.page,
        PAGE_SIZE,
        function (p) { state.page = p; load_members(); }
      );
    }).catch(function (err) {
      App.toast(err.message || "成员列表加载失败", "danger");
    });
  }

  document.getElementById("invite-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var payload = {
      target_role: document.getElementById("invite-role").value,
      expires_hours: Number(document.getElementById("invite-hours").value || 24),
    };
    window.api.post("/enterprise/invites", payload).then(function (data) {
      document.getElementById("invite-result").textContent =
        "邀请码已生成：" + data.invite_code + "（" + (ROLE_TEXT[data.target_role] || data.target_role) +
        "，过期时间 " + App.to_datetime(data.expires_at) + "，一次性使用）";
      document.getElementById("invite-result").classList.remove("d-none");
      load_invites();
    }).catch(function (err) {
      App.toast(err.message || "生成邀请码失败", "danger");
    });
  });

  document.getElementById("member-search-form").addEventListener("submit", function (event) {
    event.preventDefault();
    state.page = 1;
    state.username = document.getElementById("member-keyword").value.trim();
    load_members();
  });

  document.getElementById("member-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-action]");
    if (!btn) { return; }
    var id = btn.getAttribute("data-id");
    var action = btn.getAttribute("data-action");
    if (action === "toggle") {
      window.api.put("/enterprise/members/" + id, { status: Number(btn.getAttribute("data-status")) })
        .then(function () {
          App.toast("成员状态已更新", "success");
          load_members();
        })
        .catch(function (err) { App.toast(err.message || "操作失败", "danger"); });
    } else if (action === "reset") {
      var pwd = window.prompt("为成员 " + (btn.getAttribute("data-username") || "") + " 设置新密码（8~64 位）");
      if (!pwd) { return; }
      window.api.post("/enterprise/members/" + id + "/reset-password", { new_password: pwd })
        .then(function () { App.toast("密码已重置", "success"); })
        .catch(function (err) { App.toast(err.message || "重置密码失败", "danger"); });
    }
  });

  load_info();
  load_invites();
  load_members();
})(window);
