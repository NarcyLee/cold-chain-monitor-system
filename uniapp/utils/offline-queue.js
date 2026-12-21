/**
 * 离线质检队列状态机（纯函数模块）。
 *
 * 复用现有 POST /api/quality-checks，不新增后端接口、不新增数据表。
 * 队列仅存在于本地 storage（由页面层读写），本模块只负责状态转换与规则判定，
 * 不调用 uni / api，便于 Node 单测（见 web-tests/offline-queue.test.js）。
 *
 * 状态流转：
 *   pending --submit--> submitting --ok--> done
 *                                  --fail(可重试)--> failed --retry--> pending
 *                                  --fail(冲突)--> conflict --retry--> pending
 * 规则：
 *   1. 仅 failed / conflict 可手动 retry；done 为终态，等待清理；
 *   2. 可重试错误（网络/5xx/限流）自动计算退避时间 next_retry_at；
 *   3. 业务冲突错误（参数非法/批次不存在/备注必填等）标 conflict，不自动重试，
 *      由用户修正数据后触发 retry，避免无限重试无效请求；
 *   4. 提交中（submitting）记录被持久化为中间态，加载时须重置为 pending，
 *      避免应用崩溃后队列永久卡死（崩溃恢复）。
 */

/** 队列状态常量（单一真源，避免各处硬编码字符串）。 */
export const QUEUE_STATUS = {
  PENDING: "pending",
  SUBMITTING: "submitting",
  DONE: "done",
  FAILED: "failed",
  CONFLICT: "conflict",
};

/** 可自动重试的错误码：网络异常(-1)、服务端错误(1005)、限流(1006)。 */
export const RETRYABLE_CODES = [-1, 1005, 1006];

/** 退避参数：基础 5s，倍数 2，上限 60s。 */
export const RETRY_BASE_MS = 5000;
export const RETRY_MAX_MS = 60000;

/** 队列容量上限，防止本地存储无限膨胀。 */
export const QUEUE_MAX_SIZE = 50;

/**
 * 判断错误是否可自动重试。
 * 仅白名单内的错误码可重试；其余（含业务校验错误）一律视为冲突，需人工介入。
 */
export function isRetryableError(code) {
  return RETRYABLE_CODES.indexOf(code) !== -1;
}

/**
 * 计算第 attempt 次失败后的退避毫秒数。
 * attempt 从 1 起：1→5s，2→10s，3→20s，4→40s，5+→60s（封顶）。
 * 采用指数退避避免离线恢复瞬间大量重试压垮服务。
 */
export function computeRetryDelay(attempt, base = RETRY_BASE_MS, max = RETRY_MAX_MS) {
  const n = Math.max(1, Number(attempt) || 1);
  const delay = base * Math.pow(2, n - 1);
  return delay > max ? max : delay;
}

/**
 * 创建一条待传记录。
 * payload 为质检提交入参（batch_no/result/remark），原样保存，不改变字段语义。
 */
export function createRecord(payload, now, id) {
  return {
    id: id || "q_" + now + "_" + Math.random().toString(36).slice(2, 8),
    payload: {
      batch_no: payload.batch_no,
      result: payload.result,
      remark: payload.remark || "",
    },
    status: QUEUE_STATUS.PENDING,
    attempts: 0,
    next_retry_at: 0,
    last_error: null,
    created_at: now,
    updated_at: now,
  };
}

/**
 * 状态机核心：按事件把记录转换为新对象（纯函数，不修改入参）。
 *
 * 事件与允许的前置状态：
 *   submit_start : pending / failed（且已到重试时间）→ submitting
 *   submit_ok    : submitting → done
 *   submit_fail  : submitting → failed（可重试）或 conflict（业务冲突）
 *   retry        : failed / conflict → pending（清空错误与退避）
 *   drop         : 任意 → null（删除记录）
 *
 * 非法转换返回原对象（no-op），由调用方据此忽略，不抛错（页面层更稳健）。
 */
