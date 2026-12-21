/**
 * 通用表格增强工具（Web 功能深化）：为列表页提供本地排序、本地搜索与 CSV 导出。
 *
 * 设计约束：
 * 1. 纯前端增强，不调用任何后端接口、不改变任何业务数据与业务规则；
 * 2. 只操作已渲染到页面上的表格行，不改变各页面原有的数据加载与渲染逻辑；
 * 3. 纯函数（escapeCsv/sortRows/filterRows/toCsv）与 DOM 逻辑分离，便于 Node 单测；
 * 4. 通过 <table data-table-enhance> 声明启用，未声明的表格完全不受影响。
 *
 * 用法：在页面引入本脚本后，给需要增强的 <table> 加 data-table-enhance 属性即可。
 */
(function (window) {
  "use strict";

  /** CSV 字段转义：含逗号/引号/换行时用双引号包裹，内部双引号翻倍。 */
  function escapeCsv(value) {
    var text = value === undefined || value === null ? "" : String(value);
    if (/[",\r\n]/.test(text)) {
      return '"' + text.replace(/"/g, '""') + '"';
    }
    return text;
  }

  /** 稳定排序：按第 index 列文本比较，支持中文与数字；相等时保持原顺序。 */
  function sortRows(rows, index, descending) {
    return rows
      .map(function (row, i) {
        return { row: row, i: i };
      })
      .sort(function (a, b) {
        var av = a.row[index] === undefined ? "" : String(a.row[index]);
        var bv = b.row[index] === undefined ? "" : String(b.row[index]);
        var cmp = 0;
        if (typeof av.localeCompare === "function") {
          cmp = av.localeCompare(bv, "zh-CN", { numeric: true });
        } else {
          cmp = av < bv ? -1 : av > bv ? 1 : 0;
        }
        if (cmp === 0) {
          return a.i - b.i;
        }
        return descending ? -cmp : cmp;
      })
      .map(function (item) {
        return item.row;
      });
  }

  /** 本地关键字过滤：任意单元格包含关键字即保留（不区分大小写）。 */
  function filterRows(rows, keyword) {
    var key = String(keyword === undefined || keyword === null ? "" : keyword)
      .trim()
      .toLowerCase();
    if (!key) {
      return rows.slice();
    }
    return rows.filter(function (row) {
      return row.some(function (cell) {
        return String(cell === undefined || cell === null ? "" : cell)
          .toLowerCase()
          .indexOf(key) !== -1;
      });
    });
  }

  /** 行数组转 CSV 文本：可附带表头行，统一使用 CRLF 换行。 */
  function toCsv(rows, headers) {
    var lines = [];
    if (headers && headers.length) {
      lines.push(headers.map(escapeCsv).join(","));
    }
    rows.forEach(function (row) {
      lines.push(row.map(escapeCsv).join(","));
    });
    return lines.join("\r\n");
  }

  /** 提取一行所有单元格的可见文本。 */
  function cellTexts(tr) {
    return Array.prototype.map.call(
      tr.querySelectorAll("td,th"),
      function (cell) {
        return cell.textContent.trim();
      }
    );
  }

  /** 提取表格全部数据行文本（跳过表头与操作列）。 */
  function extractRows(table, skipLast) {
    var tbody = table.querySelector("tbody");
    if (!tbody) {
      return { headers: [], rows: [] };
    }
    var headers = Array.prototype.map.call(
      table.querySelectorAll("thead th"),
      function (th) {
        return th.textContent.trim();
      }
    );
    var rows = Array.prototype.map.call(
      tbody.querySelectorAll("tr"),
      function (tr) {
        var texts = cellTexts(tr);
        if (skipLast && texts.length) {
          texts = texts.slice(0, -1);
        }
        return texts;
      }
    );
    return { headers: headers, rows: rows };
  }

  /** 把数据行文本写回 tbody（保留每行原有的操作单元格 HTML）。 */
  function applyRows(tbody, orderedTexts, skipLast) {
    var trs = Array.prototype.slice.call(tbody.querySelectorAll("tr"));
    var byText = {};
    trs.forEach(function (tr) {
      var texts = cellTexts(tr);
      var key = texts.slice(0, skipLast ? -1 : texts.length).join("\u0001");
      if (!byText[key]) {
        byText[key] = [];
      }
      byText[key].push(tr);
    });
    orderedTexts.forEach(function (texts) {
      var key = texts.join("\u0001");
      var pool = byText[key] || [];
      if (pool.length) {
        tbody.appendChild(pool.shift());
      }
    });
  }

  /** 前端触发 CSV 文件下载（不经过后端）。 */
  function downloadCsv(filename, csv) {
    var blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  /** 为单个表格挂接排序、搜索与导出能力。 */
  function enhance(table) {
    if (!table || table.getAttribute("data-tt-enhanced") === "1") {
      return;
    }
    table.setAttribute("data-tt-enhanced", "1");

    var tbody = table.querySelector("tbody");
    var ths = Array.prototype.slice.call(table.querySelectorAll("thead th"));
    if (!tbody || !ths.length) {
      return;
    }
    var skipLast = /操作|action/i.test(ths[ths.length - 1].textContent);
    var state = { index: -1, descending: false, keyword: "" };

    // 通过文本映射重排 DOM 行（不触碰业务渲染函数绑定的事件）
    function refresh() {
      var raw = extractRows(table, skipLast);
      var filtered = filterRows(raw.rows, state.keyword);
      var ordered =
        state.index >= 0 ? sortRows(filtered, state.index, state.descending) : filtered;
      applyRows(tbody, ordered, skipLast);
    }

    // 表头点击排序（操作列不可排序）
    ths.forEach(function (th, index) {
      if (skipLast && index === ths.length - 1) {
        return;
      }
      th.style.cursor = "pointer";
      th.setAttribute("title", "点击按此列排序");
      th.addEventListener("click", function () {
        if (state.index === index) {
          state.descending = !state.descending;
        } else {
          state.index = index;
          state.descending = false;
        }
        refresh();
      });
    });

    // 工具栏：本地搜索 + CSV 导出
    var toolbar = document.createElement("div");
    toolbar.className = "d-flex flex-wrap gap-2 align-items-center mb-2";
    var search = document.createElement("input");
    search.type = "search";
    search.className = "form-control form-control-sm";
    search.style.maxWidth = "260px";
    search.placeholder = "本页结果内搜索…";
    search.setAttribute("aria-label", "表格本地搜索");
    var exportBtn = document.createElement("button");
    exportBtn.type = "button";
    exportBtn.className = "btn btn-sm btn-outline-secondary";
    exportBtn.textContent = "导出本页 CSV";
    toolbar.appendChild(search);
    toolbar.appendChild(exportBtn);
    table.parentNode.insertBefore(toolbar, table);

    search.addEventListener("input", function () {
      state.keyword = search.value;
      refresh();
    });
    exportBtn.addEventListener("click", function () {
      var raw = extractRows(table, skipLast);
      var filtered = filterRows(raw.rows, state.keyword);
      var ordered =
        state.index >= 0 ? sortRows(filtered, state.index, state.descending) : filtered;
      var headers = skipLast ? raw.headers.slice(0, -1) : raw.headers;
      downloadCsv("table-export.csv", toCsv(ordered, headers));
    });

    // 数据刷新后自动重应用排序/过滤，保持增强状态
    if (typeof MutationObserver !== "undefined") {
      var observer = new MutationObserver(function () {
        if (state.keyword || state.index >= 0) {
          refresh();
        }
      });
      observer.observe(tbody, { childList: true });
    }
  }

  /** 自动扫描页面上声明启用的表格。 */
  function autoInit() {
    if (typeof document === "undefined") {
      return;
    }
    var tables = document.querySelectorAll("[data-table-enhance]");
    Array.prototype.forEach.call(tables, enhance);
  }

  window.TableTools = {
    escapeCsv: escapeCsv,
    sortRows: sortRows,
    filterRows: filterRows,
    toCsv: toCsv,
    extractRows: extractRows,
    enhance: enhance,
    autoInit: autoInit,
  };

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", autoInit);
    } else {
      autoInit();
    }
  }
})(window);
