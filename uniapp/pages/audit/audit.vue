<template>
  <view class="container">
    <view class="card">
      <view class="card-title">筛选条件</view>
      <input v-model="filters.start_time" class="field" placeholder="开始时间（可空，如 2026-12-01 00:00:00）" />
      <input v-model="filters.end_time" class="field" placeholder="结束时间（可空）" />
      <button class="btn-primary" @click="load_all">应用筛选</button>
      <button size="mini" @click="reset_filters">重置</button>
    </view>

    <view class="card">
      <view class="card-title">审计概览</view>
      <view class="row" v-for="item in overview_items" :key="item.label"><text class="row-label">{{ item.label }}</text><text>{{ item.value }}</text></view>
    </view>

    <view class="card">
      <view class="card-title">分组统计</view>
      <picker :range="dimensions" @change="on_dim"><view class="field">维度：{{ dimensions[dim_index] }}</view></picker>
      <button class="btn-primary" @click="load_group">查询</button>
      <view v-for="(row, i) in group" :key="i" class="row"><text class="row-label">{{ label_of(row) }}</text><text>{{ row.count }}</text></view>
      <view v-if="!group.length" class="empty">暂无数据</view>
    </view>

    <view class="card">
      <view class="card-title">异常行为审计</view>
      <view v-for="(row, i) in anomalies" :key="i" class="item">
        <view class="row"><text class="row-label">等级 / 类型</text><text>{{ level_text(row.level) }} / {{ row.label }}</text></view>
        <view class="row"><text class="row-label">操作人 / 次数</text><text>{{ row.operator }} / {{ row.count }}</text></view>
        <view class="row"><text class="row-label">最近时间</text><text>{{ fmt(row.last_time) }}</text></view>
        <view class="row"><text class="row-label">说明</text><text>{{ row.description }}</text></view>
      </view>
      <view v-if="!anomalies.length" class="empty">暂无异常行为</view>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import { err_toast, format_datetime } from "@/utils/ui.js";

const DIMS = [
  ["operation_type", "操作类型"],
  ["operator", "操作人"],
  ["hour", "小时"],
  ["day", "日期"],
];
const LEVEL_TEXT = { high: "高危", medium: "中危", low: "低危" };

export default {
  data() {
    return {
      overview: {},
      filters: { start_time: "", end_time: "" },
      dimensions: DIMS.map((d) => d[1]),
      dim_index: 0,
      group: [],
      anomalies: [],
    };
  },
  computed: {
    overview_items() {
      const o = this.overview;
      return [
        { label: "日志总数", value: o.total_logs || 0 },
        { label: "操作人数", value: o.unique_operators || 0 },
        { label: "登录失败", value: o.login_failed || 0 },
        { label: "越权访问", value: o.forbidden_access || 0 },
        { label: "敏感操作", value: o.sensitive_ops || 0 },
        { label: "导出操作", value: o.export_ops || 0 },
      ];
    },
  },
  onShow() {
    this.load_all();
  },
  methods: {
    fmt: format_datetime,
    level_text(level) {
      return LEVEL_TEXT[level] || level || "-";
    },
    build_query() {
      const q = {};
      if (this.filters.start_time) q.start_time = this.filters.start_time;
      if (this.filters.end_time) q.end_time = this.filters.end_time;
      return q;
    },
    on_dim(e) {
      this.dim_index = Number(e.detail.value);
      this.load_group();
    },
    reset_filters() {
      this.filters.start_time = "";
      this.filters.end_time = "";
      this.load_all();
    },
    load_all() {
      this.load_overview();
      this.load_group();
      this.load_anomalies();
    },
    label_of(row) {
      const key = DIMS[this.dim_index][0];
      return row[key] || row.label || "-";
    },
    async load_overview() {
      try {
        this.overview = (await api.get("/audit/overview", this.build_query())) || {};
      } catch (err) {
        err_toast(err, "审计概览加载失败");
      }
    },
    async load_group() {
      const q = Object.assign(this.build_query(), { dimension: DIMS[this.dim_index][0] });
      try {
        const data = await api.get("/audit/group", q);
        this.group = Array.isArray(data) ? data : [];
      } catch (err) {
        err_toast(err, "分组加载失败");
      }
    },
    async load_anomalies() {
      try {
        const data = await api.get("/audit/anomalies", this.build_query());
        this.anomalies = Array.isArray(data) ? data : (data && data.items) || [];
      } catch (err) {
        err_toast(err, "异常审计加载失败");
      }
    },
  },
};
</script>
