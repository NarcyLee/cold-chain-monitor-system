/**
 * 离线质检队列状态机前端单元测试（Node 内置 node:test，无需额外依赖）。
 *
 * uniapp/utils/offline-queue.js 为 ESM（export），Node vm 不能直接加载。
 * 这里读取源码，去掉 export 关键字后在沙箱中运行，取出纯函数验证：
 * 状态转换 / 错误分类 / 退避 / 崩溃恢复 / 待提交筛选 / 汇总。
 * 运行：npm run test:web
 */

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SCRIPT = path.join(__dirname, "..", "uniapp", "utils", "offline-queue.js");

/** 读取 ESM 源码，去掉 export 前缀后放入沙箱，返回全部导出符号。 */
function loadQueueTools() {
  const code = fs
    .readFileSync(SCRIPT, "utf-8")
    // vm 沙箱中 const 不挂到全局对象，改 var 才能取出；function 本身即全局
    .replace(/export\s+const/g, "var")
    .replace(/export\s+function/g, "function");
  const sandbox = {};
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: "offline-queue.js" });
  return {
    QUEUE_STATUS: sandbox.QUEUE_STATUS,
    RETRYABLE_CODES: sandbox.RETRYABLE_CODES,
    RETRY_BASE_MS: sandbox.RETRY_BASE_MS,
    RETRY_MAX_MS: sandbox.RETRY_MAX_MS,
    QUEUE_MAX_SIZE: sandbox.QUEUE_MAX_SIZE,
    isRetryableError: sandbox.isRetryableError,
    computeRetryDelay: sandbox.computeRetryDelay,
    createRecord: sandbox.createRecord,
    transition: sandbox.transition,
    normalizeQueue: sandbox.normalizeQueue,
    dueRecords: sandbox.dueRecords,
    summarize: sandbox.summarize,
    activeRecords: sandbox.activeRecords,
    conflictHint: sandbox.conflictHint,
  };
}

const PAYLOAD = { batch_no: "B001", result: "pass", remark: "" };

test("导出全部状态常量与纯函数", () => {
  const t = loadQueueTools();
  for (const name of [
    "QUEUE_STATUS",
    "isRetryableError",
    "computeRetryDelay",
    "createRecord",
    "transition",
    "normalizeQueue",
    "dueRecords",
    "summarize",
    "activeRecords",
    "conflictHint",
  ]) {
    assert.ok(t[name], `${name} 应存在`);
  }
});

test("createRecord：初始为 pending，保留 payload 字段", () => {
  const { createRecord, QUEUE_STATUS } = loadQueueTools();
  const rec = createRecord(PAYLOAD, 1000, "q1");
  assert.equal(rec.id, "q1");
  assert.equal(rec.status, QUEUE_STATUS.PENDING);
  assert.equal(rec.payload.batch_no, "B001");
  assert.equal(rec.attempts, 0);
  assert.equal(rec.created_at, 1000);
});

test("isRetryableError：仅网络/5xx/限流可重试", () => {
  const { isRetryableError } = loadQueueTools();
  assert.equal(isRetryableError(-1), true);
  assert.equal(isRetryableError(1005), true);
  assert.equal(isRetryableError(1006), true);
  assert.equal(isRetryableError(5001), false); // 备注必填→冲突
  assert.equal(isRetryableError(3005), false); // 批次不存在→冲突
  assert.equal(isRetryableError(1001), false); // 参数非法→冲突
});

test("computeRetryDelay：指数退避并封顶", () => {
  const { computeRetryDelay } = loadQueueTools();
  assert.equal(computeRetryDelay(1), 5000);
  assert.equal(computeRetryDelay(2), 10000);
  assert.equal(computeRetryDelay(3), 20000);
  assert.equal(computeRetryDelay(4), 40000);
  assert.equal(computeRetryDelay(5), 60000); // 封顶
  assert.equal(computeRetryDelay(99), 60000);
});

test("transition：pending→submitting→done 成功链路", () => {
  const { createRecord, transition, QUEUE_STATUS } = loadQueueTools();
  let rec = createRecord(PAYLOAD, 1000, "q1");
  rec = transition(rec, "submit_start", { now: 1100 });
  assert.equal(rec.status, QUEUE_STATUS.SUBMITTING);
  rec = transition(rec, "submit_ok", { now: 1200 });
  assert.equal(rec.status, QUEUE_STATUS.DONE);
  assert.equal(rec.last_error, null);
});

