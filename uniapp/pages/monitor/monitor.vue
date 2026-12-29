<template>
  <view class="container">
    <view class="card">
      <view class="card-title">温湿度看板</view>
      <input v-model="batch_no" class="field" placeholder="批次编号" />
      <input v-model="start_time" class="field" placeholder="开始时间（可空，如 2026-12-01 00:00:00）" />
      <input v-model="end_time" class="field" placeholder="结束时间（可空）" />
      <button class="btn-primary" @click="query">{{ tab === "realtime" ? "查询实时" : "查询历史" }}</button>
      <button v-if="can_export" size="mini" class="mt-btn" @click="export_report">导出报表</button>
    </view>

    <view class="tabs">
      <view :class="['tab', tab === 'realtime' ? 'tab-active' : '']" @click="switch_tab('realtime')">实时看板</view>
      <view :class="['tab', tab === 'history' ? 'tab-active' : '']" @click="switch_tab('history')">历史曲线</view>
    </view>

    <view class="card">
      <view class="card-title">{{ tab === "realtime" ? "实时数据" : "历史数据" }}</view>
      <view class="metrics">
        <view class="metric"><text class="row-label">最新温度</text><text class="value">{{ latest.temperature != null ? latest.temperature + " ℃" : "-" }}</text></view>
        <view class="metric"><text class="row-label">最新湿度</text><text class="value">{{ latest.humidity != null ? latest.humidity + " %" : "-" }}</text></view>
      </view>
      <view v-if="tab === 'realtime'" class="row"><text class="row-label">最新采集时间</text><text>{{ fmt(latest.recorded_at) }}</text></view>
      <line-chart canvas_id="monitor-chart" :series="series"></line-chart>
      <block v-if="tab === 'history'">
        <view v-for="(row, i) in history" :key="i" class="row">
          <text class="row-label">{{ fmt(row.recorded_at) }}</text>
          <text>{{ row.temperature }} ℃ / {{ row.humidity }} %（{{ row.source || "-" }}）</text>
        </view>
        <view v-if="!history.length" class="empty">暂无历史数据</view>
      </block>
    </view>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { err_toast, toast, format_datetime } from "@/utils/ui.js";
import { role_allows } from "@/utils/menu.js";
import LineChart from "@/components/line-chart/line-chart.vue";

const REFRESH_MS = 3000;

export default {
  components: { LineChart },
  data() {
    const user = get_user() || {};
    return {
      batch_no: "",
      start_time: "",
      end_time: "",
      tab: "realtime",
      latest: {},
      series: [],
      history: [],
      timer: null,
      can_export: role_allows(user.role, "admin,operator"),
    };
  },
  onLoad(query) {
    if (query.batch_no) {
      this.batch_no = query.batch_no;
    }
  },
  onShow() {
    if (this.batch_no) {
      this.run_query();
    }
  },
  onHide() {
    this.stop_refresh();
  },
  onUnload() {
    this.stop_refresh();
  },
  methods: {
    fmt: format_datetime,
    stop_refresh() {
      if (this.timer) {
        clearInterval(this.timer);
        this.timer = null;
      }
    },
    start_refresh() {
      this.stop_refresh();
      this.timer = setInterval(() => {
        if (this.tab === "realtime") {
          this.load_realtime();
        }
      }, REFRESH_MS);
    },
    switch_tab(name) {
      this.tab = name;
      if (name === "realtime") {
        this.run_query();
      } else {
        this.stop_refresh();
      }
    },
    query() {
      if (!this.batch_no) {
        toast("请输入批次编号");
        return;
      }
      this.run_query();
    },
    run_query() {
      if (this.tab === "realtime") {
        this.load_realtime();
        this.start_refresh();
      } else {
        this.load_history();
      }
    },
    async load_realtime() {
      if (!this.batch_no) {
        return;
      }
      try {
        const data = await api.get("/dashboard/realtime", { batch_no: this.batch_no });
        this.latest = data.latest || {};
        this.series = data.series || [];
      } catch (err) {
        err_toast(err, "实时数据加载失败");
      }
    },
    async load_history() {
      if (!this.batch_no) {
        toast("请输入批次编号");
        return;
      }
      const q = { batch_no: this.batch_no, page: 1, page_size: 200 };
      if (this.start_time) q.start_time = this.start_time;
      if (this.end_time) q.end_time = this.end_time;
      try {
        const data = await api.get("/env-data", q);
        this.history = data.list || [];
        this.series = this.history.map((r) => ({
          time: r.recorded_at,
          temperature: r.temperature,
          humidity: r.humidity,
        }));
      } catch (err) {
        err_toast(err, "历史数据加载失败");
      }
    },
    async export_report() {
      const q = { batch_no: this.batch_no, start_time: this.start_time, end_time: this.end_time };
      if (!q.batch_no && !q.start_time && !q.end_time) {
        toast("请填写批次编号或时间范围");
        return;
      }
      try {
        await api.download("/reports/export", q, "report.csv");
        toast("报表已开始下载", "success");
      } catch (err) {
        err_toast(err, "导出失败");
      }
    },
  },
};
</script>

<style scoped>
.metrics { display: flex; gap: 24rpx; margin-bottom: 12rpx; }
.metric { flex: 1; display: flex; flex-direction: column; }
.value { font-size: 36rpx; font-weight: 600; color: #1f6feb; }
.mt-btn { margin-top: 12rpx; }
</style>
