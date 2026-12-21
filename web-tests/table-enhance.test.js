/**
 * 表格增强工具的前端单元测试（Node 内置 node:test，无需额外依赖）。
 *
 * 用 vm 沙箱加载 table-enhance.js：注入一个 fake window（无 document），
 * 使 autoInit 跳过 DOM 逻辑，仅验证可独立测试的纯函数：
 * escapeCsv / sortRows / filterRows / toCsv。
 * 运行：npm run test:web
 */

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SCRIPT = path.join(
  __dirname,
  "..",
  "cold_chain",
  "static",
  "js",
  "table-enhance.js"
);

/** 在沙箱里加载脚本，返回挂载到 fake window 上的 TableTools。 */
function loadTools() {
  const sandbox = { window: {} };
  vm.createContext(sandbox);
  const code = fs.readFileSync(SCRIPT, "utf-8");
  vm.runInContext(code, sandbox, { filename: "table-enhance.js" });
  return sandbox.window.TableTools;
}

test("工具模块导出全部纯函数", () => {
  const tools = loadTools();
  for (const name of ["escapeCsv", "sortRows", "filterRows", "toCsv", "extractRows", "enhance", "autoInit"]) {
    assert.equal(typeof tools[name], "function", `${name} 应为函数`);
  }
});

test("escapeCsv：普通值原样，特殊字符加引号并转义双引号", () => {
  const { escapeCsv } = loadTools();
  assert.equal(escapeCsv("hello"), "hello");
  assert.equal(escapeCsv(""), "");
  assert.equal(escapeCsv(null), "");
  assert.equal(escapeCsv(undefined), "");
  assert.equal(escapeCsv(123), "123");
  assert.equal(escapeCsv("a,b"), '"a,b"');
  assert.equal(escapeCsv('a"b'), '"a""b"');
  assert.equal(escapeCsv("a\nb"), '"a\nb"');
  assert.equal(escapeCsv("a\rb"), '"a\rb"');
});

test("sortRows：按列升序/降序，稳定排序，保持原数组不变", () => {
  const { sortRows } = loadTools();
  const rows = [
    ["B2", "在库"],
    ["B1", "新建"],
    ["B3", "转运中"],
  ];
  const asc = sortRows(rows, 0, false);
  assert.deepEqual(
    asc.map((r) => r[0]),
    ["B1", "B2", "B3"]
  );
  const desc = sortRows(rows, 0, true);
  assert.deepEqual(
    desc.map((r) => r[0]),
    ["B3", "B2", "B1"]
  );
  // 原数组未被修改
  assert.equal(rows[0][0], "B2");
});

test("sortRows：数值列按数字而非字符串比较", () => {
  const { sortRows } = loadTools();
  const rows = [["10"], ["2"], ["1"]];
  const asc = sortRows(rows, 0, false);
  assert.deepEqual(
    asc.map((r) => r[0]),
    ["1", "2", "10"]
  );
});

test("sortRows：相等值保持稳定顺序", () => {
  const { sortRows } = loadTools();
  const rows = [
    ["x", 1],
    ["x", 2],
    ["x", 3],
  ];
  const asc = sortRows(rows, 0, false);
  assert.deepEqual(
    asc.map((r) => r[1]),
    [1, 2, 3]
  );
});

test("filterRows：关键字匹配任意单元格，不区分大小写，空关键字返回全部", () => {
  const { filterRows } = loadTools();
  const rows = [
    ["B001", "苹果", "在库"],
    ["B002", "香蕉", "转运中"],
    ["B003", "苹果", "新建"],
  ];
  assert.equal(filterRows(rows, "苹果").length, 2);
  assert.equal(filterRows(rows, "B002").length, 1);
  assert.equal(filterRows(rows, "在库").length, 1);
  assert.equal(filterRows(rows, "").length, 3);
  assert.equal(filterRows(rows, "  ").length, 3);
  assert.equal(filterRows(rows, "不存在").length, 0);
});

test("filterRows：大小写与前后空格归一化", () => {
  const { filterRows } = loadTools();
  const rows = [["Batch-ABC"], ["batch-xyz"]];
  assert.equal(filterRows(rows, "BATCH-ABC").length, 1);
  assert.equal(filterRows(rows, "  batch-xyz  ").length, 1);
});

test("toCsv：无表头时仅输出数据行，含表头时首行为表头", () => {
  const { toCsv } = loadTools();
  const rows = [
    ["B1", "苹果"],
    ["B2", "香蕉"],
  ];
  assert.equal(toCsv(rows), "B1,苹果\r\nB2,香蕉");
  assert.equal(
    toCsv(rows, ["批次", "品名"]),
    "批次,品名\r\nB1,苹果\r\nB2,香蕉"
  );
});

test("toCsv：对含逗号/引号的单元格正确转义", () => {
  const { toCsv } = loadTools();
  const rows = [['a,b', '说"你好"']];
  assert.equal(toCsv(rows), '"a,b","说""你好"""');
});

test("组合：先过滤再排序再导出，端到端一致", () => {
  const { filterRows, sortRows, toCsv } = loadTools();
  const rows = [
    ["B3", "苹果", "在库"],
    ["B1", "香蕉", "新建"],
    ["B2", "苹果", "转运中"],
  ];
  const filtered = filterRows(rows, "苹果");
  const sorted = sortRows(filtered, 0, false);
  assert.equal(
    toCsv(sorted, ["批次", "品名", "状态"]),
    "批次,品名,状态\r\nB2,苹果,转运中\r\nB3,苹果,在库"
  );
});
