/**
 * 扫码质检纯函数前端单元测试（Node 内置 node:test，无需额外依赖）。
 *
 * uniapp/utils/scan.js 为 ESM（export），Node vm 不能直接加载。这里读取源码，
 * 去掉 export 关键字后在沙箱中运行，取出纯函数验证：
 * parseScanCode / buildLookupPath / normalizeLookup。
 * 运行：npm run test:web
 */

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SCRIPT = path.join(__dirname, "..", "uniapp", "utils", "scan.js");

/** 读取 ESM 源码，去掉 export 前缀后放入沙箱，返回三个纯函数。 */
function loadScanTools() {
  const code = fs
    .readFileSync(SCRIPT, "utf-8")
    .replace(/export\s+function/g, "function");
  const sandbox = {};
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: "scan.js" });
  return {
    parseScanCode: sandbox.parseScanCode,
    buildLookupPath: sandbox.buildLookupPath,
    normalizeLookup: sandbox.normalizeLookup,
  };
}

test("parseScanCode：纯批次编号文本", () => {
  const { parseScanCode } = loadScanTools();
  assert.equal(parseScanCode("B001"), "B001");
  assert.equal(parseScanCode("  B001  "), "B001");
});

test("parseScanCode：空值返回 null", () => {
  const { parseScanCode } = loadScanTools();
  assert.equal(parseScanCode(null), null);
  assert.equal(parseScanCode(undefined), null);
  assert.equal(parseScanCode("   "), null);
});

test("parseScanCode：JSON 载荷取 batch_no", () => {
  const { parseScanCode } = loadScanTools();
  assert.equal(parseScanCode('{"batch_no":"B002"}'), "B002");
  assert.equal(parseScanCode('{"batchNo":"B003"}'), "B003");
  assert.equal(parseScanCode('{"batch":"B004"}'), "B004");
});

test("parseScanCode：URL query 取 batch_no", () => {
  const { parseScanCode } = loadScanTools();
  assert.equal(parseScanCode("https://x/trace?batch_no=B005"), "B005");
  assert.equal(parseScanCode("https://x/trace?foo=1&batch_no=B006&bar=2"), "B006");
  assert.equal(parseScanCode("https://x/trace?batch_no=B%20007"), "B 007");
});

test("parseScanCode：URL path 末段取批次编号", () => {
  const { parseScanCode } = loadScanTools();
  assert.equal(parseScanCode("https://x/trace/B008"), "B008");
  assert.equal(parseScanCode("https://x/api/batches/lookup/B009"), "B009");
});

test("parseScanCode：非法 JSON 回退为纯文本", () => {
  const { parseScanCode } = loadScanTools();
  assert.equal(parseScanCode("{bad json}"), "{bad json}");
});

test("parseScanCode：超长文本返回 null", () => {
  const { parseScanCode } = loadScanTools();
  assert.equal(parseScanCode("B".repeat(129)), null);
});

test("buildLookupPath：正确编码批次编号", () => {
  const { buildLookupPath } = loadScanTools();
  assert.equal(buildLookupPath("B001"), "/batches/lookup/B001");
  assert.equal(buildLookupPath("B 001"), "/batches/lookup/B%20001");
});

test("normalizeLookup：有效数据保留精简字段", () => {
  const { normalizeLookup } = loadScanTools();
  const result = normalizeLookup({
    batch_no: "B001",
    product_name: "番茄",
    category: "蔬菜",
    status: "new",
    created_at: "2026-01-01 08:00:00",
    internal: "应被丢弃",
  });
  // 沙箱对象与主 realm 原型不同，逐字段断言而非 deepEqual
  assert.equal(result.batch_no, "B001");
  assert.equal(result.product_name, "番茄");
  assert.equal(result.category, "蔬菜");
  assert.equal(result.status, "new");
  assert.equal(result.created_at, "2026-01-01 08:00:00");
  assert.equal(result.internal, undefined);
});

test("normalizeLookup：无效数据返回 null", () => {
  const { normalizeLookup } = loadScanTools();
  assert.equal(normalizeLookup(null), null);
  assert.equal(normalizeLookup({}), null);
  assert.equal(normalizeLookup({ product_name: "无编号" }), null);
});

test("normalizeLookup：缺失可选字段补空串", () => {
  const { normalizeLookup } = loadScanTools();
  const result = normalizeLookup({ batch_no: "B001" });
  assert.equal(result.product_name, "");
  assert.equal(result.status, "");
  assert.equal(result.created_at, "");
});
