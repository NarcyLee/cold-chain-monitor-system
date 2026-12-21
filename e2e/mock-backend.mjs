/**
 * E2E mock 后端引擎：模拟冷链溯源系统的 /api/* 响应与状态流转。
 *
 * 设计目标：让 E2E 测试真正走完“登录→建批次→入库→出库→告警确认→质检→溯源”，
 * 而非各自独立的静态桩。引擎内维护可变状态，POST 会改变状态，后续 GET 反映变化。
 *
 * 所有响应遵循统一信封 {code:0,message:'success',data:...}；业务异常按
 * error_spec.md 的 code 返回对应非 0 值。
 */

/** 创建一个全新的 mock 状态（每个测试独立）。 */
export function createState() {
  return {
    token: null,
    user: null,
    // 批次列表：一条贯穿全链路的批次，初始为 new
    batches: [
      {
        id: 1,
        batch_no: "B20260001",
        product_name: "草莓",
        status: "new",
        created_by: "operator01",
        created_at: "2026-12-19 09:00:00",
      },
    ],
    transfers: [],
    // 告警：一条待处理告警
    alarms: [
      {
        id: 1,
        batch_no: "B20260001",
        alarm_type: "temp",
        trigger_value: "9.2",
        threshold: "8.00",
        status: "pending",
        triggered_at: "2026-12-19 10:00:00",
        confirmed_by: null,
      },
    ],
    qualityChecks: [],
    // 请求日志：记录 E2E 期间发出的所有 API 调用，供断言验证
    calls: [],
  };
}

/** 统一成功信封。 */
function ok(data) {
  return { code: 0, message: "success", data };
}

/** 统一失败信封。 */
function fail(code, message) {
  return { code, message, data: null };
}

/**
 * 处理一个 API 请求，返回 { status, body }。
 * method: HTTP 方法，path: 不含 /api 前缀的路径，query: URLSearchParams，body: 请求体对象。
 */
