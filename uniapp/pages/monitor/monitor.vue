<template>
  <view class="container">
    <view class="card">
      <input v-model="batch_no" class="field" placeholder="批次编号" />
      <button class="btn-primary" @click="load">查询</button>
    </view>

    <view class="card">
      <view class="card-title">实时温湿度</view>
      <view class="metrics">
        <view class="metric">
          <text class="row-label">最新温度</text>
          <text class="value">{{ latest.temperature != null ? latest.temperature + '℃' : '-' }}</text>
        </view>
        <view class="metric">
          <text class="row-label">最新湿度</text>
          <text class="value">{{ latest.humidity != null ? latest.humidity + '%' : '-' }}</text>
        </view>
      </view>
      <line-chart canvas_id="monitor-chart" :series="series"></line-chart>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import LineChart from "@/components/line-chart/line-chart.vue";

export default {
  components: { LineChart },
  data() {
    return { batch_no: "", latest: {}, series: [] };
  },
  onLoad(query) {
    if (query.batch_no) {
      this.batch_no = query.batch_no;
      this.load();
    }
  },
  methods: {
    async load() {
      if (!this.batch_no) {
        uni.showToast({ title: "请输入批次编号", icon: "none" });
        return;
      }
      try {
        const data = await api.get("/dashboard/realtime", {
          batch_no: this.batch_no,
        });
        this.latest = data.latest || {};
        this.series = data.series || [];
      } catch (err) {
        uni.showToast({ title: (err && err.message) || "加载失败", icon: "none" });
      }
    },
  },
};
</script>

<style scoped>
.field {
  border: 1rpx solid #dfe4ec;
  border-radius: 10rpx;
  padding: 18rpx;
  margin-bottom: 16rpx;
}

.metrics {
  display: flex;
  gap: 24rpx;
  margin-bottom: 16rpx;
}

.metric {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.value {
  font-size: 36rpx;
  font-weight: 600;
  color: #1f6feb;
}
</style>
