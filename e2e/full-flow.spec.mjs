/**
 * 全链路 E2E 测试（mock 后端，轻量方案）。
 *
 * 链路：登录 → 建批次 → 入库 → 出库 → 告警确认 → 质检提交 → 溯源查询。
 *
 * 不启动真实 Flask 服务、不连 MySQL：
 *   - 页面 HTML：由 render-templates.mjs 渲染的 e2e/pages/*.html（Jinja2 已静态化）
 *   - 静态 JS/CSS：直接读 cold_chain/static/ 下的真实前端文件
 *   - /api/*：由 mock-backend.mjs 拦截并返回，且随状态流转动态变化
 * 因此加载的是真实前端代码，仅后端被替换，属于页面级端到端验证。
 *
 * 运行前须先执行：node e2e/render-templates.mjs（生成静态页面）
 */

import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createState, handleApi } from "./mock-backend.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const PAGES_DIR = path.join(__dirname, "pages");
const STATIC_DIR = path.join(ROOT, "cold_chain", "static");

// 静态资源 content-type 映射
const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".png": "image/png",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
  ".svg": "image/svg+xml",
};

/**
 * 为页面安装统一路由拦截：
 *   - /api/* → mock 引擎
 *   - /static/* → 本地静态文件
 *   - 页面路径 → 渲染后的 HTML
 */
async function installRoutes(page, state) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    const pathname = decodeURIComponent(url.pathname);

    // API 请求：交给 mock 引擎
    if (pathname.startsWith("/api/")) {
      const apiPath = pathname.slice("/api".length);
      let body = null;
      if (method === "POST" || method === "PUT") {
        const postData = route.request().postData();
        if (postData) {
          try {
            body = JSON.parse(postData);
          } catch {
            body = null;
          }
        }
      }
      const { status, body: respBody } = handleApi(
        state,
        method,
        apiPath,
        url.searchParams,
        body
      );
      await route.fulfill({
        status,
        contentType: "application/json; charset=utf-8",
        body: JSON.stringify(respBody),
      });
      return;
    }

    // 静态资源：从磁盘读取真实前端文件
    if (pathname.startsWith("/static/")) {
      const rel = pathname.slice("/static/".length);
      const file = path.join(STATIC_DIR, rel);
      if (fs.existsSync(file)) {
        await route.fulfill({
          status: 200,
          contentType: MIME[path.extname(file)] || "application/octet-stream",
          body: fs.readFileSync(file),
        });
      } else {
        await route.fulfill({ status: 404, body: "" });
      }
      return;
    }

    // 页面：返回渲染后的静态 HTML（根路径映射到 login）
    let pageName = pathname === "/" ? "login" : pathname.replace(/^\//, "");
    const file = path.join(PAGES_DIR, pageName + ".html");
    if (fs.existsSync(file)) {
      await route.fulfill({
        status: 200,
        contentType: "text/html; charset=utf-8",
        body: fs.readFileSync(file),
      });
    } else {
      await route.fulfill({ status: 404, body: "page not found" });
    }
  });
}

/** 预置已登录会话（跳过登录页），用于直接进入业务页面。 */
async function seedSession(page, role) {
  const user =
    role === "inspector"
      ? { username: "inspector01", role: "inspector" }
      : role === "admin"
        ? { username: "admin", role: "admin" }
        : { username: "operator01", role: "operator" };
  await page.addInitScript(
    ({ user }) => {
      window.localStorage.setItem("cc_token", "mock-token-e2e");
      window.localStorage.setItem("cc_user", JSON.stringify(user));
    },
    { user }
  );
}

/** 弹出确认框时点击“确定”。 */
async function acceptConfirm(page) {
  const ok = page.locator("[data-confirm-ok]");
  await ok.waitFor({ state: "visible", timeout: 5000 });
  await ok.click();
}

