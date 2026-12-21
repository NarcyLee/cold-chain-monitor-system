/**
 * 离线队列存储/调度层前端单元测试（Node 内置 node:test，无需额外依赖）。
 *
 * 两个 ESM 模块（offline-queue.js / offline-store.js）含跨模块 import，
 * Node vm 不能直接加载。这里读取源码后改写：
 *   1. export const/function → var/function（vm 中 const 不挂全局）；
 *   2. import {...} from "./offline-queue.js" → 从沙箱已加载的 __queue 解构；
 * 注入 fake uni（内存 storage）与 fake api，验证入队/容量/补传/重试/清理。
 * 运行：npm run test:web
 */

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const QUEUE_FILE = path.join(__dirname, "..", "uniapp", "utils", "offline-queue.js");
const STORE_FILE = path.join(__dirname, "..", "uniapp", "utils", "offline-store.js");

/** 构造内存 uni：get/setStorageSync 基于 Map。 */
function makeUni(initial) {
  const store = new Map();
  if (initial !== undefined) {
    store.set("cc_quality_offline_queue", JSON.stringify(initial));
  }
  return {
    getStorageSync: (k) => (store.has(k) ? store.get(k) : ""),
    setStorageSync: (k, v) => store.set(k, v),
    _raw: store,
  };
}

/** 在同一沙箱加载两个模块，返回 offline-store 的导出符号。 */
function loadStore(initial) {
  const sandbox = { uni: makeUni(initial), console };
  vm.createContext(sandbox);
  const queueCode = fs
    .readFileSync(QUEUE_FILE, "utf-8")
    .replace(/export\s+const/g, "var")
    .replace(/export\s+function/g, "function");
  vm.runInContext(queueCode, sandbox, { filename: "offline-queue.js" });
  // 把队列模块导出收集到 __queue 对象
  vm.runInContext(
    "var __queue = { QUEUE_STATUS, QUEUE_MAX_SIZE, createRecord, transition, normalizeQueue, dueRecords, summarize, activeRecords };",
    sandbox
  );
  const storeCode = fs
    .readFileSync(STORE_FILE, "utf-8")
    .replace(/import\s*\{[\s\S]*?\}\s*from\s*"\.\/offline-queue\.js";/, "var { QUEUE_STATUS, QUEUE_MAX_SIZE, activeRecords, createRecord, dueRecords, normalizeQueue, summarize, transition } = __queue;")
    .replace(/export\s+const/g, "var")
    .replace(/export\s+async\s+function/g, "async function")
    .replace(/export\s+function/g, "function");
  vm.runInContext(storeCode, sandbox, { filename: "offline-store.js" });
  return {
    uni: sandbox.uni,
    QUEUE_STORAGE_KEY: sandbox.QUEUE_STORAGE_KEY,
    loadQueue: sandbox.loadQueue,
    saveQueue: sandbox.saveQueue,
    enqueue: sandbox.enqueue,
    removeRecord: sandbox.removeRecord,
    retryRecord: sandbox.retryRecord,
    flushQueue: sandbox.flushQueue,
    getQueueStats: sandbox.getQueueStats,
    getActiveQueue: sandbox.getActiveQueue,
  };
}

const PAYLOAD = { batch_no: "B001", result: "pass", remark: "" };

test("导出符号齐全", () => {
  const s = loadStore();
  for (const name of [
    "QUEUE_STORAGE_KEY",
    "loadQueue",
    "saveQueue",
    "enqueue",
    "removeRecord",
    "retryRecord",
    "flushQueue",
    "getQueueStats",
    "getActiveQueue",
  ]) {
    assert.ok(s[name], `${name} 应存在`);
  }
  assert.equal(s.QUEUE_STORAGE_KEY, "cc_quality_offline_queue");
});

test("loadQueue：空存储返回空数组", () => {
  const s = loadStore();
  assert.equal(s.loadQueue(s.uni).length, 0);
});

test("loadQueue：损坏数据返回空数组不抛错", () => {
  const uni = makeUni();
  uni.setStorageSync("cc_quality_offline_queue", "{bad json");
  const s = loadStore();
  s.uni = uni;
  assert.equal(s.loadQueue(uni).length, 0);
});

test("enqueue：入队成功并持久化", () => {
  const s = loadStore();
  const res = s.enqueue(s.uni, PAYLOAD, 1000, "q1");
  assert.equal(res.ok, true);
  assert.equal(res.record.id, "q1");
  const queue = s.loadQueue(s.uni);
  assert.equal(queue.length, 1);
  assert.equal(queue[0].payload.batch_no, "B001");
});

test("enqueue：容量上限拒绝入队", () => {
  const full = Array.from({ length: 50 }, (_, i) => ({
    id: "q" + i,
    payload: PAYLOAD,
    status: "pending",
  }));
  const s = loadStore(full);
  const res = s.enqueue(s.uni, PAYLOAD, 1000, "overflow");
  assert.equal(res.ok, false);
  assert.equal(res.reason, "full");
  assert.equal(s.loadQueue(s.uni).length, 50);
});

