<template>
  <view class="container">
    <view v-if="can_apply" class="card">
      <view class="card-title">提交维保申请</view>
      <view class="tip">操作员可新建工单提交申请（仅填写设备与异常描述）；维保结果与审核状态由管理员审核填写。</view>
      <picker :range="equipment_names" @change="on_equipment"><view class="field">设备：{{ equipment_names[eq_index] || "请选择" }}</view></picker>
      <input v-model="form.issue" class="field" placeholder="设备异常描述" />
      <button class="btn-primary" @click="submit_apply">提交申请</button>
      <button v-if="is_admin" size="mini" class="mt-btn" @click="notify">推送校准到期提醒</button>
    </view>

    <view v-if="is_admin && reviewing" class="card">
      <view class="card-title">审核工单 #{{ reviewing.id }}</view>
      <view class="row"><text class="row-label">设备</text><text>{{ equipment_text(reviewing.equipment_id) }}</text></view>
      <view class="row"><text class="row-label">异常描述</text><text>{{ reviewing.issue }}</text></view>
      <picker :range="review_labels" @change="on_review_status"><view class="field">审核结果：{{ review_labels[review_index] }}</view></picker>
      <view v-if="review_values[review_index] === 'completed'">
        <input v-model="review.maintainer" class="field" placeholder="维保人" />
        <input v-model="review.maintenance_at" class="field" placeholder="维保时间（如 2026-12-29 10:00:00）" />
        <input v-model="review.next_calibration_at" class="field" placeholder="下次校准时间（如 2027-06-29 10:00:00）" />
        <picker :range="result_labels" @change="on_result"><view class="field">维保结果：{{ result_labels[result_index] }}</view></picker>
        <textarea v-model="review.content" class="field area" placeholder="维保内容"></textarea>
      </view>
      <textarea v-model="review.review_comment" class="field area" placeholder="审核意见（驳回时必填）"></textarea>
      <button class="btn-primary" @click="submit_review">提交审核</button>
      <button size="mini" @click="cancel_review">取消</button>
    </view>

    <view class="card">
      <view class="card-title">工单筛选</view>
      <picker :range="filter_equipment_names" @change="on_filter_equipment"><view class="field">设备：{{ filter_equipment_names[filter_eq_index] }}</view></picker>
      <picker :range="status_filter_labels" @change="on_filter_status"><view class="field">审核状态：{{ status_filter_labels[status_filter_index] }}</view></picker>
      <picker :range="result_filter_labels" @change="on_filter_result"><view class="field">维保结果：{{ result_filter_labels[result_filter_index] }}</view></picker>
      <input v-model="filters.maintainer" class="field" placeholder="维保人（可空）" />
      <input v-model="filters.applicant" class="field" placeholder="申请人（可空）" />
      <button class="btn-primary" @click="load(1)">查询</button>
    </view>

    <view class="card">
      <view class="card-title">维保工单列表（{{ total }}）</view>
      <view v-for="row in list" :key="row.id" class="item">
        <view class="row"><text class="row-label">设备</text><text>{{ equipment_text(row.equipment_id) }}</text></view>
        <view class="row"><text class="row-label">异常描述</text><text>{{ row.issue }}</text></view>
        <view class="row"><text class="row-label">申请人</text><text>{{ row.applicant || "-" }}</text></view>
        <view class="row"><text class="row-label">审核状态</text><text :class="['badge', review_badge_class(row.review_status)]">{{ review_text(row.review_status) }}</text></view>
        <view class="row"><text class="row-label">维保时间</text><text>{{ fmt(row.maintenance_at) }}</text></view>
        <view class="row"><text class="row-label">维保人</text><text>{{ row.maintainer || "-" }}</text></view>
        <view class="row"><text class="row-label">维保内容</text><text>{{ row.content || "-" }}</text></view>
        <view class="row"><text class="row-label">维保结果</text><text>{{ row.result ? status_text(row.result) : "-" }}</text></view>
        <view class="row"><text class="row-label">下次校准</text><text>{{ fmt(row.next_calibration_at) }}</text></view>
        <view class="row"><text class="row-label">审核人</text><text>{{ row.reviewer || "-" }}</text></view>
        <view class="row"><text class="row-label">审核意见</text><text>{{ row.review_comment || "-" }}</text></view>
        <view v-if="is_admin && row.review_status === 'pending'" class="actions-row">
          <button size="mini" @click="start_review(row)">审核</button>
        </view>
      </view>
      <view v-if="!list.length" class="empty">暂无工单</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { err_toast, toast, status_text, format_datetime } from "@/utils/ui.js";

const RESULTS = ["pass", "fail"];
const RESULT_LABELS = ["合格", "不合格"];
const REVIEW_VALUES = ["completed", "rejected"];
const REVIEW_LABELS = ["通过并办结", "驳回"];
const REVIEW_TEXT = { pending: "待审核", completed: "已办结", rejected: "驳回" };
const STATUS_FILTER_VALUES = ["", "pending", "completed", "rejected"];
const STATUS_FILTER_LABELS = ["全部", "待审核", "已办结", "驳回"];
const RESULT_FILTER_VALUES = ["", "pass", "fail"];
const RESULT_FILTER_LABELS = ["全部", "合格", "不合格"];

