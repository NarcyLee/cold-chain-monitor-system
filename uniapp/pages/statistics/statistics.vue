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
      <view class="card-title">经营概览</view>
      <view class="row" v-for="item in overview_items" :key="item.label"><text class="row-label">{{ item.label }}</text><text>{{ item.value }}</text></view>
    </view>

    <view class="card">
      <view class="card-title">分组统计</view>
      <picker :range="dimension_labels" @change="on_dim"><view class="field">维度：{{ dimension_labels[dim_index] }}</view></picker>
      <button class="btn-primary" @click="load_group">查询分组</button>
      <view v-for="(row, i) in group" :key="i" class="row">
        <text class="row-label">{{ group_label(row) }}</text>
        <text>{{ row.count }}</text>
      </view>
      <view v-if="!group.length" class="empty">暂无数据</view>
    </view>

    <view class="card">
      <view class="card-title">批次新建趋势</view>
      <view v-for="(row, i) in trend" :key="i" class="row">
        <text class="row-label">{{ row.day }}</text>
        <text>{{ row.count }}</text>
      </view>
      <view v-if="!trend.length" class="empty">暂无数据</view>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import { err_toast } from "@/utils/ui.js";

const DIMENSIONS = [
  { value: "batch_status", label: "批次状态", key: "status" },
  { value: "category", label: "品类", key: "category" },
  { value: "cold_storage", label: "入库冷库", key: "cold_storage" },
  { value: "alarm_type", label: "告警类型", key: "alarm_type" },
  { value: "quality_result", label: "质检结论", key: "result" },
  { value: "daily_trend", label: "日期", key: "day" },
];

export default {
  data() {
    return {
      overview: {},
      filters: { start_time: "", end_time: "" },
      dimensions: DIMENSIONS,
      dimension_labels: DIMENSIONS.map((d) => d.label),
      dim_index: 0,
      group: [],
      trend: [],
    };
  },
  computed: {
    overview_items() {
      const o = this.overview;
      return [
        { label: "批次总数", value: o.batch_total || 0 },
        { label: "告警总数", value: o.alarm_total || 0 },
        { label: "待处理告警", value: o.alarm_pending || 0 },
        { label: "质检合格率", value: (o.pass_rate || 0) + "%" },
        { label: "平均温度", value: o.avg_temperature || 0 },
        { label: "平均湿度", value: o.avg_humidity || 0 },
      ];
    },
  },
  onShow() {
    this.load_all();
  },
  methods: {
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
    group_label(row) {
      const meta = DIMENSIONS[this.dim_index];
      return row.label || row[meta.key] || "-";
    },
    reset_filters() {
      this.filters.start_time = "";
      this.filters.end_time = "";
      this.load_all();
    },
    load_all() {
      this.load_overview();
      this.load_group();
      this.load_trend();
    },
    async load_overview() {
      try {
        this.overview = (await api.get("/statistics/overview", this.build_query())) || {};
      } catch (err) {
        err_toast(err, "概览加载失败");
      }
    },
    async load_group() {
      const q = Object.assign(this.build_query(), { dimension: DIMENSIONS[this.dim_index].value });
      try {
        const data = await api.get("/statistics/group", q);
        this.group = Array.isArray(data) ? data : (data && data.items) || [];
      } catch (err) {
        err_toast(err, "分组加载失败");
      }
    },
    async load_trend() {
      try {
        const data = await api.get("/statistics/trend", this.build_query());
        this.trend = Array.isArray(data) ? data : [];
      } catch (err) {
        err_toast(err, "趋势加载失败");
      }
    },
  },
};
</script>
