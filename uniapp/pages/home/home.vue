<template>
  <view class="container home-container">
    <!-- 顶部渐变用户头，与登录页同色系 -->
    <view class="hero">
      <view class="hero-top">
        <view class="hero-avatar">{{ avatar_text }}</view>
        <view class="hero-info">
          <view class="hero-name">{{ user.nickname || user.username || "-" }}</view>
          <view class="hero-role">{{ role_label(user.role) }}</view>
        </view>
        <button class="hero-logout" size="mini" @click="logout">退出</button>
      </view>
      <view class="hero-ent">{{ enterprise_text }}</view>
    </view>

    <!-- 功能分组宫格：按业务归类，图标 + 名称 -->
    <view v-for="group in groups" :key="group.name" class="group-card">
      <view class="group-title">{{ group.name }}</view>
      <view class="menu-grid">
        <view
          v-for="item in group.items"
          :key="item.key"
          class="menu-item"
          hover-class="menu-item-hover"
          @click="open_menu(item)"
        >
          <view class="menu-icon" :style="{ backgroundColor: item.color }">{{ item.icon }}</view>
          <view class="menu-title">{{ item.title }}</view>
        </view>
      </view>
    </view>
  </view>
</template>

<script>
import { api, clear_session, get_token, get_user, set_session } from "@/utils/request.js";
import { MENU_GROUPS, role_label, visible_menus } from "@/utils/menu.js";

export default {
  data() {
    return { user: {}, menus: [] };
  },
  computed: {
    avatar_text() {
      const name = this.user.nickname || this.user.username || "-";
      return String(name).slice(0, 1).toUpperCase();
    },
    enterprise_text() {
      const u = this.user;
      if (u.enterprise_name) {
        return u.enterprise_name;
      }
      if (u.enterprise_id) {
        return "企业 ID " + u.enterprise_id;
      }
      return "未归属企业（历史存量账号）";
    },
    groups() {
      const self = this;
      return MENU_GROUPS.map(function (name) {
        return {
          name: name,
          items: self.menus.filter(function (item) {
            return item.group === name;
          }),
        };
      }).filter(function (g) {
        return g.items.length > 0;
      });
    },
  },
  onShow() {
    this.user = get_user() || {};
    this.menus = visible_menus(this.user.role);
    this.refresh_profile();
  },
  methods: {
    role_label,
    // 以后端 /api/profile 的最新资料刷新本地会话（企业名、昵称、手机号）
    async refresh_profile() {
      if (!get_token()) {
        return;
      }
      try {
        const data = await api.get("/profile");
        const user = Object.assign({}, this.user, data);
        set_session(get_token(), user);
        this.user = user;
      } catch (err) {
        // 后端异常不阻断菜单展示
      }
    },
    open_menu(item) {
      uni.navigateTo({ url: item.path });
    },
    logout() {
      uni.showModal({
        title: "退出登录",
        content: "确认退出当前账号？",
        success(res) {
          if (res.confirm) {
            api.post("/auth/logout", {}).catch(function () {});
            clear_session();
            uni.reLaunch({ url: "/pages/login/login" });
          }
        },
      });
    },
  },
};
</script>

<style scoped>
.home-container {
  padding-top: 0;
}

.hero {
  background: linear-gradient(135deg, #16568c, #1f6fb2, #3d8fd1);
  border-radius: 0 0 28rpx 28rpx;
  padding: calc(32rpx + env(safe-area-inset-top)) 28rpx 30rpx;
  width: calc(100% + 48rpx);
  max-width: none;
  margin: 0 -24rpx 24rpx;
  color: #ffffff;
}

.hero-top {
  display: flex;
  align-items: center;
  gap: 20rpx;
}

.hero-avatar {
  width: 96rpx;
  height: 96rpx;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.22);
  border: 2rpx solid rgba(255, 255, 255, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 40rpx;
  font-weight: 600;
  flex-shrink: 0;
}

.hero-info {
  flex: 1;
  min-width: 0;
}

.hero-name {
  font-size: 36rpx;
  font-weight: 600;
  color: #ffffff;
}

.hero-role {
  font-size: 24rpx;
  color: rgba(255, 255, 255, 0.82);
  margin-top: 6rpx;
}

.hero-logout {
  background: rgba(255, 255, 255, 0.18);
  color: #ffffff;
  border: 1rpx solid rgba(255, 255, 255, 0.45);
  border-radius: 999rpx;
  font-size: 22rpx;
  padding: 0 24rpx;
  line-height: 56rpx;
  height: 56rpx;
  margin: 0;
}

.hero-ent {
  margin-top: 22rpx;
  padding-top: 18rpx;
  border-top: 1rpx solid rgba(255, 255, 255, 0.2);
  font-size: 23rpx;
  color: rgba(255, 255, 255, 0.88);
}

.group-card {
  background: #ffffff;
  border-radius: 18rpx;
  padding: 24rpx 20rpx 10rpx;
  margin-bottom: 20rpx;
  box-shadow: 0 2rpx 10rpx rgba(18, 38, 63, 0.05);
}

.group-title {
  font-size: 27rpx;
  font-weight: 600;
  color: #2b3445;
  padding-left: 6rpx;
  margin-bottom: 18rpx;
}

.menu-grid {
  display: flex;
  flex-wrap: wrap;
}

.menu-item {
  width: 25%;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 12rpx 4rpx 22rpx;
  box-sizing: border-box;
}

.menu-item-hover {
  background: #f4f8ff;
  border-radius: 12rpx;
}

.menu-icon {
  width: 84rpx;
  height: 84rpx;
  border-radius: 22rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  font-size: 40rpx;
  font-weight: 600;
  box-shadow: 0 4rpx 10rpx rgba(18, 38, 63, 0.12);
}

.menu-title {
  margin-top: 14rpx;
  font-size: 23rpx;
  color: #3c4759;
  text-align: center;
  line-height: 1.35;
}
</style>
