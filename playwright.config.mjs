/**
 * Playwright 测试配置：轻量 E2E（mock 后端，不启动 Flask / 不连 MySQL）。
 *
 * 测试通过 page.route 拦截所有请求：
 *   - 页面 HTML：来自 e2e/pages/（由 render-templates.mjs 渲染的静态 HTML）
 *   - 静态资源：来自 cold_chain/static/（真实的前端 JS/CSS）
 *   - /api/*：由 mock 引擎返回 JSON
 * 因此无需 webServer，reuseExistingServer 等服务器配置均不需要。
 */

import { defineConfig } from "@playwright/test";
import os from "node:os";
import path from "node:path";

export default defineConfig({
  testDir: "./e2e",
  // 测试文件名匹配 *.spec.mjs（ESM 模块，与项目 Node 配置一致）
  testMatch: "**/*.spec.mjs",
  // 串行执行：共享的 mock 状态用文件级变量，避免并行干扰
  fullyParallel: false,
  workers: 1,
  // 输出目录带时间戳，每次运行都是全新目录，避免清理旧目录时被工具沙箱拦截
  outputDir: path.join(os.tmpdir(), "cold-chain-e2e-" + Date.now()),
  use: {
    // 轻量方案不落 trace/screenshot 文件，避免产生需清理的产物；
    // 断言失败时 Playwright 仍会在标准输出打印详细的期望/实际值。
    trace: "off",
    screenshot: "off",
    viewport: { width: 1366, height: 768 },
  },
  reporter: [["list"]],
});
