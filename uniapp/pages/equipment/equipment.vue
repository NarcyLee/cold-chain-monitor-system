<template>
  <view class="container">
    <view v-if="is_admin" class="card">
      <view class="card-title">{{ editing ? "编辑设备" : "新增设备" }}</view>
      <input v-model="form.code" class="field" :disabled="!!editing" placeholder="设备编号" />
      <input v-model="form.name" class="field" placeholder="设备名称" />
      <picker :range="type_labels" @change="on_type"><view class="field">设备类型：{{ type_labels[type_index] }}</view></picker>
      <picker :range="status_labels" @change="on_status"><view class="field">状态：{{ status_labels[status_index] }}</view></picker>
      <input v-model="form.location" class="field" placeholder="安装位置" />
      <input v-model="form.zone" class="field" placeholder="所属库区" />
      <input v-model="form.supplier" class="field" placeholder="供应商" />
      <input v-model="form.calibrate_cycle_days" class="field" type="number" placeholder="校准周期（天，默认 365）" />
      <input v-model="form.current_batch_no" class="field" placeholder="绑定批次（可空）" />
      <input v-model="form.last_calibrated_at" class="field" placeholder="上次校准时间（可空，如 2026-12-01 09:00:00）" />
      <textarea v-model="form.maintenance_record" class="field area" placeholder="维保记录（可空）"></textarea>
      <input v-model="form.remark" class="field" placeholder="备注（可空）" />
      <button class="btn-primary" @click="save">{{ editing ? "保存" : "新增设备" }}</button>
      <button v-if="editing" size="mini" @click="cancel_edit">取消</button>
    </view>

    <view class="card">
      <view class="card-title">设备筛选</view>
      <input v-model="filters.code" class="field" placeholder="设备编号（模糊）" />
      <input v-model="filters.name" class="field" placeholder="设备名称（模糊）" />
      <picker :range="type_filter_labels" @change="on_filter_type"><view class="field">类型：{{ type_filter_labels[type_filter_index] }}</view></picker>
      <picker :range="status_filter_labels" @change="on_filter_status"><view class="field">状态：{{ status_filter_labels[status_filter_index] }}</view></picker>
      <button class="btn-primary" @click="load(1)">查询</button>
    </view>

    <view class="card">
      <view class="card-title">校准到期提醒（默认未来 30 天）</view>
      <input v-model="due_days" class="field" type="number" placeholder="提前天数（默认 30）" />
      <button class="btn-primary" @click="load_due">查询</button>
      <view v-for="(row, i) in due_items" :key="i" class="row">
        <text class="row-label">{{ row.code }} · {{ row.name }}</text>
        <text>{{ fmt(row.due_at) }}{{ row.overdue ? "（已逾期）" : "（即将到期）" }}</text>
      </view>
      <view v-if="!due_items.length" class="empty">暂无到期设备</view>
    </view>

    <view class="card">
      <view class="card-title">采集质量统计</view>
      <picker :range="type_filter_labels" @change="on_quality_type"><view class="field">类型：{{ type_filter_labels[quality_type_index] }}</view></picker>
      <button class="btn-primary" @click="load_quality">统计</button>
      <view v-for="(row, i) in quality_rows" :key="i" class="item">
        <view class="row"><text class="row-label">{{ row.code }} · {{ row.name }}</text><text>样本数 {{ row.sample_count || 0 }}</text></view>
        <view class="row"><text class="row-label">首条 / 末条采集</text><text>{{ fmt(row.first_recorded_at) }} / {{ fmt(row.last_recorded_at) }}</text></view>
      </view>
      <view v-if="!quality_rows.length" class="empty">暂无数据</view>
    </view>

    <view class="card">
      <view class="card-title">设备列表（{{ total }}）</view>
      <view v-for="row in list" :key="row.id" class="item">
        <view class="row"><text class="row-label">{{ row.code }} · {{ row.name }}</text><text :class="['badge', status_badge_class(row.status)]">{{ status_text(row.status) }}</text></view>
        <view class="row"><text class="row-label">类型 / 位置</text><text>{{ type_text(row.device_type) }} / {{ row.location || "-" }} {{ row.zone || "" }}</text></view>
        <view class="row"><text class="row-label">绑定批次</text><text>{{ row.current_batch_no || "-" }}</text></view>
        <view class="actions-row">
          <button v-if="is_admin" size="mini" @click="edit(row)">编辑</button>
          <button v-if="row.current_batch_no" size="mini" @click="go_trace(row.current_batch_no)">溯源</button>
        </view>
      </view>
      <view v-if="!list.length" class="empty">暂无数据</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { err_toast, toast, status_text, format_datetime } from "@/utils/ui.js";

const TYPES = ["sensor", "gateway", "recorder"];
const TYPE_LABELS = ["传感器", "网关", "记录仪"];
const TYPE_FILTER_VALUES = ["", "sensor", "gateway", "recorder"];
const TYPE_FILTER_LABELS = ["全部", "传感器", "网关", "记录仪"];
const STATUSES = ["active", "offline", "fault", "calibrating"];
const STATUS_LABELS = ["在用", "离线", "故障", "校准中"];
const STATUS_FILTER_VALUES = ["", "active", "offline", "fault", "calibrating"];
const STATUS_FILTER_LABELS = ["全部", "在用", "离线", "故障", "校准中"];

