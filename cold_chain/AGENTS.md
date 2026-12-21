# cold_chain/AGENTS.md
> 总规范请参考项目根目录 AGENTS.md，本文件仅补充后端目录专属约束，根文件规则全部继承生效。

## 本目录特有约束
1. 本目录存放Flask后端源码：model、service、dto、route、common公共模块。
2. 禁止在此目录存放文档、UniApp前端代码；仿真脚本统一放在本目录 `simulator/` 下（cold_chain/simulator/），不散落到其他地方。
3. 新增模块遵循 DB→model→service→dto→bp分层，禁止跨层调用；所有SQL必须参数化。
4. 虚拟环境使用 cold_chain/venv，执行脚本、pytest均使用该环境Python解释器。
5. 错误码统一引用 common/exception.py，不在子模块硬编码HTTP状态码。
