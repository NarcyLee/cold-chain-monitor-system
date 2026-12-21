<template>
  <view class="container">
    <view class="card">
      <view class="card-title">批次生效阈值</view>
      <input v-model="batch_no" class="field" placeholder="输入批次编号" />
      <button class="btn-primary" @click="load">查询</button>
      <view class="tip">阈值按【批次覆盖 → 品类模板 → 档案兜底】三级优先级解析。</view>
    </view>

    <view v-if="profile" class="card">
      <view class="row">
        <text class="row-label">温度上限</text>
        <text>{{ profile.temp_upper }}（{{ source_text(profile, 'temp_upper') }}）</text>
      </view>
      <view class="row">
        <text class="row-label">温度滞环</text>
        <text>{{ profile.temp_lower }}（{{ source_text(profile, 'temp_lower') }}）</text>
      </view>
      <view class="row">
        <text class="row-label">湿度上限</text>
        <text>{{ profile.humidity_upper }}（{{ source_text(profile, 'humidity_upper') }}）</text>
      </view>
      <view class="row">
        <text class="row-label">湿度滞环</text>
        <text>{{ profile.humidity_lower }}（{{ source_text(profile, 'humidity_lower') }}）</text>
      </view>
    </view>

    <view v-if="!profile" class="empty">输入批次编号查看生效阈值</view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import { threshold_source_text } from "@/utils/format.js";

export default {
  data() {
    return {
      batch_no: "",
      profile: null,
    };
  },
  methods: {
    source_text(profile, field) {
      var sources = profile.threshold_source || {};
      return threshold_source_text(sources[field]);
    },
    async load() {
      if (!this.batch_no) {
        uni.showToast({ title: "请输入批次编号", icon: "none" });
        return;
      }
      try {
        const data = await api.get(
          "/batches/" + encodeURIComponent(this.batch_no) + "/thresholds"
        );
        this.profile = data;
      } catch (err) {
        this.profile = null;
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
.tip {
  color: #8a94a6;
  font-size: 24rpx;
  margin-top: 12rpx;
}
.row-label {
  color: #57606f;
}
</style>