export function handleApi(state, method, path, query, body) {
  state.calls.push({ method, path, body: body || null });

  // ---- 认证 ----
  if (method === "POST" && path === "/auth/login") {
    if (!body || !body.username || !body.password) {
      return { status: 400, body: fail(1001, "账号或密码不能为空") };
    }
    if (body.password === "wrong") {
      return { status: 401, body: fail(2001, "账号或密码错误") };
    }
    state.token = "mock-token-e2e";
    state.user = {
      username: body.username,
      role: body.username === "inspector" ? "inspector" : body.username === "admin" ? "admin" : "operator",
    };
    return { status: 200, body: ok({ token: state.token, user: state.user }) };
  }
  if (method === "POST" && path === "/auth/logout") {
    state.token = null;
    state.user = null;
    return { status: 200, body: ok(null) };
  }

  // ---- 批次列表 / 详情 ----
  if (method === "GET" && path === "/batches") {
    return { status: 200, body: ok({ list: state.batches, total: state.batches.length }) };
  }
  if (method === "POST" && path === "/batches") {
    if (!body || !body.batch_no || !body.product_name) {
      return { status: 400, body: fail(1001, "批次编号与品名必填") };
    }
    const exists = state.batches.some((b) => b.batch_no === body.batch_no);
    if (exists) {
      return { status: 409, body: fail(3004, "批次编号重复") };
    }
    const created = {
      id: state.batches.length + 1,
      batch_no: body.batch_no,
      product_name: body.product_name,
      status: "new",
      created_by: state.user ? state.user.username : "operator01",
      created_at: "2026-12-19 09:00:00",
    };
    state.batches.push(created);
    return { status: 200, body: ok(created) };
  }
  let m = /^\/batches\/(\d+)$/.exec(path);
  if (method === "GET" && m) {
    const batch = state.batches.find((b) => b.id === Number(m[1]));
    if (!batch) {
      return { status: 404, body: fail(3005, "批次不存在") };
    }
    return { status: 200, body: ok({ batch, transfers: state.transfers }) };
  }
  // 入库
  m = /^\/batches\/(\d+)\/inbound$/.exec(path);
  if (method === "POST" && m) {
    const batch = state.batches.find((b) => b.id === Number(m[1]));
    if (!batch) {
      return { status: 404, body: fail(3005, "批次不存在") };
    }
    if (batch.status !== "new") {
      return { status: 422, body: fail(3006, "批次流转状态顺序不符") };
    }
    batch.status = "in_storage";
    state.transfers.push({
      operation_type: "inbound",
      location: body && body.location ? body.location : "A区冷库",
      vehicle_id: null,
      created_at: "2026-12-19 10:30:00",
    });
    return { status: 200, body: ok(batch) };
  }
  // 出库
  m = /^\/batches\/(\d+)\/outbound$/.exec(path);
  if (method === "POST" && m) {
    const batch = state.batches.find((b) => b.id === Number(m[1]));
    if (!batch) {
      return { status: 404, body: fail(3005, "批次不存在") };
    }
    if (batch.status !== "in_storage") {
      return { status: 422, body: fail(3006, "批次流转状态顺序不符") };
    }
    if (!body || !body.vehicle_id) {
      return { status: 400, body: fail(1001, "绑定车辆必填") };
    }
    batch.status = "in_transit";
    state.transfers.push({
      operation_type: "outbound",
      location: body.location || "转运出库",
      vehicle_id: body.vehicle_id,
      created_at: "2026-12-19 11:00:00",
    });
    return { status: 200, body: ok(batch) };
  }
  // 批次生效阈值
  m = /^\/batches\/([^/]+)\/thresholds$/.exec(path);
  if (method === "GET" && m) {
    return {
      status: 200,
      body: ok({
        temp_upper: 8.0,
        temp_lower: 6.0,
        humidity_upper: 85.0,
        humidity_lower: 80.0,
        threshold_source: {
          temp_upper: "archive",
          temp_lower: "archive",
          humidity_upper: "archive",
          humidity_lower: "archive",
        },
      }),
    };
  }

  // ---- 告警 ----
  if (method === "GET" && path === "/alarms") {
    return { status: 200, body: ok({ list: state.alarms, total: state.alarms.length }) };
  }
  m = /^\/alarms\/(\d+)\/confirm$/.exec(path);
  if (method === "POST" && m) {
    const alarm = state.alarms.find((a) => a.id === Number(m[1]));
    if (!alarm) {
      return { status: 404, body: fail(4003, "告警记录不存在") };
    }
    if (alarm.status === "confirmed") {
      return { status: 422, body: fail(4004, "告警已确认，不可重复确认") };
    }
    alarm.status = "confirmed";
    alarm.confirmed_by = state.user ? state.user.username : "operator01";
    return { status: 200, body: ok(alarm) };
  }

  // ---- 质检 ----
  if (method === "GET" && path === "/quality-checks") {
    return {
      status: 200,
      body: ok({ list: state.qualityChecks, total: state.qualityChecks.length }),
    };
  }
  if (method === "POST" && path === "/quality-checks") {
    if (!body || !body.batch_no || !body.result) {
      return { status: 400, body: fail(1001, "批次编号与结论必填") };
    }
    // 模拟 BR-02：有未处理告警且判合格必须填备注
    const hasPending = state.alarms.some(
      (a) => a.batch_no === body.batch_no && a.status === "pending"
    );
    if (hasPending && body.result === "pass" && !(body.remark || "").trim()) {
      return { status: 422, body: fail(5001, "存在未处理告警，判定合格时必须填写备注") };
    }
    const record = {
      batch_no: body.batch_no,
      result: body.result,
      remark: body.remark || "",
      inspector: state.user ? state.user.username : "inspector01",
      created_at: "2026-12-19 11:30:00",
    };
    state.qualityChecks.push(record);
    return { status: 200, body: ok(record) };
  }

  // ---- 溯源聚合 ----
  m = /^\/trace\/(.+)$/.exec(path);
  if (method === "GET" && m) {
    const no = decodeURIComponent(m[1]);
    const batch = state.batches.find((b) => b.batch_no === no);
    if (!batch) {
      return { status: 404, body: fail(5004, "溯源批次编号不存在") };
    }
    return {
      status: 200,
      body: ok({
        batch,
        transfers: state.transfers,
        env_data: [
          { recorded_at: "2026-12-19 10:05:00", temperature: 7.5, humidity: 82.0 },
          { recorded_at: "2026-12-19 10:10:00", temperature: 8.4, humidity: 84.5 },
        ],
        alarms: state.alarms.filter((a) => a.batch_no === no),
        quality_checks: state.qualityChecks.filter((q) => q.batch_no === no),
        equipment: [
          { code: "EQ001", name: "冷库温控仪", device_type: "sensor", location: "A区", zone: "冷库", status: "active" },
        ],
      }),
    };
  }

  // ---- 通用只读接口（页面加载时会请求）----
  if (method === "GET" && path === "/notifications/unread-count") {
    return { status: 200, body: ok({ unread: 0 }) };
  }
  if (method === "GET" && path === "/dashboard/realtime") {
    return {
      status: 200,
      body: ok({
        latest: { temperature: 7.5, humidity: 82.0, recorded_at: "2026-12-19 10:10:00" },
        series: [],
      }),
    };
  }
  if (method === "GET" && path === "/env-data") {
    return { status: 200, body: ok({ list: [], total: 0 }) };
  }
  if (method === "GET" && path === "/batches/board/summary") {
    return { status: 200, body: ok({ new: 0, in_storage: 0, in_transit: 1, total: 1 }) };
  }
  if (method === "GET" && path === "/batches/board/list") {
    return { status: 200, body: ok({ list: state.batches, total: state.batches.length }) };
  }

  // 未显式 mock 的 GET 接口统一返回空分页结构，避免页面报错中断链路
  if (method === "GET") {
    return { status: 200, body: ok({ list: [], total: 0 }) };
  }
  // 未显式 mock 的写接口默认成功
  return { status: 200, body: ok({}) };
}
