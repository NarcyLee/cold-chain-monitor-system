"""页面路由：渲染 Web 管理端页面模板。

说明：
1. 本蓝图只返回页面骨架，页面数据一律通过 ``/api`` 接口获取；
2. 页面本身的访问控制不在此处强制，未登录由前端统一请求层按 1002 跳转登录页，
   数据层面的权限由后端接口强制拦截并写越权日志（BR-03）；
3. 页面路径为根路径，与 ``/api`` 接口路由分离，二者不冲突。
"""

from flask import Blueprint, redirect, render_template, url_for

page_bp = Blueprint("page", __name__)


@page_bp.get("/")
def index():
    """根路径跳转批次管理页（全角色可读的核心业务页）。"""
    return redirect(url_for("page.batches"))


@page_bp.get("/login")
def login():
    """P01 登录页。"""
    return render_template("login.html")


@page_bp.get("/accounts")
def accounts():
    """P02 账号与日志页。"""
    return render_template("accounts.html")


@page_bp.get("/archives")
def archives():
    """P03 档案页。"""
    return render_template("archives.html")


@page_bp.get("/batches")
def batches():
    """P04 批次管理页。"""
    return render_template("batches.html")


@page_bp.get("/dashboard")
def dashboard():
    """P12 批次生命周期看板页：状态分布、时间线、筛选列表，全角色只读。"""
    return render_template("dashboard.html")


@page_bp.get("/equipment")
def equipment():
    """P13 设备台账页：设备档案、校准到期、采集质量，管理由管理员操作。"""
    return render_template("equipment.html")


@page_bp.get("/monitor")
def monitor():
    """P05 温湿度看板页。"""
    return render_template("monitor.html")


@page_bp.get("/alarms")
def alarms():
    """P06 告警页。"""
    return render_template("alarms.html")


@page_bp.get("/quality")
def quality():
    """P07 质检页。"""
    return render_template("quality.html")


@page_bp.get("/trace")
def trace():
    """P08 溯源页。"""
    return render_template("trace.html")


@page_bp.get("/routes")
def routes():
    """P09 运输路线页。"""
    return render_template("routes.html")


@page_bp.get("/notifications")
def notifications():
    """P10 站内通知页。"""
    return render_template("notifications.html")


@page_bp.get("/thresholds")
def thresholds():
    """P11 品类阈值模板配置页（管理员维护，其余角色仅可查看批次阈值）。"""
    return render_template("thresholds.html")


@page_bp.get("/statistics")
def statistics():
    """P14 统计报表中心页（新增）：跨批次聚合统计，全角色只读。"""
    return render_template("statistics.html")


@page_bp.get("/audit")
def audit():
    """P15 操作日志审计分析页（新增）：日志聚合与异常检测，仅管理员可见。"""
    return render_template("audit.html")


@page_bp.get("/dictionary")
def dictionary():
    """P16 数据字典与参数配置页（新增）：查询全员只读，维护仅管理员。"""
    return render_template("dictionary.html")


@page_bp.get("/gateway")
def gateway():
    """P17 API 网关管理页（新增）：网关状态与访问日志，仅管理员可见。"""
    return render_template("gateway.html")


@page_bp.get("/maintenance")
def maintenance():
    """P18 设备维保工单页（FR-22）：工单列表、新增/完成与校准到期提醒推送。"""
    return render_template("maintenance.html")


@page_bp.get("/enterprise-register")
def enterprise_register():
    """P19 企业注册页（FR-23）：公开页面，注册企业并自动生成企业超级管理员账号。"""
    return render_template("enterprise_register.html")


@page_bp.get("/employee-register")
def employee_register():
    """P20 员工注册页（FR-23）：公开页面，凭企业邀请码注册并归属对应企业与角色。"""
    return render_template("employee_register.html")


@page_bp.get("/invites")
def invites():
    """P21 邀请码与成员管理页（FR-23）：企业超级管理员生成邀请码、管理本企业成员。"""
    return render_template("invites.html")


@page_bp.get("/profile")
def profile():
    """P22 个人中心页（FR-23）：修改本人昵称、上传头像，未上传时展示默认头像。"""
    return render_template("profile.html")


@page_bp.get("/forgot-password")
def forgot_password():
    """P23 忘记密码页（FR-24）：手机号收模拟验证码，校验通过后重置密码。"""
    return render_template("forgot_password.html")


@page_bp.get("/force-change")
def force_change():
    """P24 负责人首次登录强制修改页（FR-24）：必须修改账号名称与新密码方可进入系统。"""
    return render_template("force_change.html")