export default {
  data() {
    const user = get_user() || {};
    const role = user.role;
    return {
      page: 1,
      size: 10,
      total: 0,
      list: [],
      due_items: [],
      quality_rows: [],
      due_days: "30",
      filters: { code: "", name: "", device_type: "", status: "" },
      type_index: 0,
      type_labels: TYPE_LABELS,
      status_index: 0,
      status_labels: STATUS_LABELS,
      type_filter_index: 0,
      type_filter_labels: TYPE_FILTER_LABELS,
      status_filter_index: 0,
      status_filter_labels: STATUS_FILTER_LABELS,
      quality_type_index: 0,
      is_admin: role === "admin" || role === "enterprise_admin" || role === "enterprise_owner",
      editing: null,
      form: {},
    };
  },
  onShow() {
    this.reset_form();
    this.load(1);
    this.load_due();
    this.load_quality();
  },
  methods: {
    status_text,
    fmt: format_datetime,
    type_text(value) {
      const idx = TYPES.indexOf(value);
      return idx === -1 ? value || "-" : TYPE_LABELS[idx];
    },
    status_badge_class(value) {
      if (value === "active") return "badge-success";
      if (value === "offline") return "badge-warning";
      if (value === "fault") return "badge-danger";
      return "badge-primary";
    },
    reset_form() {
      this.editing = null;
      this.type_index = 0;
      this.status_index = 0;
      this.form = {
        code: "",
        name: "",
        device_type: "sensor",
        status: "active",
        location: "",
        zone: "",
        supplier: "",
        calibrate_cycle_days: "365",
        current_batch_no: "",
        last_calibrated_at: "",
        maintenance_record: "",
        remark: "",
      };
    },
    on_type(e) {
      this.type_index = Number(e.detail.value);
      this.form.device_type = TYPES[this.type_index];
    },
    on_status(e) {
      this.status_index = Number(e.detail.value);
      this.form.status = STATUSES[this.status_index];
    },
    on_filter_type(e) {
      this.type_filter_index = Number(e.detail.value);
      this.filters.device_type = TYPE_FILTER_VALUES[this.type_filter_index];
    },
    on_filter_status(e) {
      this.status_filter_index = Number(e.detail.value);
      this.filters.status = STATUS_FILTER_VALUES[this.status_filter_index];
    },
    on_quality_type(e) {
      this.quality_type_index = Number(e.detail.value);
    },
    async load(page) {
      this.page = page;
      const q = { page, page_size: this.size };
      Object.keys(this.filters).forEach((k) => {
        if (this.filters[k]) q[k] = this.filters[k];
      });
      try {
        const data = await api.get("/equipment", q);
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "设备加载失败");
      }
    },
    async load_due() {
      try {
        const data = await api.get("/equipment/calibration-due", { days_ahead: this.due_days || 30 });
        this.due_items = data.items || [];
      } catch (err) {
        err_toast(err, "校准提醒加载失败");
      }
    },
    async load_quality() {
      const type = TYPE_FILTER_VALUES[this.quality_type_index];
      try {
        const data = await api.get("/equipment/quality", type ? { device_type: type } : {});
        this.quality_rows = data || [];
      } catch (err) {
        err_toast(err, "质量统计加载失败");
      }
    },
    async edit(row) {
      try {
        const detail = (await api.get("/equipment/" + row.id)) || row;
        this.editing = row.id;
        this.form = Object.assign({}, this.form, detail);
        if (TYPE_FILTER_VALUES.indexOf(this.form.device_type) !== -1) {
          this.type_index = Math.max(0, TYPES.indexOf(this.form.device_type));
        }
        this.status_index = Math.max(0, STATUSES.indexOf(this.form.status));
      } catch (err) {
        err_toast(err, "加载详情失败");
      }
    },
    cancel_edit() {
      this.reset_form();
    },
    async save() {
      const f = this.form;
      if (!f.code || !f.name) {
        toast("设备编号与名称必填");
        return;
      }
      const cycle = Number(f.calibrate_cycle_days || 365);
      if (!(cycle > 0)) {
        toast("校准周期须为正整数");
        return;
      }
      const payload = {
        code: String(f.code).trim(),
        name: String(f.name).trim(),
        device_type: f.device_type || "sensor",
        status: f.status || "active",
        location: f.location || "",
        zone: f.zone || "",
        supplier: f.supplier || "",
        calibrate_cycle_days: cycle,
        current_batch_no: f.current_batch_no || "",
        last_calibrated_at: f.last_calibrated_at || "",
        maintenance_record: f.maintenance_record || "",
        remark: f.remark || "",
      };
      try {
        if (this.editing) {
          await api.put("/equipment/" + this.editing, payload);
        } else {
          await api.post("/equipment", payload);
        }
        toast("保存成功", "success");
        this.reset_form();
        this.load(this.page);
      } catch (err) {
        err_toast(err, "保存失败");
      }
    },
    go_trace(batch_no) {
      uni.navigateTo({ url: "/pages/trace/trace?batch_no=" + encodeURIComponent(batch_no) });
    },
  },
};
</script>
