<template>
  <view class="container guest">
    <view class="hero">
      <view>
        <view class="hero-title">ColdTrace</view>
        <view class="hero-sub">冷链两段溯源监测 · 游客预览</view>
      </view>
      <view class="hero-badge">只读示例</view>
    </view>

    <view class="notice">
      当前为游客预览模式：以下为内置示例数据，不调用后端接口、不写入数据库；登录后可体验与 Web 管理端一致的完整功能。
    </view>

    <view class="kpi-grid">
      <view v-for="item in kpis" :key="item.label" class="kpi">
        <view class="kpi-label">{{ item.label }}</view>
        <view class="kpi-value">{{ item.value }}</view>
        <view class="kpi-note">{{ item.note }}</view>
      </view>
    </view>

    <view class="card">
      <view class="card-title">批次状态分布（示例）</view>
      <view v-for="bar in status_bars" :key="bar.name" class="bar-row">
        <text class="bar-name">{{ bar.name }}</text>
        <view class="bar-track">
          <view class="bar-fill" :class="bar.cls" :style="{ width: bar.width }"></view>
        </view>
        <text class="bar-count">{{ bar.count }}</text>
      </view>
      <view class="tip">批次看板支持按状态筛选、时间线联动与跳转溯源。</view>
    </view>

    <view class="card">
      <view class="card-title">最近告警（示例）</view>
      <view v-for="alarm in alarms" :key="alarm.batch_no" class="alarm-item">
        <view class="alarm-head">
          <text class="alarm-batch">{{ alarm.batch_no }}</text>
          <text class="badge" :class="alarm.cls">{{ alarm.status }}</text>
        </view>
        <view class="alarm-meta">{{ alarm.time }} · {{ alarm.type }} {{ alarm.value }}</view>
      </view>
      <view class="tip">告警采用温湿度独立双阈值滞环判定，操作员与管理员可确认处理。</view>
    </view>

    <view class="card">
      <view class="card-title">溯源链路（示例：B20260008）</view>
      <view v-for="(step, idx) in timeline" :key="idx" class="tl-row">
        <view class="tl-rail">
          <view class="tl-dot"></view>
          <view v-if="idx < timeline.length - 1" class="tl-line"></view>
        </view>
        <view class="tl-content">
          <view class="tl-title">{{ step.title }}</view>
          <view class="tl-desc">{{ step.desc }}</view>
        </view>
      </view>
    </view>

    <view class="card">
      <view class="card-title">移动端功能</view>
      <view v-for="feature in features" :key="feature.name" class="feature">
        <text class="feature-name">{{ feature.name }}</text>
        <text class="feature-desc">{{ feature.desc }}</text>
      </view>
    </view>

    <view class="card">
      <view class="card-title">角色与权限说明</view>
      <view v-for="role in roles" :key="role.name" class="perm-row">
        <view class="perm-name">{{ role.name }}</view>
        <view class="perm-desc">{{ role.desc }}</view>
      </view>
      <view class="tip">本 App 为 Web 管理端镜像客户端，全部已登录角色均可使用，权限由后端统一校验。</view>
    </view>

    <view class="actions">
      <button class="btn-primary" @click="go_login">返回登录</button>
      <view class="action-row">
        <button class="btn-ghost" @click="go_enterprise">企业注册</button>
        <button class="btn-ghost" @click="go_employee">员工邀请码注册</button>
      </view>
    </view>

    <view class="foot">游客预览仅展示静态示例，不产生任何数据写入；正式业务请登录后使用。</view>
  </view>
</template>

