/**
 * 质检照片上传纯函数前端单元测试（Node 内置 node:test，无需额外依赖）。
 *
 * uniapp/utils/photo.js 为 ESM（export），Node vm 不能直接加载。
 * 读取源码去掉 export 关键字后在沙箱运行，验证表单构造、扩展名预校验、URL 拼装。
 * 运行：npm run test:web
 */

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SCRIPT = path.join(__dirname, "..", "uniapp", "utils", "photo.js");

function loadPhotoTools() {
  const code = fs
    .readFileSync(SCRIPT, "utf-8")
    .replace(/export\s+const/g, "var")
    .replace(/export\s+function/g, "function");
  const sandbox = {};
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: "photo.js" });
  return {
    DEFAULT_ALLOWED_EXT: sandbox.DEFAULT_ALLOWED_EXT,
    buildPhotoForm: sandbox.buildPhotoForm,
    fileExt: sandbox.fileExt,
    isSupportedExt: sandbox.isSupportedExt,
    photoUrl: sandbox.photoUrl,
  };
}

test("buildPhotoForm：必带 batch_no，check_id 有值才带", () => {
  const { buildPhotoForm } = loadPhotoTools();
  const f1 = buildPhotoForm("B001", null);
  assert.equal(f1.batch_no, "B001");
  assert.equal(f1.check_id, undefined);
  const f2 = buildPhotoForm("B001", 5);
  assert.equal(f2.check_id, "5");
  const f3 = buildPhotoForm("B001", 0);
  assert.equal(f3.check_id, "0");
});

test("fileExt：大小写归一，无扩展名返回空串", () => {
  const { fileExt } = loadPhotoTools();
  assert.equal(fileExt("a.JPG"), "jpg");
  assert.equal(fileExt("photo.png"), "png");
  assert.equal(fileExt("noext"), "");
  assert.equal(fileExt(""), "");
});

test("isSupportedExt：白名单内通过，危险类型拒绝", () => {
  const { isSupportedExt } = loadPhotoTools();
  assert.equal(isSupportedExt("a.jpg"), true);
  assert.equal(isSupportedExt("b.webp"), true);
  assert.equal(isSupportedExt("c.exe"), false);
  assert.equal(isSupportedExt("d.txt"), false);
  assert.equal(isSupportedExt("e.exe", ["exe"]), true);
});

test("photoUrl：仅取文件名拼静态路径，防路径穿越", () => {
  const { photoUrl } = loadPhotoTools();
  assert.equal(
    photoUrl("uploads/quality/abc123.jpg", ""),
    "/uploads/quality/abc123.jpg"
  );
  assert.equal(
    photoUrl("uploads/quality/abc123.jpg", "http://localhost:5000"),
    "http://localhost:5000/uploads/quality/abc123.jpg"
  );
  // 反斜杠路径与 ../ 片段均只取末段文件名
  assert.equal(
    photoUrl("uploads\\quality\\..\\evil.jpg", ""),
    "/uploads/quality/evil.jpg"
  );
  assert.equal(photoUrl("", ""), "");
});

test("组合：构造表单→校验扩展名→拼 URL 端到端一致", () => {
  const t = loadPhotoTools();
  const form = t.buildPhotoForm("B20260001", 7);
  assert.equal(form.batch_no, "B20260001");
  assert.equal(t.isSupportedExt("现场照片.JPEG"), true);
  const url = t.photoUrl("uploads/quality/xyz.jpeg", "https://api.example");
  assert.equal(url, "https://api.example/uploads/quality/xyz.jpeg");
});
