<template>
  <view class="container">
    <view class="card">
      <view class="card-title">批次查询</view>
      <input v-model="filters.batch_no" class="field" placeholder="批次编号（可空）" />
      <picker :range="status_labels" @change="on_status">
        <view class="field">状态：{{ status_labels[status_index] }}</view>
      </picker>
      <button class="btn-primary" @click="load(1)">查询</button>
      <view v-if="can_export" class="actions-row">
        <button size="mini" @click="export_csv">导出报表</button>
        <button size="mini" @click="export_quality_pdf">导出质检报告PDF</button>
      </view>
    </view>

    <view v-if="can_create" class="card">
      <view class="card-title">新建批次</view>
      <input v-model="create.batch_no" class="field" placeholder="批次编号" />
      <input v-model="create.product_name" class="field" placeholder="品名" />
      <button class="btn-primary" @click="create_batch">新建批次</button>
    </view>

    <view class="card">
      <view class="card-title">批次列表（{{ total }}）</view>
      <view v-for="item in list" :key="item.id" class="item">
        <view class="row"><text class="row-label">批次编号</text><text>{{ item.batch_no }}</text></view>
        <view class="row"><text class="row-label">品名</text><text>{{ item.product_name }}</text></view>
        <view class="row"><text class="row-label">状态</text><text :class="['badge', batch_status_class(item.status)]">{{ batch_status_text(item.status) }}</text></view>
        <view class="row"><text class="row-label">创建人</text><text>{{ item.created_by }}</text></view>
        <view class="row"><text class="row-label">创建时间</text><text>{{ fmt(item.created_at) }}</text></view>
        <view class="actions-row">
          <button size="mini" @click="detail(item)">详情</button>
          <button size="mini" @click="go_monitor(item.batch_no)">曲线</button>
          <button v-if="is_operator && item.status === 'new'" size="mini" @click="inbound(item)">入库</button>
          <button v-if="is_operator && item.status === 'in_storage'" size="mini" @click="open_outbound(item)">出库</button>
          <button v-if="can_dispatch && item.status === 'in_transit'" size="mini" @click="sign_off(item)">签收</button>
        </view>
      </view>
      <view v-if="!list.length" class="empty">暂无数据</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
    </view>

    <view v-if="outbound_row" class="card">
      <view class="card-title">出库转运 · {{ outbound_row.batch_no }}</view>
      <button size="mini" @click="close_outbound">关闭出库面板</button>

      <view class="section-title">筛选适合车辆</view>
      <view class="row" @click="use_batch_filter = !use_batch_filter">
        <text class="row-label">按批次生效区间筛选</text>
        <text>{{ use_batch_filter ? "开" : "关" }}</text>
      </view>
      <input v-model="vehicle_filter.temp_lower" class="field" type="number" placeholder="温度下限（可空）" />
      <input v-model="vehicle_filter.temp_upper" class="field" type="number" placeholder="温度上限（可空）" />
      <input v-model="vehicle_filter.humidity_lower" class="field" type="number" placeholder="湿度下限（可空）" />
      <input v-model="vehicle_filter.humidity_upper" class="field" type="number" placeholder="湿度上限（可空）" />
      <button class="btn-primary" @click="load_idle_vehicles">筛选适合车辆</button>
      <view class="tip">{{ vehicle_hint }}</view>

      <view class="section-title">绑定车辆出库</view>
      <picker :range="idle_labels" @change="on_idle_vehicle">
        <view class="field">车辆：{{ idle_labels[idle_index] || "暂无空闲车辆" }}</view>
      </picker>
      <input v-model="outbound_location" class="field" placeholder="出库位置（可空）" />
      <button class="btn-primary" @click="submit_outbound">出库并绑定车辆</button>

      <view class="section-title">出库并调度（同时创建运输路线）</view>
      <input v-model="dispatch.origin" class="field" placeholder="运输起点" />
      <input v-model="dispatch.destination" class="field" placeholder="运输终点" />
      <input v-model="dispatch.waypoints" class="field" placeholder="途经点（可空）" />
      <button class="btn-primary" @click="submit_dispatch">出库并调度</button>

      <view class="section-title">车辆温湿度调节申请</view>
      <view class="tip">调节中的车辆暂不可出库，完成调节后恢复可用。</view>
      <view v-for="row in adjustments" :key="row.id" class="row">
        <text class="row-label">车辆#{{ row.vehicle_id }}</text>
        <text>目标 {{ row.target_temp_lower }}~{{ row.target_temp_upper }}℃ / {{ row.target_humidity_lower }}~{{ row.target_humidity_upper }}% · {{ row.status === "completed" ? "调节完成" : "调节中" }}</text>
        <button v-if="row.status === 'adjusting' && can_dispatch" size="mini" @click="complete_adjust(row)">完成调节</button>
      </view>
      <view v-if="!adjustments.length" class="tip">暂无调节申请</view>
      <picker :range="adjust_labels" @change="on_adjust_vehicle">
        <view class="field">调节车辆：{{ adjust_labels[adjust_index] || "暂无空闲车辆" }}</view>
      </picker>
      <input v-model="adjust_form.temp_lower" class="field" type="number" placeholder="目标温度下限" />
      <input v-model="adjust_form.temp_upper" class="field" type="number" placeholder="目标温度上限" />
      <input v-model="adjust_form.humidity_lower" class="field" type="number" placeholder="目标湿度下限" />
      <input v-model="adjust_form.humidity_upper" class="field" type="number" placeholder="目标湿度上限" />
      <button class="btn-primary" @click="submit_adjust">提交调节申请</button>
    </view>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { batch_status_class, batch_status_text } from "@/utils/format.js";