<script>
export default {
  data() {
    return {
      kpis: [
        { label: "在库批次", value: "12", note: "较昨日 +2" },
        { label: "转运中批次", value: "5", note: "覆盖 3 条路线" },
        { label: "待处理告警", value: "3", note: "1 条温度偏高" },
        { label: "今日质检", value: "8", note: "合格率 87.5%" },
      ],
      status_bars: [
        { name: "新建", count: 2, width: "10%", cls: "fill-new" },
        { name: "在库", count: 12, width: "60%", cls: "fill-storage" },
        { name: "转运中", count: 5, width: "25%", cls: "fill-transit" },
      ],
      alarms: [
        {
          batch_no: "B20260008",
          time: "12-23 10:42",
          type: "温度",
          value: "8.6℃ / 8.0℃",
          status: "未处理",
          cls: "badge-pending",
        },
        {
          batch_no: "B20260005",
          time: "12-23 09:15",
          type: "湿度",
          value: "87.2% / 85.0%",
          status: "已确认",
          cls: "badge-ok",
        },
        {
          batch_no: "B20260003",
          time: "12-22 21:08",
          type: "温度",
          value: "10.4℃ / 10.0℃",
          status: "已确认",
          cls: "badge-ok",
        },
      ],
      timeline: [
        { title: "批次新建", desc: "草莓 · 按品类模板生效阈值 · 操作员 operator01" },
        { title: "入库仓储段", desc: "冷库 CS001 · 温度 8.0℃ / 湿度 85.0% 阈值监测中" },
        { title: "温湿度与告警", desc: "温度超上限触发告警，站内通知已推送" },
        { title: "质检记录", desc: "质检员提交结论与备注，可上传现场照片" },
        { title: "出库转运", desc: "绑定冷链车辆与运输路线，进入转运段监测" },
      ],
      features: [
        { name: "批次管理", desc: "批次查询、新建、入库、出库、调度、调节与签收" },
        { name: "温湿度曲线", desc: "实时温湿度与历史记录查询，自动刷新" },
        { name: "告警管理", desc: "按状态/类型/批次筛选，操作员与管理员可确认" },
        { name: "质检提交", desc: "合格/不合格与备注校验，上传质检照片，离线补传" },
        { name: "溯源查询", desc: "按批次编号查看全链路五类数据并可导出报告" },
        { name: "维保工单", desc: "操作员提交维保申请，管理员审核办结或驳回" },
        { name: "统计与台账", desc: "看板、统计报表、设备台账、运输路线与基础档案" },
        { name: "企业协同", desc: "企业注册、邀请码成员管理、个人中心与站内通知" },
      ],
      roles: [
        { name: "质检员", desc: "质检提交、照片上传，批次/温湿度/告警/溯源/设备台账只读" },
        { name: "仓库操作员", desc: "批次流转、告警确认、维保申请、运输路线与报表导出" },
        { name: "企业负责人 / 企业管理员", desc: "本企业成员与邀请码管理、本企业全部业务功能" },
        { name: "系统管理员", desc: "账号、档案、设备、统计审计与系统配置等管理功能" },
      ],
    };
  },
  methods: {
    go_login() {
      uni.reLaunch({ url: "/pages/login/login" });
    },
    go_enterprise() {
      uni.navigateTo({
        url: "/pages/enterprise-register/enterprise-register",
      });
    },
    go_employee() {
      uni.navigateTo({
        url: "/pages/employee-register/employee-register",
      });
    },
  },
};
</script>

<style scoped>
.guest {
  padding-bottom: 60rpx;
}

