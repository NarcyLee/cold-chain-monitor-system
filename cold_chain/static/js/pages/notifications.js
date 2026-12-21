/**
 * P10 站内通知页：列表、按状态/分类/优先级筛选、单条与批量标记已读。
 * FR-16 增强：统计卡片、分类/优先级筛选、一键全部已读、新字段展示（走 v2 接口）。
 * 原有标记已读（单条/批量）仍走原接口，行为不变。
 */
(function (window) {
  "use strict";

  var App = window.App;
  var PAGE_SIZE = 10;
  var state = { page: 1, is_read: "", category: "", priority: "" };

  var CATEGORY_TEXT = { alarm: "告警", quality: "质检", system: "系统" };
  var PRIORITY_TEXT = { high: "高", normal: "中", low: "低" };
  var PRIORITY_CLASS = { high: "text-bg-danger", normal: "text-bg-primary", low: "text-bg-secondary" };

  function selected_ids() {
    var checked = document.querySelectorAll("#notification-body [data-id]:checked");
    return Array.prototype.map.call(checked, function (el) {
      return Number(el.getAttribute("data-id"));
    });
  }

  function render_empty() {
    document.getElementById("notification-body").innerHTML =
      '<tr><td colspan="10" class="text-center text-muted py-4">暂无通知</td></tr>';
  }

  function render_row(item) {
    var unread = Number(item.is_read) === 0;
    var checkbox = unread
      ? '<input class="form-check-input" type="checkbox" data-id="' +
        item.id +
        '" aria-label="选择通知">'
      : "";
    var action = unread
      ? '<button class="btn btn-sm btn-outline-primary" type="button" data-read="' +
        item.id +
        '">标记已读</button>'
      : '<span class="text-muted small">已读</span>';
    var badge =
      '<span class="badge text-bg-' +
      (unread ? "danger" : "secondary") +
      '">' +
      (unread ? "未读" : "已读") +
      "</span>";
    var cat =
      '<span class="badge text-bg-info">' +
      (CATEGORY_TEXT[item.category] || item.category || "-") +
      "</span>";
    var pri =
      '<span class="badge ' +
      (PRIORITY_CLASS[item.priority] || "text-bg-secondary") +
      '">' +
      (PRIORITY_TEXT[item.priority] || item.priority || "-") +
      "</span>";
    return (
      "<tr><td>" +
      checkbox +
      "</td><td>" +
      badge +
      "</td><td>" +
      cat +
      "</td><td>" +
      pri +
      "</td><td>" +
      App.escape_html(item.title) +
      '</td><td class="small text-muted">' +
      App.escape_html(item.content) +
      "</td><td>" +
      App.escape_html(item.batch_no) +
      "</td><td>" +
      App.to_datetime(item.created_at) +
      "</td><td>" +
      (item.read_at ? App.to_datetime(item.read_at) : "-") +
      '</td><td class="text-end">' +
      action +
      "</td></tr>"
    );
  }

  function load_list() {
    var query = { page: state.page, page_size: PAGE_SIZE };
    if (state.is_read !== "") { query.is_read = state.is_read; }
    if (state.category !== "") { query.category = state.category; }
    if (state.priority !== "") { query.priority = state.priority; }
    window.api
      .get("/notifications/v2", query)
      .then(function (data) {
        var items = data.list || [];
        document.getElementById("notification-body").innerHTML = items.length
          ? items.map(render_row).join("")
          : "";
        if (!items.length) { render_empty(); }
        document.getElementById("check-all").checked = false;
        App.pagination(
          document.getElementById("pagination"),
          data.total || 0,
          state.page,
          PAGE_SIZE,
          function (page) {
            state.page = page;
            load_list();
          }
        );
      })
      .catch(function (err) {
        App.toast(err.message || "加载通知失败", "danger");
      });
  }

  /** FR-16：加载本人通知统计卡片。 */
  function load_stats() {
    window.api
      .get("/notifications/stats")
      .then(function (data) {
        document.getElementById("notify-unread").textContent = data.unread || 0;
        var cat = {};
        (data.by_category || []).forEach(function (x) { cat[x.category] = x.count; });
        document.getElementById("notify-cat-alarm").textContent = cat.alarm || 0;
        document.getElementById("notify-cat-quality").textContent = cat.quality || 0;
        var pri = {};
        (data.by_priority || []).forEach(function (x) { pri[x.priority] = x.count; });
        document.getElementById("notify-pri-high").textContent = pri.high || 0;
      })
      .catch(function (err) {
        App.toast(err.message || "统计加载失败", "danger");
      });
  }

  function mark_read(id) {
    window.api
      .put("/notifications/" + id + "/read")
      .then(function () {
        App.toast("已标记为已读", "success");
        App.refresh_unread();
        load_stats();
        load_list();
      })
      .catch(function (err) {
        App.toast(err.message || "标记失败", "danger");
      });
  }

  function mark_selected() {
    var ids = selected_ids();
    if (!ids.length) {
      App.toast("请先勾选未读通知", "warning");
      return;
    }
    window.api
      .put("/notifications/read", { ids: ids })
      .then(function (data) {
        App.toast("已标记 " + ((data && data.updated) || 0) + " 条通知", "success");
        App.refresh_unread();
        load_stats();
        load_list();
      })
      .catch(function (err) {
        App.toast(err.message || "批量标记失败", "danger");
      });
  }

  /** FR-16：一键将本人全部未读标为已读。 */
  function mark_all() {
    window.api
      .put("/notifications/read-all")
      .then(function (data) {
        App.toast("已全部标记，共 " + ((data && data.updated) || 0) + " 条", "success");
        App.refresh_unread();
        load_stats();
        load_list();
      })
      .catch(function (err) {
        App.toast(err.message || "一键已读失败", "danger");
      });
  }

  document.getElementById("filter-form").addEventListener("submit", function (event) {
    event.preventDefault();
    state.is_read = document.getElementById("filter-read").value;
    state.category = document.getElementById("filter-category").value;
    state.priority = document.getElementById("filter-priority").value;
    state.page = 1;
    load_list();
  });

  document.getElementById("notification-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-read]");
    if (btn) {
      mark_read(btn.getAttribute("data-read"));
    }
  });

  document.getElementById("check-all").addEventListener("change", function (event) {
    var checked = event.target.checked;
    Array.prototype.forEach.call(
      document.querySelectorAll("#notification-body [data-id]"),
      function (el) {
        el.checked = checked;
      }
    );
  });

  document.getElementById("read-selected-btn").addEventListener("click", mark_selected);
  document.getElementById("read-all-btn").addEventListener("click", mark_all);

  load_stats();
  load_list();
})(window);
