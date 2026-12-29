<template>
  <view class="container">
    <view class="card">
      <input v-model="batch_no" class="field" placeholder="批次编号" />
      <button class="btn-primary" @click="load">查询</button>
      <button v-if="can_export" size="mini" class="mt-btn" @click="export_pdf">导出溯源报告 PDF</button>
    </view>

    <block v-if="result">
      <view class="card">
        <view class="card-title">基础信息</view>
        <view class="row">
          <text class="row-label">批次编号</text>
          <text>{{ batch.batch_no || "-" }}</text>
        </view>
        <view class="row">
          <text class="row-label">品名</text>
          <text>{{ batch.product_name || "-" }}</text>
        </view>
        <view class="row">
          <text class="row-label">状态</text>
          <text :class="['badge', batch_status_class(batch.status)]">
            {{ batch_status_text(batch.status) }}
          </text>
        </view>
        <view class="row">
          <text class="row-label">创建人</text>
          <text>{{ batch.created_by || "-" }}</text>
        </view>
        <view class="row">
          <text class="row-label">创建时间</text>
          <text>{{ format_datetime(batch.created_at) }}</text>
        </view>
      </view>

      <view class="card">
        <view class="card-title">流转记录（仓储段 + 转运段）</view>
        <view v-for="(item, index) in transfers" :key="index" class="row">
          <text>
            {{ format_datetime(item.created_at) }} ·
            {{ item.operation_type === 'inbound' ? '入库' : '出库' }} ·
            {{ item.location || '-' }}{{ item.vehicle_id ? ' · 车辆 ID ' + item.vehicle_id : '' }}
          </text>
        </view>
        <view v-if="!transfers.length" class="empty">暂无数据</view>
      </view>

      <view class="card">
        <view class="card-title">温湿度曲线</view>
        <line-chart canvas_id="trace-chart" :series="env_data"></line-chart>
        <view v-if="!env_data.length" class="empty">暂无数据</view>
      </view>

      <view class="card">
        <view class="card-title">告警记录</view>
        <view v-for="(item, index) in alarms" :key="index" class="item">
          <view class="row">
            <text class="row-label">{{ alarm_type_text(item.alarm_type) }}</text>
            <text>{{ item.trigger_value }} / {{ item.threshold }} · {{ alarm_status_text(item.status) }}</text>
          </view>
          <view class="row">
            <text class="row-label">触发/确认</text>
            <text>{{ format_datetime(item.triggered_at) }} / {{ item.confirmed_by || "-" }}</text>
          </view>
        </view>
        <view v-if="!alarms.length" class="empty">暂无数据</view>
      </view>

      <view class="card">
        <view class="card-title">质检记录</view>
        <view v-for="(item, index) in quality_checks" :key="index" class="item">
          <view class="row">
            <text class="row-label">{{ quality_result_text(item.result) }}</text>
            <text>{{ item.remark || "-" }}</text>
          </view>
          <view class="row">
            <text class="row-label">质检员 / 时间</text>
            <text>{{ item.inspector || "-" }} · {{ format_datetime(item.created_at) }}</text>
          </view>
        </view>
        <view v-if="!quality_checks.length" class="empty">暂无数据</view>
      </view>

      <view class="card">
        <view class="card-title">采集设备（关联台账）</view>
        <view v-for="(item, index) in equipments" :key="index" class="item">
          <view class="row">
            <text class="row-label">{{ item.code }} · {{ item.name }}</text>
            <text>{{ equipment_type_text(item.device_type) }} · {{ status_text(item.status) }}</text>
          </view>
          <view class="row">
            <text class="row-label">位置 / 库区</text>
            <text>{{ item.location || "-" }} / {{ item.zone || "-" }}</text>
          </view>
        </view>
        <view v-if="!equipments.length" class="empty">该批次暂无关联采集设备</view>
      </view>

      <view class="card">
        <view class="card-title">全链路流转流水线</view>
        <view class="row"><text class="row-label">批次基础</text><text>{{ batch.batch_no || "-" }} · {{ batch.product_name || "-" }} · {{ batch_status_text(batch.status) }}</text></view>
        <view class="row"><text class="row-label">入库冷库</text><text>{{ pipeline.inbound ? (format_datetime(pipeline.inbound.created_at) + ' · ' + (pipeline.inbound.location || '-')) : '暂无入库记录' }}</text></view>
        <view class="row"><text class="row-label">出库记录</text><text>{{ pipeline.outbound ? (format_datetime(pipeline.outbound.created_at) + ' · ' + (pipeline.outbound.location || '-')) : '暂无出库记录' }}</text></view>
        <view class="row"><text class="row-label">分配车辆</text><text>{{ pipeline.vehicle ? (pipeline.vehicle.plate_no + (pipeline.vehicle.carrier ? '（' + pipeline.vehicle.carrier + '）' : '') + ' · ' + (pipeline.vehicle.status || '-')) : '暂未分配车辆' }}</text></view>
        <view class="row"><text class="row-label">运输路线</text><text>{{ route_text }}</text></view>
      </view>
    </block>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { err_toast, toast, status_text } from "@/utils/ui.js";
import {
  alarm_status_text,
  alarm_type_text,
  batch_status_class,
  batch_status_text,
  format_datetime,
  quality_result_text,
} from "@/utils/format.js";
import { role_allows } from "@/utils/menu.js";
import LineChart from "@/components/line-chart/line-chart.vue";

const EQUIPMENT_TYPE = { sensor: "传感器", gateway: "网关", recorder: "记录仪" };

export default {
  components: { LineChart },
  data() {
    const user = get_user() || {};
    return {
      batch_no: "",
      result: null,
      pipeline_data: null,
      can_export: role_allows(user.role, "admin,operator"),
    };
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
    equipments() {
      return (this.result && this.result.equipment) || [];
    },
    pipeline() {
      return this.pipeline_data || {};
    },
    route_text() {
      const routes = this.pipeline.routes || [];
      if (!routes.length) return "暂无运输路线";
      return routes
        .map((r) => {
          const sign =
            r.status === "completed"
              ? " · 已签收（" + (r.signed_by || "-") + "，" + format_datetime(r.signed_at) + "）"
              : " · " + (r.status || "-");
          return r.origin + " → " + r.destination + (r.waypoints ? "（途经：" + r.waypoints + "）" : "") + sign;
        })
        .join("；");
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
    status_text,
    equipment_type_text(value) {
      return EQUIPMENT_TYPE[value] || value || "-";
    },
    async load() {
      if (!this.batch_no) {
        toast("请输入批次编号");
        return;
      }
      try {
        this.result = await api.get("/trace/" + encodeURIComponent(this.batch_no));
      } catch (err) {
        this.result = null;
        err_toast(err, "查询失败");
        return;
      }
      this.pipeline_data = null;
      try {
        this.pipeline_data = await api.get("/trace/" + encodeURIComponent(this.batch_no) + "/pipeline");
      } catch (err) {
        this.pipeline_data = {};
      }
    },
    async export_pdf() {
      if (!this.batch_no) {
        toast("请输入批次编号");
        return;
      }
      try {
        await api.download("/reports/trace/pdf", { batch_no: this.batch_no }, "trace-report.pdf");
        toast("溯源报告已开始下载", "success");
      } catch (err) {
        err_toast(err, "导出失败");
      }
    },
  },
};
</script>

<style scoped>
.mt-btn { margin-top: 12rpx; }
</style>
