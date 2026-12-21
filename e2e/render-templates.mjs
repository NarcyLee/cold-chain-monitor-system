/**
 * 轻量模板渲染器：把 Flask 的 Jinja2 模板渲染成纯静态 HTML。
 *
 * 用途：E2E 用 page.route 拦截页面请求时返回渲染后的 HTML，无需启动 Flask 服务。
 * 本项目的模板语法极简，仅含三类结构，故用最小实现即可覆盖：
 *   1. {% extends "xxx.html" %}  —— 模板继承
 *   2. {% block name %}...{% endblock %} —— 区块覆盖（子模板覆盖父模板同名 block）
 *   3. {{ url_for('static', filename='xxx') }} —— 静态资源路径，替换为 /static/xxx
 *
 * 项目模板不含 {% if %} / {% for %} / 变量插值，角色显隐完全由前端 JS 依据
 * localStorage 中的 cc_user.role 控制，因此无需实现 Jinja2 的完整语义。
 *
 * 用法：node e2e/render-templates.mjs
 * 输出：e2e/pages/<页面名>.html（供 E2E 测试读取）
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const TEMPLATES_DIR = path.join(ROOT, "cold_chain", "templates");
const OUT_DIR = path.join(__dirname, "pages");

/**
 * 解析模板：返回 { parent, blocks }，parent 为 extends 指定的父模板名。
 * blocks 为 { blockName: innerHtml }，用栈处理嵌套 block。
 */
function parseTemplate(source) {
  let parent = null;
  const extendsMatch = /\{%\s*extends\s+"([^"]+)"\s*%\}/.exec(source);
  if (extendsMatch) {
    parent = extendsMatch[1];
  }
  // 去掉 extends 标签本身
  let body = source.replace(/\{%\s*extends\s+"[^"]+"\s*%\}/g, "");

  const blocks = {};
  // 用栈匹配成对的 block/endblock，支持嵌套
  const tokenRe = /\{%\s*(block|endblock)\s*([A-Za-z_][\w-]*)?\s*%\}/g;
  const stack = [];
  let match;
  while ((match = tokenRe.exec(body)) !== null) {
    const [, kind, name] = match;
    if (kind === "block") {
      stack.push({ name, start: match.index + match[0].length });
    } else {
      const open = stack.pop();
      if (!open) {
        throw new Error("未匹配的 endblock");
      }
      const inner = body.slice(open.start, match.index);
      // 只有最外层 block 才记录；嵌套 block 的内容已包含在其父 inner 中
      if (stack.length === 0) {
        blocks[open.name] = inner;
      }
    }
  }
  // 去掉所有 block 标签，仅保留块之间的裸文本（通常为空）
  const bare = body.replace(tokenRe, "");
  return { parent, blocks, bare };
}

/** 把 {{ url_for('static', filename='x') }} 替换为 /static/x。 */
function resolveUrlFor(html) {
  return html.replace(
    /\{\{\s*url_for\(\s*['"]static['"]\s*,\s*filename=['"]([^'"]+)['"]\s*\)\s*\}\}/g,
    (_, filename) => "/static/" + filename
  );
}

/**
 * 渲染指定模板：递归处理 extends 链，子模板 block 覆盖父模板 block。
 */
function render(name, seen = new Set()) {
  if (seen.has(name)) {
    throw new Error("模板继承循环: " + name);
  }
  seen.add(name);
  const source = fs.readFileSync(path.join(TEMPLATES_DIR, name), "utf-8");
  const { parent, blocks } = parseTemplate(source);

  let html;
  if (parent) {
    // 先渲染父模板得到基础结构，再用子模板的 block 覆盖
    const parentBlocks = parseTemplate(
      fs.readFileSync(path.join(TEMPLATES_DIR, parent), "utf-8")
    ).blocks;
    html = render(parent, seen);
    for (const [blockName, inner] of Object.entries(blocks)) {
      // 用子块内容替换父模板中同名 block 的内容
      const blockRe = new RegExp(
        `\\{%\\s*block\\s+${blockName}\\s*%\\}[\\s\\S]*?\\{%\\s*endblock\\s*%\\}`,
        "g"
      );
      html = html.replace(blockRe, `{% block ${blockName} %}${inner}{% endblock %}`);
    }
    // 父模板自身的 block（未被子模板覆盖的）保持不变，稍后统一清理
    void parentBlocks;
  } else {
    html = source;
  }
  return html;
}

/** 清理剩余的 block 标签，仅保留其中内容。 */
function stripBlockTags(html) {
  return html.replace(/\{%\s*block\s+[\w-]+\s*%\}/g, "").replace(/\{%\s*endblock\s*%\}/g, "");
}

function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const files = fs.readdirSync(TEMPLATES_DIR).filter((f) => f.endsWith(".html"));
  let count = 0;
  for (const file of files) {
    const html = resolveUrlFor(stripBlockTags(render(file)));
    const outName = file.replace(/\.html$/, ".html");
    fs.writeFileSync(path.join(OUT_DIR, outName), html, "utf-8");
    count += 1;
  }
  console.log(`已渲染 ${count} 个模板到 ${OUT_DIR}`);
}

main();