test("transition：可重试失败→failed，记录退避时间", () => {
  const { createRecord, transition, QUEUE_STATUS } = loadQueueTools();
  let rec = createRecord(PAYLOAD, 1000, "q1");
  rec = transition(rec, "submit_start", { now: 1100 });
  rec = transition(rec, "submit_fail", {
    now: 1200,
    error: { code: -1, message: "网络异常" },
  });
  assert.equal(rec.status, QUEUE_STATUS.FAILED);
  assert.equal(rec.attempts, 1);
  assert.equal(rec.next_retry_at, 1200 + 5000);
  assert.equal(rec.last_error.code, -1);
});

test("transition：业务冲突→conflict，不设退避（不自动重试）", () => {
  const { createRecord, transition, QUEUE_STATUS } = loadQueueTools();
  let rec = createRecord(PAYLOAD, 1000, "q1");
  rec = transition(rec, "submit_start", { now: 1100 });
  rec = transition(rec, "submit_fail", {
    now: 1200,
    error: { code: 5001, message: "备注必填" },
  });
  assert.equal(rec.status, QUEUE_STATUS.CONFLICT);
  assert.equal(rec.next_retry_at, 0);
});

test("transition：failed 未到重试时间不可重新提交", () => {
  const { createRecord, transition, QUEUE_STATUS } = loadQueueTools();
  let rec = createRecord(PAYLOAD, 1000, "q1");
  rec = transition(rec, "submit_start", { now: 1000 });
  rec = transition(rec, "submit_fail", {
    now: 1000,
    error: { code: -1, message: "网络异常" },
  });
  const early = transition(rec, "submit_start", { now: 5000 });
  assert.equal(early.status, QUEUE_STATUS.FAILED); // no-op
  const due = transition(rec, "submit_start", { now: 6000 });
  assert.equal(due.status, QUEUE_STATUS.SUBMITTING);
});

test("transition：retry 仅对 failed/conflict 生效并清空错误", () => {
  const { createRecord, transition, QUEUE_STATUS } = loadQueueTools();
  let rec = createRecord(PAYLOAD, 1000, "q1");
  rec = transition(rec, "submit_start", { now: 1000 });
  rec = transition(rec, "submit_fail", {
    now: 1000,
    error: { code: 5001, message: "备注必填" },
  });
  const retried = transition(rec, "retry", { now: 2000 });
  assert.equal(retried.status, QUEUE_STATUS.PENDING);
  assert.equal(retried.attempts, 0);
  assert.equal(retried.last_error, null);
  // done 为终态，retry 无效
  let done = createRecord(PAYLOAD, 1, "d");
  done = transition(done, "submit_start", { now: 2 });
  done = transition(done, "submit_ok", { now: 3 });
  assert.equal(done.status, QUEUE_STATUS.DONE);
  assert.equal(transition(done, "retry", { now: 4 }), done); // no-op
});

test("transition：drop 返回 null，非法事件 no-op", () => {
  const { createRecord, transition } = loadQueueTools();
  const rec = createRecord(PAYLOAD, 1000, "q1");
  assert.equal(transition(rec, "drop", {}), null);
  assert.equal(transition(rec, "unknown", {}), rec);
});

test("normalizeQueue：过滤损坏数据并保留合法记录", () => {
  const { normalizeQueue, QUEUE_STATUS } = loadQueueTools();
  const raw = [
    null,
    {},
    { payload: {} },
    { id: "ok", payload: PAYLOAD, status: QUEUE_STATUS.PENDING },
  ];
  const result = normalizeQueue(raw);
  assert.equal(result.length, 1);
  assert.equal(result[0].id, "ok");
  assert.equal(result[0].status, QUEUE_STATUS.PENDING);
});

test("normalizeQueue：submitting 中间态重置为 pending（崩溃恢复）", () => {
  const { normalizeQueue, QUEUE_STATUS } = loadQueueTools();
  const raw = [{ id: "x", payload: PAYLOAD, status: QUEUE_STATUS.SUBMITTING }];
  const result = normalizeQueue(raw);
  assert.equal(result[0].status, QUEUE_STATUS.PENDING);
});

