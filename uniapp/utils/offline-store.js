/**
 * 离线质检队列存储与调度层（依赖 uni / api，由页面注入）。
 *
 * 队列纯逻辑在 utils/offline-queue.js（已单测），本模块只负责：
 *   1. 本地 storage 读写（key 单一真源）；
 *   2. 入队（含容量上限校验）；
 *   3. 联网自动补传（遍历到期记录，逐条提交并按结果做状态转换）；
 *   4. 队列清理（移除 done 终态）。
 *
 * 通过函数参数注入 uni / api，便于 Node 单测（见 web-tests/offline-store.test.js），
 * 不直接 import 全局对象。复用现有 POST /api/quality-checks，不新增后端接口。
 */

import {
  QUEUE_MAX_SIZE,
  QUEUE_STATUS,
  activeRecords,
  createRecord,
  dueRecords,
  normalizeQueue,
  summarize,
  transition,
} from "./offline-queue.js";

/** 本地存储键（单一真源）。 */
export const QUEUE_STORAGE_KEY = "cc_quality_offline_queue";

/**
 * 从本地存储加载队列；数据损坏时返回空队列，不抛错。
 * normalizeQueue 内部已完成结构校验与 submitting→pending 崩溃恢复。
 */
export function loadQueue(uni) {
  try {
    const raw = uni.getStorageSync(QUEUE_STORAGE_KEY);
    if (!raw) {
      return [];
    }
    const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
    return normalizeQueue(parsed);
  } catch (e) {
    return [];
  }
}

/** 保存队列到本地存储。 */
export function saveQueue(uni, queue) {
  try {
    uni.setStorageSync(QUEUE_STORAGE_KEY, JSON.stringify(queue));
    return true;
  } catch (e) {
    return false;
  }
}

/**
 * 入队一条质检记录。
 * 成功返回 { ok: true, record }；队列已满返回 { ok: false, reason: "full" }。
 * 仅校验容量，业务字段校验由后端 5001/1001 等负责（冲突走 conflict 分支）。
 */
export function enqueue(uni, payload, now, id) {
  const queue = loadQueue(uni);
  if (queue.length >= QUEUE_MAX_SIZE) {
    return { ok: false, reason: "full" };
  }
  const record = createRecord(payload, now, id);
  queue.push(record);
  saveQueue(uni, queue);
  return { ok: true, record };
}

/**
 * 移除指定记录（drop 事件），返回是否移除成功。
 */
export function removeRecord(uni, id, now) {
  const queue = loadQueue(uni);
  const next = [];
  let removed = false;
  for (const record of queue) {
    if (record.id === id) {
      const dropped = transition(record, "drop", { now });
      if (dropped === null) {
        removed = true;
        continue;
      }
    }
    next.push(record);
  }
  if (removed) {
    saveQueue(uni, next);
  }
  return removed;
}

/**
 * 手动重试指定失败/冲突记录：重置为 pending，联网时立即尝试补传。
 * 返回转换后的记录（若状态不允许重试则原样返回）。
 */
export function retryRecord(uni, id, now) {
  const queue = loadQueue(uni);
  let changed = false;
  let result = null;
  const next = queue.map((record) => {
    if (record.id === id) {
      const retried = transition(record, "retry", { now });
      if (retried !== record) {
        changed = true;
      }
      result = retried;
      return retried;
    }
    return record;
  });
  if (changed) {
    saveQueue(uni, next);
  }
  return result;
}

/**
 * 联网补传：遍历到期记录（pending + 到重试时间的 failed），逐条提交到
 * 现有 POST /api/quality-checks，按响应做状态转换并持久化。
 *
 * 注意：conflict 记录不自动提交（须用户修正后手动 retry）。
 * 返回 { total, succeeded, failed, conflict } 汇总，供页面提示。
 *
 * @param {object} deps { uni, api }
 * @param {number} now 当前时间戳
 */
export async function flushQueue(deps, now) {
  const { uni, api } = deps;
  const summary = { total: 0, succeeded: 0, failed: 0, conflict: 0 };
  let queue = loadQueue(uni);
  const due = dueRecords(queue, now);
  summary.total = due.length;

  for (const item of due) {
    // 重新加载，避免并发场景下使用过期引用
    queue = loadQueue(uni);
    const idx = queue.findIndex((record) => record.id === item.id);
    if (idx === -1) {
      continue;
    }
    let record = transition(queue[idx], "submit_start", { now });
    queue[idx] = record;
    saveQueue(uni, queue);

    try {
      await api.post("/quality-checks", record.payload);
      record = transition(record, "submit_ok", { now });
      summary.succeeded += 1;
    } catch (err) {
      const code = err && err.code;
      const error = {
        code: code === undefined ? -1 : code,
        message: (err && err.message) || "提交失败",
      };
      record = transition(record, "submit_fail", { now, error });
      if (record.status === QUEUE_STATUS.CONFLICT) {
        summary.conflict += 1;
      } else {
        summary.failed += 1;
      }
    }
    queue[idx] = record;
    saveQueue(uni, queue);
  }

  // 清理 done 终态，避免本地存储无限膨胀
  const remaining = activeRecords(loadQueue(uni));
  saveQueue(uni, remaining);
  return summary;
}

/** 读取队列概况（供页面展示角标）。 */
export function getQueueStats(uni) {
  return summarize(loadQueue(uni));
}

/** 读取当前队列（供页面渲染列表）。 */
export function getActiveQueue(uni) {
  return activeRecords(loadQueue(uni));
}