test.describe("冷链溯源全链路 E2E", () => {
  test("登录→建批次→入库→出库→告警确认→质检→溯源 完整闭环", async ({ page }) => {
    const state = createState();
    await installRoutes(page, state);

    // ---------- 1. 登录 ----------
    await page.goto("http://e2e.local/login");
    await page.fill("#username", "operator01");
    await page.fill("#password", "pass12345");
    await page.click("#login-submit");
    await expect(page).toHaveURL(/\/batches$/);
    // 会话已写入 localStorage
    const token = await page.evaluate(() => window.localStorage.getItem("cc_token"));
    expect(token).toBe("mock-token-e2e");
    // 同步 mock 引擎的用户态（登录请求已由引擎处理）
    expect(state.calls.some((c) => c.path === "/auth/login")).toBeTruthy();

    // ---------- 2. 建批次 ----------
    await page.click("#create-btn");
    await page.fill("#create-batch-no", "B20260002");
    await page.fill("#create-product-name", "蓝莓");
    await page.click("#create-submit");
    await expect(page.locator("#batch-body")).toContainText("B20260002");
    expect(state.batches.some((b) => b.batch_no === "B20260002")).toBeTruthy();

    // ---------- 3. 入库（对 B20260002，其行按钮为入库）----------
    const row = page.locator("#batch-body tr", { hasText: "B20260002" });
    await row.locator('button[data-action="inbound"]').click();
    await page.fill("#inbound-location", "A区冷库");
    await page.click("#inbound-submit");
    await expect(page.locator("#batch-body")).toContainText("B20260002");
    const b2 = state.batches.find((b) => b.batch_no === "B20260002");
    expect(b2.status).toBe("in_storage");

    // ---------- 4. 出库（入库后行按钮变为出库）----------
    await row.locator('button[data-action="outbound"]').click();
    await page.fill("#outbound-vehicle", "9");
    await page.fill("#outbound-location", "转运出库");
    await page.click("#outbound-submit");
    await expect(page.locator("#batch-body")).toContainText("B20260002");
    expect(b2.status).toBe("in_transit");
    expect(state.transfers.length).toBe(2);

    // ---------- 5. 告警确认 ----------
    await page.goto("http://e2e.local/alarms");
    await expect(page.locator("#alarm-body")).toContainText("B20260001");
    const confirmBtn = page.locator('button[data-confirm="1"]');
    await expect(confirmBtn).toBeVisible();
    await confirmBtn.click();
    await acceptConfirm(page);
    await expect(page.locator("#alarm-body")).toContainText("已确认");
    expect(state.alarms[0].status).toBe("confirmed");

    // ---------- 6. 质检提交（切换到质检员会话，并确认告警已处理）----------
    // 复用同一 page，覆盖会话为 inspector 后进入质检页
    await page.evaluate(() => {
      window.localStorage.setItem(
        "cc_user",
        JSON.stringify({ username: "inspector01", role: "inspector" })
      );
    });
    await page.goto("http://e2e.local/quality");
    await page.fill("#q-batch-no", "B20260002");
    await page.selectOption("#q-result", "pass");
    await page.fill("#q-remark", "抽检合格，温度正常");
    await page.click("#q-submit");
    await expect(page.locator("#q-body")).toContainText("B20260002");
    expect(state.qualityChecks.length).toBe(1);
    expect(state.qualityChecks[0].result).toBe("pass");

    // ---------- 7. 溯源查询 ----------
    await page.goto("http://e2e.local/trace");
    await page.fill("#trace-batch", "B20260002");
    await page.click("#trace-form button[type=submit]");
    await expect(page.locator("#trace-result")).toBeVisible();
    await expect(page.locator("#trace-base")).toContainText("B20260002");
    await expect(page.locator("#trace-transfers")).toContainText("入库");
    await expect(page.locator("#trace-transfers")).toContainText("出库");
    await expect(page.locator("#trace-quality")).toContainText("抽检合格，温度正常");

    // 全链路断言：关键 API 均被前端真实调用
    const calledPaths = state.calls.map((c) => c.path);
    for (const expected of [
      "/auth/login",
      "/batches",
      "/batches/2/inbound",
      "/batches/2/outbound",
      "/alarms/1/confirm",
      "/quality-checks",
      "/trace/B20260002",
    ]) {
      expect(calledPaths, `缺少 API 调用: ${expected}`).toContain(expected);
    }
  });

  test("质检备注强制规则：有未处理告警判合格缺备注→5001 提示", async ({ page }) => {
    const state = createState();
    await installRoutes(page, state);
    // 预置质检员会话
    await seedSession(page, "inspector");
    await page.goto("http://e2e.local/quality");

    // B20260001 有 pending 告警，判合格但不填备注
    await page.fill("#q-batch-no", "B20260001");
    await page.selectOption("#q-result", "pass");
    await page.fill("#q-remark", "");
    await page.click("#q-submit");

    // 页面应提示后端 5001 错误消息（toast/alert），且质检单未增加
    await expect(page.locator("body")).toContainText("必须填写备注");
    expect(state.qualityChecks.length).toBe(0);
  });

  test("登录失败：错误密码→401/2001 停留在登录页并显示错误", async ({ page }) => {
    const state = createState();
    await installRoutes(page, state);
    await page.goto("http://e2e.local/login");
    await page.fill("#username", "operator01");
    await page.fill("#password", "wrong");
    await page.click("#login-submit");
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.locator("#login-error")).toContainText("账号或密码错误");
  });
});