.hero {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  padding: 32rpx 28rpx;
  margin-bottom: 20rpx;
  border-radius: 16rpx;
  background: linear-gradient(120deg, #16568c 0%, #1f6fb2 60%, #3d8fd1 100%);
  color: #ffffff;
}

.hero-title {
  font-size: 44rpx;
  font-weight: 700;
  letter-spacing: 2rpx;
}

.hero-sub {
  margin-top: 6rpx;
  font-size: 24rpx;
  color: rgba(255, 255, 255, 0.88);
}

.hero-badge {
  padding: 6rpx 16rpx;
  border-radius: 999rpx;
  background: rgba(255, 255, 255, 0.2);
  border: 1rpx solid rgba(255, 255, 255, 0.55);
  font-size: 22rpx;
  white-space: nowrap;
}

.notice {
  margin-bottom: 20rpx;
  padding: 18rpx 20rpx;
  border-radius: 12rpx;
  background: #eaf3fb;
  border: 1rpx solid #cfe2f4;
  color: #16568c;
  font-size: 24rpx;
  line-height: 1.7;
}

.kpi-grid {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  margin-bottom: 4rpx;
}

.kpi {
  width: 48.5%;
  margin-bottom: 16rpx;
  padding: 20rpx 22rpx;
  border-radius: 14rpx;
  background: #ffffff;
  border: 1rpx solid #dfe8f2;
  box-shadow: 0 4rpx 14rpx rgba(22, 86, 140, 0.06);
}

.kpi-label {
  color: #6b7a90;
  font-size: 24rpx;
}

.kpi-value {
  margin: 6rpx 0 2rpx;
  color: #16568c;
  font-size: 46rpx;
  font-weight: 700;
  line-height: 1.2;
}

.kpi-note {
  color: #6b7a90;
  font-size: 22rpx;
}

.bar-row {
  display: flex;
  align-items: center;
  margin-bottom: 18rpx;
}

.bar-name {
  width: 96rpx;
  color: #6b7a90;
  font-size: 24rpx;
}

.bar-track {
  flex: 1;
  height: 16rpx;
  border-radius: 999rpx;
  background: #edf2f8;
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  border-radius: 999rpx;
}

.fill-new {
  background: #3d8fd1;
}

.fill-storage {
  background: #1f7a3f;
}

.fill-transit {
  background: #e8a33d;
}

.bar-count {
  width: 60rpx;
  text-align: right;
  color: #33475e;
  font-size: 24rpx;
}

.tip {
  margin-top: 4rpx;
  color: #8a94a6;
  font-size: 22rpx;
  line-height: 1.6;
}

.alarm-item {
  padding: 16rpx 0;
  border-bottom: 1rpx solid #eef1f6;
}

.alarm-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.alarm-batch {
  color: #243142;
  font-size: 28rpx;
  font-weight: 600;
}

.alarm-meta {
  margin-top: 6rpx;
  color: #6b7a90;
  font-size: 24rpx;
}

.badge {
  padding: 2rpx 14rpx;
  border-radius: 999rpx;
  font-size: 22rpx;
}

.badge-pending {
  color: #a52828;
  background: #fdeeee;
}

.badge-ok {
  color: #1f7a3f;
  background: #eaf7ee;
}

.tl-row {
  display: flex;
}

.tl-rail {
  width: 32rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.tl-dot {
  width: 16rpx;
  height: 16rpx;
  margin-top: 10rpx;
  border-radius: 50%;
  background: #1f6fb2;
  border: 3rpx solid #ffffff;
  box-shadow: 0 0 0 2rpx #bcd4e8;
}

.tl-line {
  flex: 1;
  width: 3rpx;
  margin: 4rpx 0;
  background: #d6e5f3;
}

.tl-content {
  flex: 1;
  padding: 0 0 22rpx 12rpx;
}

.tl-title {
  color: #243142;
  font-size: 28rpx;
  font-weight: 600;
}

.tl-desc {
  margin-top: 4rpx;
  color: #6b7a90;
  font-size: 24rpx;
  line-height: 1.6;
}

.feature {
  display: flex;
  justify-content: space-between;
  gap: 20rpx;
  padding: 14rpx 0;
  border-bottom: 1rpx solid #eef1f6;
}

.feature-name {
  width: 160rpx;
  color: #243142;
  font-size: 26rpx;
  font-weight: 600;
}

.feature-desc {
  flex: 1;
  color: #6b7a90;
  font-size: 24rpx;
  text-align: right;
  line-height: 1.5;
}

.perm-row {
  padding: 14rpx 0;
  border-bottom: 1rpx solid #eef1f6;
}

.perm-name {
  color: #243142;
  font-size: 26rpx;
  font-weight: 600;
}

.perm-desc {
  margin-top: 4rpx;
  color: #6b7a90;
  font-size: 24rpx;
  line-height: 1.6;
}

.actions {
  margin-top: 24rpx;
}

.btn-primary {
  background-color: #1f6feb;
  color: #ffffff;
  border-radius: 10rpx;
  font-size: 30rpx;
}

.action-row {
  display: flex;
  gap: 16rpx;
  margin-top: 16rpx;
}

.btn-ghost {
  flex: 1;
  background-color: #ffffff;
  color: #1f6feb;
  border: 1rpx solid #1f6feb;
  border-radius: 10rpx;
  font-size: 26rpx;
}

.foot {
  margin-top: 24rpx;
  text-align: center;
  color: #8a94a6;
  font-size: 22rpx;
  line-height: 1.6;
}
</style>