export function transition(record, event, options) {
  if (!record) {
    return record;
  }
  const opts = options || {};
  const now = opts.now || 0;
  const status = record.status;

  switch (event) {
    case "submit_start": {
      if (status !== QUEUE_STATUS.PENDING && status !== QUEUE_STATUS.FAILED) {
        return record;
      }
      // failed 需等到 next_retry_at 才能重新提交（pending 不受限）
      if (
        status === QUEUE_STATUS.FAILED &&
        now < (record.next_retry_at || 0)
      ) {
        return record;
      }
      return Object.assign({}, record, {
        status: QUEUE_STATUS.SUBMITTING,
        updated_at: now,
      });
    }
    case "submit_ok": {
      if (status !== QUEUE_STATUS.SUBMITTING) {
        return record;
      }
      return Object.assign({}, record, {
        status: QUEUE_STATUS.DONE,
        last_error: null,
        next_retry_at: 0,
        updated_at: now,
      });
    }
    case "submit_fail": {
      if (status !== QUEUE_STATUS.SUBMITTING) {
        return record;
      }
      const attempts = (record.attempts || 0) + 1;
      const error = opts.error || { code: -1, message: "提交失败" };
      const retryable = isRetryableError(error.code);
      return Object.assign({}, record, {
        status: retryable ? QUEUE_STATUS.FAILED : QUEUE_STATUS.CONFLICT,
        attempts,
        last_error: error,
        next_retry_at: retryable ? now + computeRetryDelay(attempts) : 0,
        updated_at: now,
      });
    }
    case "retry": {
      if (status !== QUEUE_STATUS.FAILED && status !== QUEUE_STATUS.CONFLICT) {
        return record;
      }
      return Object.assign({}, record, {
        status: QUEUE_STATUS.PENDING,
        attempts: 0,
        last_error: null,
        next_retry_at: 0,
        updated_at: now,
      });
    }
    case "drop": {
      return null;
    }
    default: {
      return record;
    }
  }
}

/**
 * 从本地存储加载并归一化队列，保证结构合法、过滤损坏数据。
 * 关键：submitting 中间态重置为 pending（崩溃恢复），避免队列卡死。
 */
export function normalizeQueue(raw) {
  const list = Array.isArray(raw) ? raw : [];
  const valid = [];
  const allStatus = Object.keys(QUEUE_STATUS).map((k) => QUEUE_STATUS[k]);
  for (const item of list) {
    if (!item || typeof item !== "object") {
      continue;
    }
    const payload = item.payload;
    if (!payload || !payload.batch_no) {
      continue;
    }
    let status = allStatus.indexOf(item.status) !== -1 ? item.status : QUEUE_STATUS.PENDING;
    if (status === QUEUE_STATUS.SUBMITTING) {
      status = QUEUE_STATUS.PENDING;
    }
    valid.push({
      id: item.id || "q_restored_" + valid.length,
      payload: {
        batch_no: payload.batch_no,
        result: payload.result || "pass",
        remark: payload.remark || "",
      },
      status,
      attempts: Number(item.attempts) || 0,
      next_retry_at: Number(item.next_retry_at) || 0,
      last_error:
        item.last_error && typeof item.last_error === "object"
          ? {
              code: Number(item.last_error.code),
              message: String(item.last_error.message || ""),
            }
          : null,
      created_at: Number(item.created_at) || 0,
      updated_at: Number(item.updated_at) || 0,
    });
  }
  return valid;
}

/**
 * 挑选当前可自动提交的记录：pending 全部 + failed 且已到重试时间。
 * conflict 永不自动提交（须用户修正后手动 retry）；submitting/done 跳过。
 */
export function dueRecords(queue, now) {
  const list = Array.isArray(queue) ? queue : [];
  return list.filter((record) => {
    if (!record) {
      return false;
    }
    if (record.status === QUEUE_STATUS.PENDING) {
      return true;
    }
    if (
      record.status === QUEUE_STATUS.FAILED &&
      now >= (record.next_retry_at || 0)
    ) {
      return true;
    }
    return false;
  });
}

/** 汇总各状态数量，供页面展示与容量校验。 */
export function summarize(queue) {
  const list = Array.isArray(queue) ? queue : [];
  const result = {
    total: list.length,
    pending: 0,
    submitting: 0,
    done: 0,
    failed: 0,
    conflict: 0,
  };
  for (const record of list) {
    if (record && Object.prototype.hasOwnProperty.call(result, record.status)) {
      result[record.status] += 1;
    }
  }
  return result;
}

/** 过滤出未完成的记录（done 为终态，成功后由页面清理）。 */
export function activeRecords(queue) {
  const list = Array.isArray(queue) ? queue : [];
  return list.filter(
    (record) => record && record.status !== QUEUE_STATUS.DONE
  );
}

/** 冲突文案：供页面提示用户修正数据后重试。 */
export function conflictHint(record) {
  if (!record || record.status !== QUEUE_STATUS.CONFLICT) {
    return "";
  }
  const error = record.last_error || {};
  return error.message || "数据冲突，请修正后重试";
}