test("dueRecords：pending 全部 + 到期 failed，排除 conflict/未到期/done", () => {
  const { createRecord, transition, dueRecords, QUEUE_STATUS } = loadQueueTools();
  const pending = createRecord(PAYLOAD, 0, "p");
  const failedDue = transition(
    transition(createRecord(PAYLOAD, 0, "f"), "submit_start", { now: 0 }),
    "submit_fail",
    { now: 1000, error: { code: -1, message: "net" } }
  ); // next_retry_at = 6000
  const conflict = transition(
    transition(createRecord(PAYLOAD, 0, "c"), "submit_start", { now: 0 }),
    "submit_fail",
    { now: 1000, error: { code: 5001, message: "备注必填" } }
  );
  const done = Object.assign(createRecord(PAYLOAD, 0, "d"), {
    status: QUEUE_STATUS.DONE,
  });
  const queue = [pending, failedDue, conflict, done];
  const due = dueRecords(queue, 7000);
  assert.deepEqual(
    due.map((r) => r.id),
    ["p", "f"]
  );
  const notDue = dueRecords(queue, 2000);
  assert.deepEqual(
    notDue.map((r) => r.id),
    ["p"]
  );
});

test("summarize：各状态计数准确", () => {
  const { createRecord, transition, summarize } = loadQueueTools();
  const conflict = transition(
    transition(createRecord(PAYLOAD, 0, "c"), "submit_start", { now: 0 }),
    "submit_fail",
    { now: 0, error: { code: 5001, message: "x" } }
  );
  const queue = [
    createRecord(PAYLOAD, 0, "p"),
    conflict,
    Object.assign(createRecord(PAYLOAD, 0, "d"), { status: "done" }),
  ];
  const result = summarize(queue);
  assert.equal(result.total, 3);
  assert.equal(result.pending, 1);
  assert.equal(result.conflict, 1);
  assert.equal(result.done, 1);
});

test("activeRecords：过滤 done 终态", () => {
  const { createRecord, activeRecords } = loadQueueTools();
  const queue = [
    createRecord(PAYLOAD, 0, "p"),
    Object.assign(createRecord(PAYLOAD, 0, "d"), { status: "done" }),
  ];
  assert.deepEqual(
    activeRecords(queue).map((r) => r.id),
    ["p"]
  );
});

test("conflictHint：仅 conflict 返回提示文案", () => {
  const { createRecord, transition, conflictHint } = loadQueueTools();
  const conflict = transition(
    transition(createRecord(PAYLOAD, 0, "c"), "submit_start", { now: 0 }),
    "submit_fail",
    { now: 0, error: { code: 5001, message: "存在未处理告警" } }
  );
  assert.equal(conflictHint(conflict), "存在未处理告警");
  assert.equal(conflictHint(createRecord(PAYLOAD, 0, "p")), "");
});

test("组合：离线入队→恢复提交→成功清理，冲突保留待人工处理", () => {
  const t = loadQueueTools();
  const { createRecord, transition, dueRecords, activeRecords, summarize } = t;
  let queue = [createRecord(PAYLOAD, 0, "p1"), createRecord(PAYLOAD, 0, "p2")];
  // p1 提交成功，p2 业务冲突
  const due = dueRecords(queue, 100);
  let r1 = transition(due[0], "submit_start", { now: 100 });
  r1 = transition(r1, "submit_ok", { now: 200 });
  let r2 = transition(due[1], "submit_start", { now: 100 });
  r2 = transition(r2, "submit_fail", {
    now: 200,
    error: { code: 5001, message: "备注必填" },
  });
  queue = queue.map((r) => (r.id === "p1" ? r1 : r.id === "p2" ? r2 : r));
  const active = activeRecords(queue);
  assert.equal(active.length, 1);
  assert.equal(active[0].id, "p2");
  assert.equal(summarize(queue).conflict, 1);
  // 用户修正后重试 p2
  let retried = transition(active[0], "retry", { now: 300 });
  retried = transition(retried, "submit_start", { now: 310 });
  retried = transition(retried, "submit_ok", { now: 320 });
  assert.equal(retried.status, "done");
});
