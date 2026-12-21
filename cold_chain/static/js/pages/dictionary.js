/**
 * P16 数据字典与参数配置页：双标签（字典/参数），查询全员只读，维护仅管理员。
 * 字典仅术语展示，不改变业务判定；参数仅展示维护，不接入业务规则。
 * 依赖 window.App 与 window.api。
 */
(function (window) {
  "use strict";

  var App = window.App;
  var PAGE_SIZE = 10;
  var dictState = { page: 1, dict_type: "", keyword: "" };
  var configState = { page: 1, config_group: "", keyword: "" };

  function switch_tab(tab) {
    var isDict = tab === "dict";
    document.getElementById("tab-dict").classList.toggle("d-none", !isDict);
    document.getElementById("tab-config").classList.toggle("d-none", isDict);
    Array.prototype.forEach.call(
      document.querySelectorAll("#dict-tab-bar [data-tab]"),
      function (btn) {
        btn.classList.toggle("active", btn.getAttribute("data-tab") === tab);
      }
    );
  }

  function status_badge(enabled) {
    var on = Number(enabled) === 1;
    return '<span class="badge text-bg-' + (on ? "success" : "secondary") +
      '">' + (on ? "启用" : "停用") + "</span>";
  }

  function load_dict() {
    var query = { page: dictState.page, page_size: PAGE_SIZE };
    if (dictState.dict_type) { query.dict_type = dictState.dict_type; }
    if (dictState.keyword) { query.keyword = dictState.keyword; }
    window.api
      .get("/data-dicts", query)
      .then(function (data) {
        var rows = data.list || [];
        document.getElementById("dict-body").innerHTML = rows.length
          ? rows.map(function (r) {
              return "<tr><td>" + App.escape_html(r.dict_type) + "</td><td>" +
                App.escape_html(r.code) + "</td><td>" + App.escape_html(r.label) +
                "</td><td class='small text-muted'>" + App.escape_html(r.description || "-") +
                "</td><td>" + App.escape_html(r.sort_order) + "</td><td>" +
                status_badge(r.enabled) + "</td><td class='text-end'>" +
                '<button class="btn btn-sm btn-outline-primary" type="button" data-dict-edit="' +
                r.id + '">修改</button></td></tr>';
            }).join("")
          : '<tr><td colspan="7" class="empty-hint">暂无数据</td></tr>';
        App.pagination(
          document.getElementById("dict-pagination"), data.total || 0,
          dictState.page, PAGE_SIZE,
          function (p) { dictState.page = p; load_dict(); }
        );
      })
      .catch(function (err) { App.toast(err.message || "字典加载失败", "danger"); });
  }

  function load_config() {
    var query = { page: configState.page, page_size: PAGE_SIZE };
    if (configState.config_group) { query.config_group = configState.config_group; }
    if (configState.keyword) { query.keyword = configState.keyword; }
    window.api
      .get("/system-configs", query)
      .then(function (data) {
        var rows = data.list || [];
        document.getElementById("config-body").innerHTML = rows.length
          ? rows.map(function (r) {
              return "<tr><td>" + App.escape_html(r.config_key) + "</td><td>" +
                App.escape_html(r.config_value) + "</td><td>" + App.escape_html(r.config_group) +
                "</td><td class='small text-muted'>" + App.escape_html(r.description || "-") +
                "</td><td>" + App.escape_html(r.value_type) + "</td><td>" +
                status_badge(r.enabled) + "</td><td class='text-end'>" +
                '<button class="btn btn-sm btn-outline-primary" type="button" data-config-edit="' +
                r.id + '">修改</button></td></tr>';
            }).join("")
          : '<tr><td colspan="7" class="empty-hint">暂无数据</td></tr>';
        App.pagination(
          document.getElementById("config-pagination"), data.total || 0,
          configState.page, PAGE_SIZE,
          function (p) { configState.page = p; load_config(); }
        );
      })
      .catch(function (err) { App.toast(err.message || "参数加载失败", "danger"); });
  }

  function create_dict() {
    var data = {
      dict_type: document.getElementById("d-type").value.trim(),
      code: document.getElementById("d-code").value.trim(),
      label: document.getElementById("d-label").value.trim(),
      description: document.getElementById("d-desc").value.trim(),
    };
    window.api.post("/data-dicts", data)
      .then(function () {
        window.bootstrap.Modal.getOrCreateInstance(document.getElementById("dict-modal")).hide();
        App.toast("新增成功", "success");
        load_dict();
      })
      .catch(function (err) { App.toast(err.message || "新增失败", "danger"); });
  }

  function create_config() {
    var data = {
      config_key: document.getElementById("c-key").value.trim(),
      config_value: document.getElementById("c-value").value.trim(),
      config_group: document.getElementById("c-group").value.trim(),
      description: document.getElementById("c-desc").value.trim(),
    };
    window.api.post("/system-configs", data)
      .then(function () {
        window.bootstrap.Modal.getOrCreateInstance(document.getElementById("config-modal")).hide();
        App.toast("新增成功", "success");
        load_config();
      })
      .catch(function (err) { App.toast(err.message || "新增失败", "danger"); });
  }

  document.getElementById("dict-tab-bar").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-tab]");
    if (btn) { switch_tab(btn.getAttribute("data-tab")); }
  });

  document.getElementById("dict-filter-form").addEventListener("submit", function (e) {
    e.preventDefault();
    dictState.page = 1;
    dictState.dict_type = document.getElementById("dict-type").value.trim();
    dictState.keyword = document.getElementById("dict-keyword").value.trim();
    load_dict();
  });

  document.getElementById("config-filter-form").addEventListener("submit", function (e) {
    e.preventDefault();
    configState.page = 1;
    configState.config_group = document.getElementById("config-group").value.trim();
    configState.keyword = document.getElementById("config-keyword").value.trim();
    load_config();
  });

  document.getElementById("dict-create-btn").addEventListener("click", function () {
    window.bootstrap.Modal.getOrCreateInstance(document.getElementById("dict-modal")).show();
  });
  document.getElementById("config-create-btn").addEventListener("click", function () {
    window.bootstrap.Modal.getOrCreateInstance(document.getElementById("config-modal")).show();
  });
  document.getElementById("d-save").addEventListener("click", create_dict);
  document.getElementById("c-save").addEventListener("click", create_config);

  load_dict();
  load_config();
})(window);
