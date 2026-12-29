<template>
  <view class="container">
    <view class="tabs">
      <view :class="['tab', tab === 'dict' ? 'tab-active' : '']" @click="switch_tab('dict')">数据字典</view>
      <view :class="['tab', tab === 'config' ? 'tab-active' : '']" @click="switch_tab('config')">系统参数</view>
    </view>

    <view class="card">
      <view class="card-title">{{ tab === "dict" ? "新增字典条目" : "新增参数" }}</view>
      <template v-if="tab === 'dict'">
        <input v-model="form.dict_type" class="field" placeholder="字典类型" />
        <input v-model="form.code" class="field" placeholder="编码" />
        <input v-model="form.label" class="field" placeholder="名称" />
      </template>
      <template v-else>
        <input v-model="form.config_key" class="field" placeholder="参数键" />
        <input v-model="form.config_value" class="field" placeholder="参数值" />
        <input v-model="form.config_group" class="field" placeholder="参数分组" />
      </template>
      <input v-model="form.description" class="field" placeholder="说明（可空）" />
      <button class="btn-primary" @click="save">保存</button>
    </view>

    <view class="card">
      <view class="card-title">查询</view>
      <template v-if="tab === 'dict'">
        <input v-model="dict_query.dict_type" class="field" placeholder="字典类型（可空）" />
        <input v-model="dict_query.keyword" class="field" placeholder="关键字（可空）" />
      </template>
      <template v-else>
        <input v-model="config_query.config_group" class="field" placeholder="参数分组（可空）" />
        <input v-model="config_query.keyword" class="field" placeholder="关键字（可空）" />
      </template>
      <button class="btn-primary" @click="load(1)">查询</button>
    </view>

    <view class="card">
      <view class="card-title">{{ tab === "dict" ? "字典项" : "参数" }}列表（{{ total }}）</view>
      <view v-for="row in list" :key="row.id" class="item">
        <template v-if="tab === 'dict'">
          <view class="row"><text class="row-label">{{ row.dict_type }} / {{ row.code }}</text><text>{{ row.label }}</text></view>
          <view class="row"><text class="row-label">排序 / 状态</text><text>{{ row.sort_order }} / {{ row.enabled === 1 ? "启用" : "停用" }}</text></view>
        </template>
        <template v-else>
          <view class="row"><text class="row-label">{{ row.config_key }}</text><text>{{ row.config_value }}</text></view>
          <view class="row"><text class="row-label">分组 / 类型</text><text>{{ row.config_group || "-" }} / {{ row.value_type || "-" }}</text></view>
          <view class="row"><text class="row-label">状态</text><text>{{ row.enabled === 1 ? "启用" : "停用" }}</text></view>
        </template>
        <view class="row"><text class="row-label">说明</text><text>{{ row.description || "-" }}</text></view>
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
      tab: "dict",
      page: 1,
      size: 10,
      total: 0,
      list: [],
      form: {},
      dict_query: { dict_type: "", keyword: "" },
      config_query: { config_group: "", keyword: "" },
    };
  },
  onShow() {
    this.reset_form();
    this.load(1);
  },
  methods: {
    base_path() {
      return this.tab === "dict" ? "/data-dicts" : "/system-configs";
    },
    reset_form() {
      this.form = {
        dict_type: "",
        code: "",
        label: "",
        config_key: "",
        config_value: "",
        config_group: "",
        description: "",
      };
    },
    switch_tab(name) {
      this.tab = name;
      this.reset_form();
      this.load(1);
    },
    async load(page) {
      this.page = page;
      const q = { page, page_size: this.size };
      const src = this.tab === "dict" ? this.dict_query : this.config_query;
      Object.keys(src).forEach((k) => {
        if (src[k]) q[k] = src[k];
      });
      try {
        const data = await api.get(this.base_path(), q);
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "列表加载失败");
      }
    },
    async save() {
      const f = this.form;
      const payload = { description: f.description || "" };
      if (this.tab === "dict") {
        if (!f.dict_type || !f.code || !f.label) {
          toast("请填写类型/编码/名称");
          return;
        }
        Object.assign(payload, {
          dict_type: String(f.dict_type).trim(),
          code: String(f.code).trim(),
          label: String(f.label).trim(),
        });
      } else {
        if (!f.config_key || !f.config_value) {
          toast("请填写参数键与值");
          return;
        }
        Object.assign(payload, {
          config_key: String(f.config_key).trim(),
          config_value: String(f.config_value).trim(),
          config_group: String(f.config_group || "").trim(),
        });
      }
      try {
        await api.post(this.base_path(), payload);
        toast("新增成功", "success");
        this.reset_form();
        this.load(1);
      } catch (err) {
        err_toast(err, "新增失败");
      }
    },
  },
};
</script>
