<template>
  <view class="container">
    <view class="tabs">
      <view :class="['tab', tab === 'cold' ? 'tab-active' : '']" @click="switch_tab('cold')">冷库档案</view>
      <view :class="['tab', tab === 'vehicle' ? 'tab-active' : '']" @click="switch_tab('vehicle')">冷链车辆档案</view>
    </view>

    <view class="card">
      <view class="card-title">{{ editing ? "编辑" : "新增" }}{{ tab === "cold" ? "冷库" : "车辆" }}</view>
      <template v-if="tab === 'cold'">
        <input v-model="form.code" class="field" :disabled="!!editing" placeholder="编号" />
        <input v-model="form.name" class="field" placeholder="名称" />
        <input v-model="form.category" class="field" placeholder="品类" />
        <input v-model="form.alarm_upper" class="field" type="number" placeholder="温度上限" />
        <input v-model="form.hysteresis_lower" class="field" type="number" placeholder="温度滞环下限" />
        <input v-model="form.humidity_upper" class="field" type="number" placeholder="湿度上限" />
        <input v-model="form.humidity_lower" class="field" type="number" placeholder="湿度滞环下限" />
        <input v-model="form.remark" class="field" placeholder="备注（可空）" />
      </template>
      <template v-else>
        <input v-model="form.plate_no" class="field" :disabled="!!editing" placeholder="车牌号" />
        <input v-model="form.carrier" class="field" placeholder="承运商" />
        <input v-model="form.vehicle_type" class="field" placeholder="车型" />
        <input v-model="form.alarm_upper" class="field" type="number" placeholder="温度上限" />
        <input v-model="form.hysteresis_lower" class="field" type="number" placeholder="温度滞环下限" />
        <input v-model="form.humidity_upper" class="field" type="number" placeholder="湿度上限" />
        <input v-model="form.humidity_lower" class="field" type="number" placeholder="湿度滞环下限" />
        <input v-model="form.remark" class="field" placeholder="备注（可空）" />
      </template>
      <button class="btn-primary" @click="save">{{ editing ? "保存" : "新增" }}</button>
      <button v-if="editing" size="mini" @click="cancel_edit">取消</button>
    </view>

    <view class="card">
      <view class="card-title">{{ tab === "cold" ? "冷库档案列表" : "车辆档案列表" }}（{{ total }}）</view>
      <view v-for="row in list" :key="row.id" class="item">
        <template v-if="tab === 'cold'">
          <view class="row"><text class="row-label">编号 / 名称</text><text>{{ row.code }} / {{ row.name }}</text></view>
          <view class="row"><text class="row-label">品类</text><text>{{ row.category || "-" }}</text></view>
          <view class="row"><text class="row-label">温度阈值</text><text>{{ row.alarm_upper }} / {{ row.hysteresis_lower }}</text></view>
          <view class="row"><text class="row-label">湿度阈值</text><text>{{ row.humidity_upper }} / {{ row.humidity_lower }}</text></view>
          <view class="row"><text class="row-label">备注</text><text>{{ row.remark || "-" }}</text></view>
        </template>
        <template v-else>
          <view class="row"><text class="row-label">车牌 / 承运商</text><text>{{ row.plate_no }} / {{ row.carrier || "-" }}</text></view>
          <view class="row"><text class="row-label">车型</text><text>{{ row.vehicle_type || "-" }}</text></view>
          <view class="row"><text class="row-label">温度阈值</text><text>{{ row.alarm_upper }} / {{ row.hysteresis_lower }}</text></view>
          <view class="row"><text class="row-label">湿度阈值</text><text>{{ row.humidity_upper }} / {{ row.humidity_lower }}</text></view>
          <view class="row"><text class="row-label">状态</text><text>{{ row.status === 1 || row.status === "active" ? "在用" : (row.status === 0 ? "停用" : (row.status || "-")) }}</text></view>
        </template>
        <view class="actions-row"><button size="mini" @click="edit(row)">编辑</button></view>
      </view>
      <view v-if="!list.length" class="empty">暂无数据</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import { err_toast, toast } from "@/utils/ui.js";

export default {
  data() {
    return {
      tab: "cold",
      page: 1,
      size: 10,
      total: 0,
      list: [],
      editing: null,
      form: {},
    };
  },
  onShow() {
    this.reset_form();
    this.load(1);
  },
  methods: {
    base_path() {
      return this.tab === "cold" ? "/cold-storages" : "/vehicles";
    },
    reset_form() {
      this.editing = null;
      this.form = {
        code: "",
        name: "",
        category: "",
        vehicle_type: "",
        plate_no: "",
        carrier: "",
        alarm_upper: "",
        hysteresis_lower: "",
        humidity_upper: "",
        humidity_lower: "",
        remark: "",
      };
    },
    switch_tab(name) {
      this.tab = name;
      this.reset_form();
      this.load(1);
    },
    async load(page) {
      this.page = page;
      try {
        const data = await api.get(this.base_path(), { page, page_size: this.size });
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "档案加载失败");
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
      if (this.tab === "cold") {
        if (!f.code || !f.name) {
          toast("冷库编号与名称必填");
          return;
        }
        payload.code = f.code;
        payload.name = f.name;
        payload.category = f.category || "";
      } else {
        if (!f.plate_no) {
          toast("车牌号必填");
          return;
        }
        payload.plate_no = f.plate_no;
        payload.carrier = f.carrier || "";
        payload.vehicle_type = f.vehicle_type || "";
      }
      try {
        if (this.editing) {
          await api.put(this.base_path() + "/" + this.editing, payload);
        } else {
          await api.post(this.base_path(), payload);
        }
        toast("保存成功", "success");
        this.reset_form();
        this.load(this.page);
      } catch (err) {
        err_toast(err, "保存失败");
      }
    },
  },
};
</script>
