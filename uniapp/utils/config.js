/**
 * 内置服务地址配置（Web 镜像版）。
 *
 * 移动端不再提供「服务器地址输入框」：服务地址在打包配置 android-app/capacitor.config.json
 * 的 appServerUrl 字段中内置，由 android-app/tools/build_web.py 在编译时覆盖本文件生成到
 * uniapp-build/src/utils/config.js，用户无需手动填写。
 * 真机部署时将 appServerUrl 指向电脑局域网 IP 后重新打包即可；本文件默认值随
 * capacitor.config.json 同步（当前部署为 http://192.168.118.150:5000）。
 */
export const BUILTIN_BASE_URL = "http://192.168.118.150:5000";
