<template>
  <view class="container">
    <view class="card">
      <input v-model="batch_no" class="field" placeholder="批次编号" />
      <button class="btn-primary" @click="load">查询</button>
    </view>

    <block v-if="result">
      <view class="card">
        <view class="card-title">基础信息</view>
        <view class="row">
          <text class="row-label">批次编号</text>
          <text>{{ batch.batch_no || '-' }}</text>
        </view>
        <view class="row">
          <text class="row-label">品名</text>
          <text>{{ batch.product_name || '-' }}</text>
        </view>
        <view class="row">
          <text class="row-label">状态</text>
          <text :class="['badge', batch_status_class(batch.status)]">
            {{ batch_status_text(batch.status) }}
          </text>
        </view>
      </view>

      <view class="card">
        <view class="card-title">流转记录</view>
        <view v-for="(item, index) in transfers" :key="index" class="row">
          <text>
            {{ format_datetime(item.created_at) }} ·
            {{ item.operation_type === 'inbound' ? '入库' : '出库' }} ·
            {{ item.location || '-' }}
          </text>
        </view>
        <view v-if="!transfers.length" class="empty">暂无数据</view>
      </view>

      <view class="card">
        <view class="card-title">温湿度曲线</view>
        <line-chart canvas_id="trace-chart" :series="env_data"></line-chart>
      </view>

      <view class="card">
        <view class="card-title">告警记录</view>
        <view v-for="(item, index) in alarms" :key="index" class="row">
          <text>
            {{ alarm_type_text(item.alarm_type) }} ·
            {{ item.trigger_value }}/{{ item.threshold }} ·
            {{ alarm_status_text(item.status) }}
          </text>
        </view>
        <view v-if="!alarms.length" class="empty">暂无数据</view>
      </view>

      <view class="card">
        <view class="card-title">质检记录</view>
        <view v-for="(item, index) in quality_checks" :key="index" class="row">
          <text>
            {{ quality_result_text(item.result) }} ·
            {{ item.remark || '-' }} ·
            {{ format_datetime(item.created_at) }}
          </text>
        </view>
        <view v-if="!quality_checks.length" class="empty">暂无数据</view>
      </view>
    </block>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import {
  alarm_status_text,
  alarm_type_text,
  batch_status_class,
  batch_status_text,
  format_datetime,
  quality_result_text,
} from "@/utils/format.js";
import LineChart from "@/components/line-chart/line-chart.vue";

export default {
  components: { LineChart },
  data() {
    return { batch_no: "", result: null };
  },
  computed: {
    batch() {
      return (this.result && this.result.batch) || {};
    },
    transfers() {
      return (this.result && this.result.transfers) || [];
    },
    env_data() {
      return (this.result && this.result.env_data) || [];
    },
    alarms() {
      return (this.result && this.result.alarms) || [];
    },
    quality_checks() {
      return (this.result && this.result.quality_checks) || [];
    },
  },
  onLoad(query) {
    if (query.batch_no) {
      this.batch_no = query.batch_no;
      this.load();
    }
  },
  methods: {
    batch_status_text,
    batch_status_class,
    alarm_type_text,
    alarm_status_text,
    quality_result_text,
    format_datetime,
    async load() {
      if (!this.batch_no) {
        uni.showToast({ title: "请输入批次编号", icon: "none" });
        return;
      }
      try {
        this.result = await api.get("/trace/" + encodeURIComponent(this.batch_no));
      } catch (err) {
        this.result = null;
        uni.showToast({ title: (err && err.message) || "查询失败", icon: "none" });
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
</style>
