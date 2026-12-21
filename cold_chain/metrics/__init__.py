"""Prometheus 指标埋点包：非侵入式观测能力。

设计定位：
- 只新增指标定义与请求钩子，不改动任何业务接口、数据表与业务规则；
- 通过 init_metrics(app) 注入 before_request/after_request/teardown_request，
  与网关 init_gateway(app) 的注入模式一致；
- fail-open：prometheus_client 缺失或埋点内部异常时降级为 no-op，绝不阻断业务。
"""