test("removeRecord：删除指定记录", () => {
  const s = loadStore();
  s.enqueue(s.uni, PAYLOAD, 1000, "q1");
  s.enqueue(s.uni, { ...PAYLOAD, batch_no: "B002" }, 1000, "q2");
  assert.equal(s.removeRecord(s.uni, "q1", 1100), true);
  const ids = s.loadQueue(s.uni).map((r) => r.id);
  assert.equal(ids.length, 1);
  assert.equal(ids[0], "q2");
});

test("retryRecord：conflict 重置为 pending", () => {
  const s = loadStore([
    {
      id: "c1",
      payload: PAYLOAD,
      status: "conflict",
      attempts: 3,
      last_error: { code: 5001, message: "备注必填" },
    },
  ]);
  const result = s.retryRecord(s.uni, "c1", 2000);
  assert.equal(result.status, "pending");
  assert.equal(result.attempts, 0);
  assert.equal(result.last_error, null);
});

test("flushQueue：联网补传成功并清理队列", async () => {
  const s = loadStore([
    { id: "p1", payload: PAYLOAD, status: "pending" },
    { id: "p2", payload: { ...PAYLOAD, batch_no: "B002" }, status: "pending" },
  ]);
  const api = { post: async () => ({}) };
  const summary = await s.flushQueue({ uni: s.uni, api }, 1000);
  assert.equal(summary.total, 2);
  assert.equal(summary.succeeded, 2);
  assert.equal(s.getActiveQueue(s.uni).length, 0); // done 已清理
});

test("flushQueue：可重试失败落 failed 并设退避", async () => {
  const s = loadStore([{ id: "p1", payload: PAYLOAD, status: "pending" }]);
  const api = { post: async () => { throw { code: -1, message: "网络异常" }; } };
  const summary = await s.flushQueue({ uni: s.uni, api }, 1000);
  assert.equal(summary.failed, 1);
  const q = s.loadQueue(s.uni);
  assert.equal(q[0].status, "failed");
  assert.equal(q[0].next_retry_at, 1000 + 5000);
});

test("flushQueue：业务冲突落 conflict 不自动重试", async () => {
  const s = loadStore([{ id: "p1", payload: PAYLOAD, status: "pending" }]);
  const api = { post: async () => { throw { code: 5001, message: "备注必填" }; } };
  const summary = await s.flushQueue({ uni: s.uni, api }, 1000);
  assert.equal(summary.conflict, 1);
  const q = s.loadQueue(s.uni);
  assert.equal(q[0].status, "conflict");
  assert.equal(q[0].next_retry_at, 0);
});

test("flushQueue：conflict 记录不被自动提交", async () => {
  let calls = 0;
  const s = loadStore([
    { id: "c1", payload: PAYLOAD, status: "conflict", last_error: { code: 5001, message: "x" } },
  ]);
  const api = { post: async () => { calls += 1; return {}; } };
  const summary = await s.flushQueue({ uni: s.uni, api }, 999999);
  assert.equal(summary.total, 0);
  assert.equal(calls, 0);
});

test("flushQueue：未到重试时间的 failed 不自动提交", async () => {
  let calls = 0;
  const s = loadStore([
    { id: "f1", payload: PAYLOAD, status: "failed", attempts: 1, next_retry_at: 9000 },
  ]);
  const api = { post: async () => { calls += 1; return {}; } };
  const summary = await s.flushQueue({ uni: s.uni, api }, 5000);
  assert.equal(summary.total, 0);
  assert.equal(calls, 0);
});

test("组合：失败→到重试时间→重试成功清理", async () => {
  let attempt = 0;
  const api = {
    post: async () => {
      attempt += 1;
      if (attempt === 1) {
        throw { code: -1, message: "网络异常" };
      }
      return {};
    },
  };
  const s = loadStore([{ id: "p1", payload: PAYLOAD, status: "pending" }]);
  await s.flushQueue({ uni: s.uni, api }, 1000); // 失败，next_retry_at=6000
  assert.equal(s.loadQueue(s.uni)[0].status, "failed");
  const summary = await s.flushQueue({ uni: s.uni, api }, 7000); // 到期补传成功
  assert.equal(summary.succeeded, 1);
  assert.equal(s.getActiveQueue(s.uni).length, 0);
});

test("getQueueStats：各状态汇总", () => {
  const s = loadStore([
    { id: "p", payload: PAYLOAD, status: "pending" },
    { id: "c", payload: PAYLOAD, status: "conflict" },
  ]);
  const stats = s.getQueueStats(s.uni);
  assert.equal(stats.total, 2);
  assert.equal(stats.pending, 1);
  assert.equal(stats.conflict, 1);
});
