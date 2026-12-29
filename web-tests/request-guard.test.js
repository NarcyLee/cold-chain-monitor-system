/**
 * 请求模块内部健壮性纯函数单测（Node 内置 node:test）。
 * uniapp/utils/request-guard.js 为 ESM，读取源码去掉 export 后在沙箱运行，
 * 验证参数校验、HTTP 分流、响应非空/字段存在性、超时熔断与状态兜底。
 * 运行：npm run test:web
 */

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SCRIPT = path.join(__dirname, "..", "uniapp", "utils", "request-guard.js");

function loadGuard() {
  const code = fs.readFileSync(SCRIPT, "utf8").replace(/^export\s+/gm, "");
  const sandbox = {};
  vm.createContext(sandbox);
  vm.runInContext(
    code +
      "\nthis.__G__={make_error,normalize_base_url,validate_args,normalize_query,classify_http_status,parse_body,normalize_response,create_circuit,DEFAULT_TIMEOUT_MS,CIRCUIT_FAIL_THRESHOLD,CIRCUIT_COOLDOWN_MS};",
    sandbox
  );
  return sandbox.__G__;
}

const G = loadGuard();

test("参数合法性/判空/类型校验全部拦截且不抛异常", () => {
  assert.equal(G.validate_args("GET", "/batches", undefined, undefined, "http://127.0.0.1:5000").ok, true);
  assert.equal(G.validate_args("get", "/batches", undefined, undefined, "http://127.0.0.1:5000").method, "GET");
  assert.equal(G.validate_args("PATCH", "/batches", undefined, undefined, "http://127.0.0.1:5000").ok, false);
  assert.equal(G.validate_args("GET", "", undefined, undefined, "http://127.0.0.1:5000").ok, false);
  assert.equal(G.validate_args("GET", "batches", undefined, undefined, "http://127.0.0.1:5000").ok, false);
  assert.equal(G.validate_args("POST", "/batches", 123, undefined, "http://127.0.0.1:5000").ok, false);
  assert.equal(G.validate_args("GET", "/batches", undefined, [], "http://127.0.0.1:5000").ok, false);
  assert.equal(G.validate_args("GET", "/batches", undefined, undefined, "ftp://bad").ok, false);
  assert.equal(G.validate_args(null, null, null, null, null).ok, false);
});

test("服务地址规范化与查询串编码健壮", () => {
  assert.equal(G.normalize_base_url("http://192.168.1.100:5000///"), "http://192.168.1.100:5000");
  assert.equal(G.normalize_base_url(""), "");
  assert.equal(G.normalize_base_url("not-a-url"), "");
  assert.equal(G.normalize_query(null), "");
  assert.equal(G.normalize_query({ page: 1, batch_no: "", status: "in_storage" }), "?page=1&status=in_storage");
});

test("HTTP 4xx/5xx 分流映射与 2xx 放行", () => {
  assert.equal(G.classify_http_status(200), null);
  assert.equal(G.classify_http_status(401).code, 1002);
  assert.equal(G.classify_http_status(403).code, 1003);
  assert.equal(G.classify_http_status(429).code, 1006);
  assert.equal(G.classify_http_status(500).code, 1005);
  assert.equal(G.classify_http_status(0).code, 1005);
  assert.equal(G.classify_http_status(404).code, 1004);
});

test("响应安全解析、非空与字段存在性兜底", () => {
  assert.equal(Object.keys(G.parse_body("not json")).length, 0);
  assert.equal(Object.keys(G.parse_body(null)).length, 0);
  assert.equal(G.parse_body('{"code":0,"data":{"list":[]}}').code, 0);
  const ok = G.normalize_response('{"code":0,"data":{"list":[]}}', 200);
  assert.equal(ok.ok, true);
  assert.ok(ok.data.list);
  const missing = G.normalize_response('{"code":0}', 200);
  assert.equal(missing.ok, true);
  assert.equal(Object.keys(missing.data).length, 0);
  const empty = G.normalize_response("", 200);
  assert.equal(empty.ok, false);
  const no_code = G.normalize_response('{"data":{}}', 200);
  assert.equal(no_code.ok, false);
  const biz = G.normalize_response('{"code":2001,"message":"账号或密码错误"}', 200);
  assert.equal(biz.ok, false);
  assert.equal(biz.error.code, 2001);
  assert.equal(biz.error.message, "账号或密码错误");
  const srv = G.normalize_response("upstream error", 502);
  assert.equal(srv.ok, false);
  assert.equal(srv.error.code, 1005);
});

test("超时熔断：连续失败达阈值后冷却，成功重置", () => {
  let now = 1000;
  const c = G.create_circuit({ threshold: 3, cooldown: 10000, now: () => now });
  assert.equal(c.allow(), true);
  c.record_failure();
  c.record_failure();
  assert.equal(c.allow(), true);
  c.record_failure();
  assert.equal(c.allow(), false);
  now += 10000;
  assert.equal(c.allow(), true);
  c.record_failure();
  c.record_success();
  assert.equal(c.allow(), true);
  assert.equal(c.state().failures, 0);
});