export default {
  data() {
    const user = get_user() || {};
    const role = user.role;
    const is_admin = role === "admin" || role === "enterprise_admin" || role === "enterprise_owner";
    return {
      page: 1,
      size: 10,
      total: 0,
      list: [],
      equipments: [],
      equipment_names: [],
      eq_index: 0,
      filter_equipment_names: ["全部设备"],
      filter_eq_index: 0,
      results: RESULTS,
      result_labels: RESULT_LABELS,
      result_index: 0,
      review_values: REVIEW_VALUES,
      review_labels: REVIEW_LABELS,
      review_index: 0,
      status_filter_values: STATUS_FILTER_VALUES,
      status_filter_labels: STATUS_FILTER_LABELS,
      status_filter_index: 0,
      result_filter_values: RESULT_FILTER_VALUES,
      result_filter_labels: RESULT_FILTER_LABELS,
      result_filter_index: 0,
      is_admin,
      can_apply: role === "operator" || is_admin,
      reviewing: null,
      form: { equipment_id: "", issue: "" },
      filters: { equipment_id: "", review_status: "", result: "", maintainer: "", applicant: "" },
      review: {},
    };
  },
  onShow() {
    this.load(1);
    this.load_equipments();
  },
  methods: {
    status_text,
    fmt: format_datetime,
    review_text(value) {
      return REVIEW_TEXT[value] || value || "-";
    },
    review_badge_class(value) {
      if (value === "completed") return "badge-success";
      if (value === "rejected") return "badge-danger";
      return "badge-warning";
    },
    equipment_text(id) {
      const hit = this.equipments.filter((e) => String(e.id) === String(id))[0];
      if (hit) return hit.code + " · " + hit.name;
      return "设备#" + id;
    },
    reset_form() {
      this.form = { equipment_id: "", issue: "" };
      this.eq_index = 0;
    },
    reset_review() {
      this.reviewing = null;
      this.review_index = 0;
      this.result_index = 0;
      this.review = {
        maintainer: "",
        maintenance_at: "",
        next_calibration_at: "",
        result: "pass",
        content: "",
        review_comment: "",
      };
    },
    on_equipment(e) {
      this.eq_index = Number(e.detail.value);
      this.form.equipment_id = this.equipments[this.eq_index] ? this.equipments[this.eq_index].id : "";
    },
    on_filter_equipment(e) {
      this.filter_eq_index = Number(e.detail.value);
      const hit = this.equipments[this.filter_eq_index - 1];
      this.filters.equipment_id = hit ? hit.id : "";
    },
    on_filter_status(e) {
      this.status_filter_index = Number(e.detail.value);
      this.filters.review_status = STATUS_FILTER_VALUES[this.status_filter_index];
    },
    on_filter_result(e) {
      this.result_filter_index = Number(e.detail.value);
      this.filters.result = RESULT_FILTER_VALUES[this.result_filter_index];
    },
    on_result(e) {
      this.result_index = Number(e.detail.value);
      this.review.result = RESULTS[this.result_index];
    },
    on_review_status(e) {
      this.review_index = Number(e.detail.value);
    },
    async load_equipments() {
      try {
        const data = await api.get("/equipment", { page: 1, page_size: 100 });
        this.equipments = data.list || [];
        this.equipment_names = this.equipments.map((e) => e.code + " · " + e.name);
        this.filter_equipment_names = ["全部设备"].concat(this.equipment_names);
      } catch (err) {
        this.equipments = [];
      }
    },
    async load(page) {
      this.page = page;
      const q = { page, page_size: this.size };
      Object.keys(this.filters).forEach((k) => {
        if (this.filters[k] !== "" && this.filters[k] !== null && this.filters[k] !== undefined) {
          q[k] = this.filters[k];
        }
      });
      try {
        const data = await api.get("/maintenance/orders", q);
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "工单加载失败");
      }
    },
    async submit_apply() {
      const payload = {
        equipment_id: Number(this.form.equipment_id),
        issue: String(this.form.issue || "").trim(),
      };
      if (!payload.equipment_id || !payload.issue) {
        toast("请选择设备并填写异常描述");
        return;
      }
      try {
        await api.post("/maintenance/orders", payload);
        toast("维保申请已提交", "success");
        this.form.issue = "";
        this.load(1);
      } catch (err) {
        err_toast(err, "提交失败");
      }
    },
    start_review(row) {
      this.reset_review();
      this.reviewing = row;
    },
    cancel_review() {
      this.reset_review();
    },
    async submit_review() {
      if (!this.reviewing) return;
      const status = REVIEW_VALUES[this.review_index];
      const payload = {
        review_status: status,
        review_comment: String(this.review.review_comment || "").trim() || null,
      };
      if (status === "completed") {
        payload.maintainer = String(this.review.maintainer || "").trim();
        payload.maintenance_at = String(this.review.maintenance_at || "").trim();
        payload.next_calibration_at = String(this.review.next_calibration_at || "").trim();
        payload.result = this.review.result;
        payload.content = String(this.review.content || "").trim();
        if (!payload.maintainer || !payload.maintenance_at || !payload.next_calibration_at || !payload.content) {
          toast("办结须填写维保人、维保时间、下次校准时间与维保内容");
          return;
        }
      } else if (!payload.review_comment) {
        toast("驳回时必须填写审核意见");
        return;
      }
      try {
        await api.put("/maintenance/orders/" + this.reviewing.id, payload);
        toast(status === "completed" ? "已办结并回写设备校准信息" : "已驳回申请", "success");
        this.reset_review();
        this.load(this.page);
      } catch (err) {
        err_toast(err, "审核失败");
      }
    },
    async notify() {
      try {
        const data = await api.post("/maintenance/calibration-notify", {});
        toast("已推送 " + (data.pushed || 0) + " 条校准到期提醒", "success");
      } catch (err) {
        err_toast(err, "推送失败");
      }
    },
  },
};
</script>

<style scoped>
.mt-btn { margin-top: 12rpx; }
</style>
