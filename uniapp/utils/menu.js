/**
 * 移动端功能菜单（与 Web 管理端 layout.html 侧边栏 + 通知铃铛一一对应）。
 * 角色可见性与 Web common.js 的 data-roles 规则一致：
 * - 企业管理员（enterprise_admin）在本企业内拥有管理员级权限，继承 admin 可见入口；
 * - 企业负责人（enterprise_owner）拥有本企业全部权限，继承 admin/operator/inspector 可见入口；
 * - 后端各接口 check_permission 仍是最终权限边界，前端隐藏仅用于体验对齐。
 */

export const ROLE_LABELS = {
  admin: "系统管理员",
  operator: "仓库操作员",
  inspector: "质检员",
  enterprise_admin: "企业管理员",
  enterprise_owner: "企业负责人",
};

export const ALL_ROLES = [
  "admin",
  "operator",
  "inspector",
  "enterprise_admin",
  "enterprise_owner",
];

/**
 * 全量业务入口，与 Web layout.html 侧边栏 18 项 + 站内通知铃铛顺序、名称一一对应。
 * roles 取值与 Web data-roles 一致（all 表示全部已登录角色）。
 */
export const MENU_ITEMS = [
  { key: "dashboard", title: "生命周期看板", path: "/pages/dashboard/dashboard", roles: "all", icon: "▤", color: "#1f6feb", group: "监测看板" },
  { key: "batches", title: "批次管理", path: "/pages/batches/batches", roles: "all", icon: "▣", color: "#2f80ed", group: "监测看板" },
  { key: "monitor", title: "温湿度看板", path: "/pages/monitor/monitor", roles: "all", icon: "∿", color: "#00a6a6", group: "监测看板" },
  { key: "alarms", title: "告警管理", path: "/pages/alarms/alarms", roles: "all", icon: "!", color: "#e05252", group: "监测看板" },
  { key: "trace", title: "溯源查询", path: "/pages/trace/trace", roles: "all", icon: "⌕", color: "#6c5ce7", group: "监测看板" },
  { key: "routes", title: "运输路线", path: "/pages/routes/routes", roles: "all", icon: "➤", color: "#f0932b", group: "监测看板" },
  { key: "quality", title: "质检管理", path: "/pages/quality/quality", roles: "inspector,admin", icon: "✓", color: "#27ae60", group: "作业与设备" },
  { key: "accounts", title: "账号与日志", path: "/pages/accounts/accounts", roles: "admin", icon: "☰", color: "#546e7a", group: "分析与配置" },
  { key: "archives", title: "基础档案", path: "/pages/archives/archives", roles: "admin", icon: "▦", color: "#16a085", group: "分析与配置" },
  { key: "thresholds", title: "阈值模板", path: "/pages/thresholds/thresholds", roles: "admin", icon: "◫", color: "#2980b9", group: "分析与配置" },
  { key: "equipment", title: "设备台账", path: "/pages/equipment/equipment", roles: "all", icon: "⚙", color: "#546e7a", group: "作业与设备" },
  { key: "maintenance", title: "维保工单", path: "/pages/maintenance/maintenance", roles: "admin,operator", icon: "✎", color: "#d35400", group: "作业与设备" },
  { key: "statistics", title: "统计报表", path: "/pages/statistics/statistics", roles: "all", icon: "▊", color: "#1f6feb", group: "分析与配置" },
  { key: "audit", title: "审计分析", path: "/pages/audit/audit", roles: "admin", icon: "◈", color: "#8e44ad", group: "分析与配置" },
  { key: "dictionary", title: "数据字典", path: "/pages/dictionary/dictionary", roles: "all", icon: "≡", color: "#7f8c8d", group: "分析与配置" },
  { key: "gateway", title: "API 网关", path: "/pages/gateway/gateway", roles: "admin", icon: "◉", color: "#c0392b", group: "分析与配置" },
  { key: "invites", title: "邀请码与成员", path: "/pages/invites/invites", roles: "enterprise_admin", icon: "✉", color: "#d35400", group: "企业与个人" },
  { key: "profile", title: "个人中心", path: "/pages/profile/profile", roles: "all", icon: "☺", color: "#1f6feb", group: "企业与个人" },
  { key: "notifications", title: "站内通知", path: "/pages/notifications/notifications", roles: "all", icon: "♫", color: "#e67e22", group: "企业与个人" },
];

/** 菜单分组顺序（首页按此顺序渲染分组标题）。 */
export const MENU_GROUPS = ["监测看板", "作业与设备", "分析与配置", "企业与个人"];

/** 角色中文名，未知角色原样返回。 */
export function role_label(role) {
  return ROLE_LABELS[role] || role || "-";
}

/**
 * 角色继承后的有效角色集合，口径与 Web common.js data-roles 处理一致：
 * 企业管理员按管理员级入口渲染；企业负责人继承管理员/操作员/质检员入口。
 */
export function effective_roles(role) {
  if (role === "enterprise_admin") {
    return ["enterprise_admin", "admin"];
  }
  if (role === "enterprise_owner") {
    return ["enterprise_owner", "enterprise_admin", "admin", "operator", "inspector"];
  }
  return role ? [role] : [];
}

/** 判断角色是否满足入口白名单（all 或任一有效角色命中）。 */
export function role_allows(role, roles) {
  const list = Array.isArray(roles) ? roles.slice() : String(roles || "all").split(",");
  if (list.indexOf("all") !== -1) {
    return ALL_ROLES.indexOf(role) !== -1;
  }
  const eff = effective_roles(role);
  for (let i = 0; i < eff.length; i += 1) {
    if (list.indexOf(eff[i]) !== -1) {
      return true;
    }
  }
  return false;
}

/** 当前角色可见菜单：与 Web 侧边栏按角色显隐保持一致。 */
export function visible_menus(role) {
  if (ALL_ROLES.indexOf(role) === -1) {
    return [];
  }
  return MENU_ITEMS.filter(function (item) {
    return role_allows(role, item.roles);
  });
}

/** 菜单项是否对当前角色可见。 */
export function menu_visible(item, role) {
  return !!item && role_allows(role, item.roles);
}

/** 角色对某页面路径是否有前端入口（权限仍由后端最终判定）。 */
export function has_menu_access(path, role) {
  return visible_menus(role).some(function (item) {
    return item.path === path;
  });
}
