"""DTO 基类：统一从请求字典解析、做类型兜底与字段校验。

分层职责：DTO 位于应用层入口，负责"入参是否合法"；业务规则（阈值关系、
备注强制、状态顺序）仍由业务规则层判定，DTO 不越界。
"""


class BaseDTO:
    """请求 DTO 基类。

    约定：
    1. 子类实现 ``parse(cls, data)``，在内部调用 ``common.validators`` 完成字段校验；
    2. ``from_dict`` 负责把非字典入参（如 None）兜底为空字典，避免下游取值报错；
    3. 校验失败统一抛 ``BusinessError`` 子类（默认 1001 参数校验类），由应用层
       的全局异常处理器转换为统一响应，DTO 不直接拼装响应体。
    """

    @classmethod
    def from_dict(cls, data):
        """从请求体解析 DTO；data 非字典时按空字典处理。"""
        if not isinstance(data, dict):
            data = {}
        return cls.parse(data)

    @classmethod
    def parse(cls, data):
        """子类实现字段解析与校验，返回 DTO 实例。"""
        raise NotImplementedError("DTO 子类必须实现 parse")
