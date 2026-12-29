/**
 * 移动端菜单纯函数单测（Node 内置 node:test）。
 *
 * uniapp/utils/menu.js 为 ESM（export），Node vm 不能直接加载；读取源码去掉
 * export 关键字后在沙箱运行，验证菜单与 Web 侧边栏 18 项 + 站内通知共 19 项
 * 一一对应，并按 Web data-roles 规则做角色可见性过滤（企业管理员/企业负责人继承）。
 * 运行：npm run test:web
 */

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SCRIPT = path.join(__dirname, "..", "uniapp", "utils", "menu.js");

function loadMenuTools() {
  const code = fs.readFileSync(SCRIPT, "utf8").replace(/^export\s+/gm, "");
  const sandbox = {};
  vm.createContext(sandbox);
  vm.runInContext(
    code +
      "\nthis.__MENU__={ALL_ROLES,MENU_ITEMS,visible_menus,menu_visible,has_menu_access,role_label,role_allows};",
    sandbox
  );
  return sandbox.__MENU__;
}

const {
  ALL_ROLES,
  MENU_ITEMS,
  visible_menus,
  menu_visible,
  has_menu_access,
  role_label,
  role_allows,
} = loadMenuTools();

function keys_of(role) {
  return Array.from(visible_menus(role).map((i) => i.key));
}

test("五种角色全覆盖，角色中文名映射正确", () => {
  assert.deepEqual(Array.from(ALL_ROLES), [
    "admin",
    "operator",
    "inspector",
    "enterprise_admin",
    "enterprise_owner",
  ]);
  assert.equal(role_label("admin"), "系统管理员");
  assert.equal(role_label("operator"), "仓库操作员");
  assert.equal(role_label("inspector"), "质检员");
  assert.equal(role_label("enterprise_admin"), "企业管理员");
  assert.equal(role_label("enterprise_owner"), "企业负责人");
  assert.equal(role_label("unknown"), "unknown");
});

test("全量菜单与 Web 侧边栏 18 项 + 顶部站内通知铃铛一一对应（19 项）", () => {
  const expected = [
    ["dashboard", "生命周期看板"],
    ["batches", "批次管理"],
    ["monitor", "温湿度看板"],
    ["alarms", "告警管理"],
    ["trace", "溯源查询"],
    ["routes", "运输路线"],
    ["quality", "质检管理"],
    ["accounts", "账号与日志"],
    ["archives", "基础档案"],
    ["thresholds", "阈值模板"],
    ["equipment", "设备台账"],
    ["maintenance", "维保工单"],
    ["statistics", "统计报表"],
    ["audit", "审计分析"],
    ["dictionary", "数据字典"],
    ["gateway", "API 网关"],
    ["invites", "邀请码与成员"],
    ["profile", "个人中心"],
    ["notifications", "站内通知"],
  ];
  assert.equal(MENU_ITEMS.length, 19);
  assert.deepEqual(
    Array.from(MENU_ITEMS).map((i) => [i.key, i.title]),
    expected
  );
});

test("角色可见性对齐 Web data-roles：管理员/操作员/质检员各见对应入口", () => {
  const admin = keys_of("admin");
  assert.equal(admin.length, 18);
  assert.ok(admin.indexOf("accounts") !== -1);
  assert.ok(admin.indexOf("invites") === -1);
  assert.equal(has_menu_access("/pages/invites/invites", "admin"), false);

  const operator = keys_of("operator");
  assert.equal(operator.length, 12);
  assert.ok(operator.indexOf("maintenance") !== -1);
  assert.ok(operator.indexOf("quality") === -1);
  assert.ok(operator.indexOf("accounts") === -1);

  const inspector = keys_of("inspector");
  assert.equal(inspector.length, 12);
  assert.ok(inspector.indexOf("quality") !== -1);
  assert.ok(inspector.indexOf("maintenance") === -1);
  assert.ok(inspector.indexOf("accounts") === -1);
});

test("企业管理员继承管理员入口、企业负责人继承全域入口", () => {
  const ent_admin = keys_of("enterprise_admin");
  assert.equal(ent_admin.length, 19);
  assert.ok(ent_admin.indexOf("invites") !== -1);
  assert.ok(ent_admin.indexOf("accounts") !== -1);
  assert.ok(ent_admin.indexOf("quality") !== -1);

  const owner = keys_of("enterprise_owner");
  assert.equal(owner.length, 19);
  assert.ok(has_menu_access("/pages/maintenance/maintenance", "enterprise_owner"));
  assert.ok(has_menu_access("/pages/quality/quality", "enterprise_owner"));
  assert.ok(has_menu_access("/pages/invites/invites", "enterprise_owner"));
});

test("role_allows 支持逗号串与 all，未登录无任何入口", () => {
  assert.equal(role_allows("operator", "all"), true);
  assert.equal(role_allows("operator", "admin,operator"), true);
  assert.equal(role_allows("operator", "admin"), false);
  assert.equal(role_allows("enterprise_admin", "admin"), true);
  assert.equal(role_allows("enterprise_owner", "inspector"), true);
  assert.equal(role_allows("ghost", "all"), false);

  assert.equal(visible_menus("ghost").length, 0);
  assert.equal(menu_visible(null, "admin"), false);
  assert.equal(has_menu_access("/pages/batches/batches", "ghost"), false);
});
