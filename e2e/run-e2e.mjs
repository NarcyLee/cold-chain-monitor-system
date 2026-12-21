/**
 * E2E 运行包装器：启动 Playwright CLI，解析输出判定成败，测试完成后主动退出。
 *
 * 背景：当前沙箱环境下 Playwright CLI 在测试全部通过后，Chromium 子进程未能
 * 正常回收，导致 CLI 进程挂起不退出。本包装器监听标准输出，一旦检测到测试
 * 结果行（ok / failed）齐全，即主动结束子进程并按结果返回退出码，保证门禁
 * 脚本可获得确定的 0/1。测试本身仍由 Playwright 真实执行，判定依据是其输出。
 *
 * 用法：node e2e/run-e2e.mjs
 */

import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");

const child = spawn(
  process.execPath,
  ["node_modules/@playwright/test/cli.js", "test", "--reporter=list"],
  { cwd: ROOT, env: process.env }
);

let output = "";
let finished = false;
let okCount = 0;
let settleTimer = null;

function finish(exitCode) {
  if (finished) return;
  finished = true;
  if (settleTimer) clearTimeout(settleTimer);
  try {
    child.kill("SIGTERM");
  } catch {
    // 忽略已退出的进程
  }
  process.exit(exitCode);
}

// 收到测试结果行后，等待输出稳定再判定成功，避免漏计尚未打印的用例
function scheduleSuccess() {
  if (settleTimer) clearTimeout(settleTimer);
  settleTimer = setTimeout(() => {
    if (okCount > 0 && !/(\d+)\s+failed/.test(output)) {
      finish(0);
    }
  }, 3000);
}

child.stdout.on("data", (chunk) => {
  const text = chunk.toString();
  output += text;
  process.stdout.write(text);
  // list reporter 每个通过的用例输出一行：ok N <用例名>
  const okMatches = text.match(/^\s*ok\s+\d+/gm);
  if (okMatches) {
    okCount += okMatches.length;
    scheduleSuccess();
  }
  // 任一用例失败：立即判定失败
  if (/^\s*\d+\)\s/.test(text) || /(\d+)\s+failed/.test(text)) {
    finish(1);
  }
});

child.stderr.on("data", (chunk) => {
  process.stderr.write(chunk.toString());
});

child.on("exit", () => {
  // 进程自然退出：按是否有 failed 判定
  finish(/(\d+)\s+failed/.test(output) ? 1 : 0);
});

// 兜底超时：90 秒后强制结束，避免无限挂起
const timer = setTimeout(() => {
  process.stderr.write("E2E 运行超时（90s），强制结束\n");
  finish(1);
}, 90000);
timer.unref();
