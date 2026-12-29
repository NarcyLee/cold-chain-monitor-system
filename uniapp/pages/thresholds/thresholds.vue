<template>
  <view class="container">
    <view class="tabs">
      <view :class="['tab', tab === 'templates' ? 'tab-active' : '']" @click="switch_tab('templates')">品类阈值模板</view>
      <view :class="['tab', tab === 'batch' ? 'tab-active' : '']" @click="switch_tab('batch')">批次生效阈值</view>
    </view>

    <view v-if="tab === 'templates'">
      <view class="card">
        <view class="card-title">{{ editing ? "编辑模板" : "新增模板" }}</view>
        <input v-model="form.category" class="field" :disabled="!!editing" placeholder="品类" />
        <input v-model="form.alarm_upper" class="field" type="number" placeholder="温度上限" />
        <input v-model="form.hysteresis_lower" class="field" type="number" placeholder="温度滞环下限" />
        <input v-model="form.humidity_upper" class="field" type="number" placeholder="湿度上限" />
        <input v-model="form.humidity_lower" class="field" type="number" placeholder="湿度滞环下限" />
        <input v-model="form.remark" class="field" placeholder="备注（可空）" />
        <button class="btn-primary" @click="save">{{ editing ? "保存" : "新增" }}</button>
        <button v-if="editing" size="mini" @click="cancel_edit">取消</button>
      </view>
      <view class="card">
        <view class="card-title">模板列表（{{ total }}）</view>
        <view v-for="row in list" :key="row.id" class="item">
          <view class="row"><text class="row-label">品类</text><text>{{ row.category }}</text></view>
          <view class="row"><text class="row-label">温度上限 / 滞环</text><text>{{ row.alarm_upper }} / {{ row.hysteresis_lower }}</text></view>
          <view class="row"><text class="row-label">湿度上限 / 滞环</text><text>{{ row.humidity_upper }} / {{ row.humidity_lower }}</text></view>
          <view class="row"><text class="row-label">备注</text><text>{{ row.remark || "-" }}</text></view>
          <view class="actions-row"><button size="mini" @click="edit(row)">编辑</button></view>
        </view>
        <view v-if="!list.length" class="empty">暂无模板</view>
        <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
      </view>
    </view>

    <view v-else>
      <view class="card">
        <view class="card-title">批次生效阈值（三级优先级解析）</view>
        <input v-model="batch_no" class="field" placeholder="输入批次编号" />
        <button class="btn-primary" @click="load_batch">查询</button>
        <view v-if="profile" class="item">
          <view class="row"><text class="row-label">温度上限</text><text>{{ profile.temp_upper }}（{{ source_text(profile, 'temp_upper') }}）</text></view>
          <view class="row"><text class="row-label">温度滞环</text><text>{{ profile.temp_lower }}（{{ source_text(profile, 'temp_lower') }}）</text></view>
          <view class="row"><text class="row-label">湿度上限</text><text>{{ profile.humidity_upper }}（{{ source_text(profile, 'humidity_upper') }}）</text></view>
          <view class="row"><text class="row-label">湿度滞环</text><text>{{ profile.humidity_lower }}（{{ source_text(profile, 'humidity_lower') }}）</text></view>
        </view>
        <view v-if="!profile" class="empty">输入批次编号后显示三级解析结果及各字段来源</view>
      </view>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import { err_toast, toast } from "@/utils/ui.js";

const SOURCE_TEXT = { batch_override: "批次覆盖", template: "品类模板", archive: "档案兜底" };

export default {
  data() {
    return {
      tab: "templates",
      page: 1,
      size: 10,
      total: 0,
      list: [],
      editing: null,
      form: {},
      batch_no: "",
      profile: null,
    };
  },
  onShow() {
    this.reset_form();
    this.load(1);
  },
  methods: {
    source_text(profile, field) {
      const sources = profile.threshold_source || {};
      return SOURCE_TEXT[sources[field]] || sources[field] || "-";
    },
    reset_form() {
      this.editing = null;
      this.form = {
        category: "",
        alarm_upper: "",
        hysteresis_lower: "",
        humidity_upper: "",
        humidity_lower: "",
        remark: "",
      };
    },
    switch_tab(name) {
      this.tab = name;
    },
    async load(page) {
      this.page = page;
      try {
        const data = await api.get("/threshold-templates", { page, page_size: this.size });
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "模板加载失败");
      }
    },
    edit(row) {
      this.editing = row.id;
      this.form = Object.assign({}, this.form, row);
    },
    cancel_edit() {
      this.reset_form();
    },
    async save() {
      const f = this.form;
      const hi = Number(f.alarm_upper);
      const lo = Number(f.hysteresis_lower);
      const hhi = Number(f.humidity_upper);
      const hlo = Number(f.humidity_lower);
      if ([hi, lo, hhi, hlo].some((n) => isNaN(n))) {
        toast("温度、湿度阈值均为必填数值");
        return;
      }
      if (!(hi > lo) || !(hhi > hlo)) {
        toast("上限须大于滞环下限");
        return;
      }
      const payload = {
        alarm_upper: hi,
        hysteresis_lower: lo,
        humidity_upper: hhi,
        humidity_lower: hlo,
        remark: f.remark || "",
      };
      if (!this.editing) {
        if (!String(f.category || "").trim()) {
          toast("品类必填");
          return;
        }
        payload.category = String(f.category).trim();
      }
      try {
        if (this.editing) {
          await api.put("/threshold-templates/" + this.editing, payload);
        } else {
          await api.post("/threshold-templates", payload);
        }
        toast("保存成功", "success");
        this.reset_form();
        this.load(this.page);
      } catch (err) {
        err_toast(err, "保存失败");
      }
    },
    async load_batch() {
      if (!this.batch_no) {
        toast("请输入批次编号");
        return;
      }
      try {
        this.profile = await api.get("/batches/" + encodeURIComponent(this.batch_no) + "/thresholds");
      } catch (err) {
        this.profile = null;
        err_toast(err, "查询失败");
      }
    },
  },
};
</script>
