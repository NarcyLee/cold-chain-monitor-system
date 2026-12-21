/**
 * 扫码质检纯函数工具：解析扫码内容、构造批次查询路径、归一化查询结果。
 *
 * 与页面解耦，便于 Node 单测（见 web-tests/scan-quality.test.js）。
 * 不调用任何后端接口、不改变业务规则、不新增流转业务。
 */

/**
 * 从扫码原始文本解析批次编号，解析失败返回 null。
 *
 * 兼容四类常见二维码载荷：
 * 1. 纯批次编号文本（如 "B001"）；
 * 2. JSON 载荷（含 batch_no / batchNo / batch 字段）；
 * 3. 带 query 的 URL（?batch_no=B001）；
 * 4. 溯源/查询路径末段（/trace/B001、/batches/lookup/B001）。
 */
export function parseScanCode(raw) {
  if (raw === null || raw === undefined) {
    return null;
  }
  const text = String(raw).trim();
  if (!text) {
    return null;
  }

  // 1) JSON 载荷
  if (text.charAt(0) === "{" || text.charAt(0) === "[") {
    try {
      const obj = JSON.parse(text);
      const value = obj && (obj.batch_no || obj.batchNo || obj.batch);
      if (value) {
        return String(value).trim();
      }
    } catch (e) {
      // 非合法 JSON，继续按其他格式解析
    }
  }

  // 2) URL query 中的 batch_no 参数
  const queryMatch = text.match(/[?&]batch_?no=([^&#]+)/i);
  if (queryMatch) {
    try {
      return decodeURIComponent(queryMatch[1]).trim();
    } catch (e) {
      return queryMatch[1].trim();
    }
  }

  // 3) URL path 末段（溯源/查询路径）
  const pathMatch = text.match(/\/(?:trace|batches\/lookup)\/([^/?#]+)/i);
  if (pathMatch) {
    try {
      return decodeURIComponent(pathMatch[1]).trim();
    } catch (e) {
      return pathMatch[1].trim();
    }
  }

  // 4) 纯文本：整段作为批次编号，限制长度避免异常超长输入
  if (text.length > 128) {
    return null;
  }
  return text;
}

/** 构造批次精确查询接口路径（批次编号做 URI 编码）。 */
export function buildLookupPath(batchNo) {
  return "/batches/lookup/" + encodeURIComponent(batchNo);
}

/**
 * 归一化后端批次查询响应；缺 batch_no 视为无效返回 null。
 * 仅保留扫码填充所需字段，与后端精简字段口径一致。
 */
export function normalizeLookup(data) {
  if (!data || typeof data !== "object") {
    return null;
  }
  if (!data.batch_no) {
    return null;
  }
  return {
    batch_no: data.batch_no,
    product_name: data.product_name || "",
    category: data.category || "",
    status: data.status || "",
    created_at: data.created_at || "",
  };
}