import { confirm_box, err_toast, toast, prompt_box, status_text } from "@/utils/ui.js";

const STATUS_VALUES = ["", "new", "in_storage", "in_transit"];
const STATUS_LABELS = ["全部", "新建", "在库", "转运中"];

export default {
  data() {
    const user = get_user() || {};
    const role = user.role;
    return {
      keyword: "",
      status_index: 0,
      status_labels: STATUS_LABELS,
      filters: { batch_no: "", status: "" },
      page: 1,
      size: 10,
      total: 0,
      list: [],
      create: { batch_no: "", product_name: "" },
      is_operator: role === "operator" || role === "enterprise_owner",
      can_dispatch: role === "operator" || role === "admin" || role === "enterprise_owner",
      can_export: role === "admin" || role === "operator" || role === "enterprise_admin" || role === "enterprise_owner",
      can_create: role === "operator" || role === "enterprise_owner",
      outbound_row: null,
      use_batch_filter: true,
      vehicle_filter: { temp_lower: "", temp_upper: "", humidity_lower: "", humidity_upper: "" },
      idle_vehicles: [],
      idle_labels: [],
      idle_index: 0,
      vehicle_hint: "仅显示本企业空闲车辆（已排除调节中车辆）；同一车辆同一时间只能绑定一个在运批次。",
      outbound_location: "",
      dispatch: { origin: "", destination: "", waypoints: "" },
      adjustments: [],
      adjust_vehicles: [],
      adjust_labels: [],
      adjust_index: 0,
      adjust_form: { temp_lower: "", temp_upper: "", humidity_lower: "", humidity_upper: "" },
    };
  },
  onShow() {
    this.load(1);
  },
  methods: {
    fmt(value) {
      return value ? String(value).replace("T", " ") : "-";
    },
    batch_status_text,
    batch_status_class,
    status_text,
    on_status(e) {
      this.status_index = Number(e.detail.value);
      this.filters.status = STATUS_VALUES[this.status_index];
    },
    async load(page) {
      this.page = page;
      const q = { page, page_size: this.size };
      if (this.filters.batch_no) q.batch_no = this.filters.batch_no;
      if (this.filters.status) q.status = this.filters.status;
      try {
        const data = await api.get("/batches", q);
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "加载失败");
      }
    },
    async create_batch() {
      const batch_no = String(this.create.batch_no || "").trim();
      const product_name = String(this.create.product_name || "").trim();
      if (!batch_no || !product_name) {
        toast("批次编号与品名必填");
        return;
      }
      try {
        await api.post("/batches", { batch_no, product_name });
        toast("新建成功", "success");
        this.create = { batch_no: "", product_name: "" };
        this.load(1);
      } catch (err) {
        err_toast(err, "新建失败");
      }
    },
    async detail(item) {
      try {
        const data = await api.get("/batches/" + item.id);
        const b = data.batch || {};
        const transfers = (data.transfers || [])
          .map((t) => {
            const type_text = t.operation_type === "inbound" ? "入库" : "出库";
            const extra = t.vehicle_id ? "，车辆 ID " + t.vehicle_id : "";
            return this.fmt(t.created_at) + " · " + type_text + " · " + (t.location || "-") + extra;
          })
          .join("\n");
        uni.showModal({
          title: "批次详情 " + (b.batch_no || item.batch_no),
          content:
            "品名：" + (b.product_name || "-") +
            "\n状态：" + batch_status_text(b.status) +
            "\n创建人：" + (b.created_by || "-") +
            "\n流转记录：\n" + (transfers || "暂无流转记录"),
          showCancel: false,
        });
      } catch (err) {
        err_toast(err, "详情加载失败");
      }
    },
    async inbound(item) {
      const location = await prompt_box("入库登记", "库位（可空）");
      if (location === null) return;
      try {
        await api.post("/batches/" + item.id + "/inbound", { location });
        toast("入库成功", "success");
        this.load(this.page);
      } catch (err) {
        err_toast(err, "入库失败");
      }
    },
    open_outbound(item) {
      this.outbound_row = item;
      this.use_batch_filter = true;
      this.vehicle_filter = { temp_lower: "", temp_upper: "", humidity_lower: "", humidity_upper: "" };
      this.outbound_location = "";
      this.dispatch = { origin: "", destination: "", waypoints: "" };
      this.adjust_form = { temp_lower: "", temp_upper: "", humidity_lower: "", humidity_upper: "" };
      this.load_idle_vehicles();
      this.load_adjust_vehicles();
      this.load_adjustments();
    },
    close_outbound() {
      this.outbound_row = null;
    },
    async load_idle_vehicles() {
      if (!this.outbound_row) return;
      const q = {};
      if (this.use_batch_filter) q.batch_id = this.outbound_row.id;
      ["temp_lower", "temp_upper", "humidity_lower", "humidity_upper"].forEach((k) => {
        if (this.vehicle_filter[k] !== "" && this.vehicle_filter[k] !== null) {
          q[k] = this.vehicle_filter[k];
        }
      });
      try {
        const list = (await api.get("/vehicles/available", q)) || [];
        this.idle_vehicles = list;
        this.idle_labels = list.map((v) => v.plate_no + (v.carrier ? "（" + v.carrier + "）" : ""));
        this.idle_index = 0;
        this.vehicle_hint = list.length
          ? "共筛出 " + list.length + " 辆适合车辆；仅显示本企业空闲车辆（已排除调节中车辆）；手动区间优先于批次生效区间。"
          : "本企业暂无符合条件的空闲车辆，可放宽货物温湿度区间、提前申请调节车辆或新增车辆。";
      } catch (err) {
        this.idle_vehicles = [];
        this.idle_labels = [];
        this.vehicle_hint = (err && err.message) || "空闲车辆加载失败";
      }
    },
    on_idle_vehicle(e) {
      this.idle_index = Number(e.detail.value);
    },
    async submit_outbound() {
      if (!this.outbound_row) return;
      const vehicle = this.idle_vehicles[this.idle_index];
      if (!vehicle) {
        toast("请先筛选并选择空闲车辆");
        return;
      }
      try {
        await api.post("/batches/" + this.outbound_row.id + "/outbound", {
          vehicle_id: vehicle.id,
          location: this.outbound_location,
        });
        toast("出库成功", "success");
        this.close_outbound();
        this.load(this.page);
      } catch (err) {
        err_toast(err, "出库失败");
      }
    },
    async submit_dispatch() {
      if (!this.outbound_row) return;
      const vehicle = this.idle_vehicles[this.idle_index];
      if (!vehicle) {
        toast("请先筛选并选择空闲车辆");
        return;
      }
      const origin = String(this.dispatch.origin || "").trim();
      const destination = String(this.dispatch.destination || "").trim();
      if (!origin || !destination) {
        toast("运输起点与终点必填");
        return;
      }
      try {
        await api.post("/batches/" + this.outbound_row.id + "/dispatch", {
          plate_no: vehicle.plate_no,
          origin,
          destination,
          waypoints: String(this.dispatch.waypoints || "").trim(),
          location: destination,
        });
        toast("出库调度成功", "success");
        this.close_outbound();
        this.load(this.page);
      } catch (err) {
        err_toast(err, "出库调度失败");
      }
    },
    async load_adjust_vehicles() {
      try {
        const list = (await api.get("/vehicles/available")) || [];
        this.adjust_vehicles = list;
        this.adjust_labels = list.map((v) => v.plate_no + (v.carrier ? "（" + v.carrier + "）" : ""));
        this.adjust_index = 0;
      } catch (err) {
        this.adjust_vehicles = [];
        this.adjust_labels = [];
      }
    },
    on_adjust_vehicle(e) {
      this.adjust_index = Number(e.detail.value);
    },
    async load_adjustments() {
      try {
        const data = await api.get("/vehicle-adjustments", { page: 1, page_size: 20 });
        this.adjustments = data.list || [];
      } catch (err) {
        this.adjustments = [];
      }
    },
    async submit_adjust() {
      if (!this.outbound_row) return;
      const vehicle = this.adjust_vehicles[this.adjust_index];
      const f = this.adjust_form;
      if (!vehicle) {
        toast("请选择车辆");
        return;
      }
      if (f.temp_lower === "" || f.temp_upper === "" || f.humidity_lower === "" || f.humidity_upper === "") {
        toast("请填写完整目标温湿度区间");
        return;
      }
      try {
        await api.post("/vehicle-adjustments", {
          vehicle_id: vehicle.id,
          batch_id: this.outbound_row.id,
          target_temp_lower: Number(f.temp_lower),
          target_temp_upper: Number(f.temp_upper),
          target_humidity_lower: Number(f.humidity_lower),
          target_humidity_upper: Number(f.humidity_upper),
        });
        toast("调节申请已提交，调节完成前该车辆不可出库", "success");
        this.adjust_form = { temp_lower: "", temp_upper: "", humidity_lower: "", humidity_upper: "" };
        this.load_adjustments();
        this.load_idle_vehicles();
      } catch (err) {
        err_toast(err, "调节申请提交失败");
      }
    },
    async complete_adjust(row) {
      try {
        await api.post("/vehicle-adjustments/" + row.id + "/complete", {});
        toast("调节完成，车辆可用", "success");
        this.load_adjustments();
        this.load_idle_vehicles();
      } catch (err) {
        err_toast(err, "完成调节失败");
      }
    },
    async sign_off(item) {
      const ok = await confirm_box("签收确认", "确认该批次已签收完成？签收后车辆将恢复空闲。");
      if (!ok) return;
      try {
        await api.post("/batches/" + item.id + "/sign", {});
        toast("签收成功", "success");
        this.load(this.page);
      } catch (err) {
        err_toast(err, "签收失败");
      }
    },
    go_monitor(batch_no) {
      uni.navigateTo({ url: "/pages/monitor/monitor?batch_no=" + encodeURIComponent(batch_no || "") });
    },
    async export_csv() {
      try {
        await api.download("/reports/export", { batch_no: this.filters.batch_no }, "report.csv");
        toast("报表已开始下载", "success");
      } catch (err) {
        err_toast(err, "导出失败");
      }
    },
    export_quality_pdf() {
      uni.showModal({
        title: "导出质检报告 PDF",
        editable: true,
        placeholderText: "请输入批次编号（必填）",
        content: this.filters.batch_no || "",
        success: async (res) => {
          if (!res.confirm) return;
          const no = String(res.content || "").trim();
          if (!no) {
            toast("请输入批次编号");
            return;
          }
          try {
            await api.download("/reports/quality/pdf", { batch_no: no }, "quality-report.pdf");
            toast("质检报告已开始下载", "success");
          } catch (err) {
            err_toast(err, "导出失败");
          }
        },
      });
    },
  },
};
</script>

<style scoped>
.section-title { font-size: 28rpx; font-weight: 600; margin: 20rpx 0 8rpx; color: #16568c; }
</style>
