"""敏感输出脱敏工具：对外展示时隐藏定位到单机的细节。

适用范围：
1. 操作日志中的来源 IP：保留网段前缀，掩去主机段，兼顾审计可读性与隐私；
2. 通用文本掩码：仅保留首尾少量字符，用于令牌、密钥等短文本的兜底展示。

注意：脱敏只发生在"对外输出"环节；数据库仍保存完整 IP，审计脚本直接读取
数据访问层，不受本模块影响（保证事后追溯能力）。
"""

# IPv4 掩码占位
_IP_MASK = "*.*"


def mask_ip(value):
    """IPv4 保留前两段，其余掩码；IPv6 保留首段；非法值统一掩码。"""
    if value is None or value == "":
        return value
    text = str(value).strip()
    if "." in text:
        parts = text.split(".")
        if len(parts) == 4 and all(part.isdigit() for part in parts):
            return "%s.%s.%s" % (parts[0], parts[1], _IP_MASK)
        return _IP_MASK
    if ":" in text:
        # IPv6 地址段较多，仅保留首段，避免暴露完整地址
        return text.split(":", 1)[0] + ":****"
    return _IP_MASK


def mask_secret(value, keep_head=2, keep_tail=2):
    """短文本掩码：保留首尾字符，中间以星号替代；空值原样返回。"""
    if value is None or value == "":
        return value
    text = str(value)
    if len(text) <= keep_head + keep_tail:
        return "*" * len(text)
    return text[:keep_head] + "****" + text[-keep_tail:]


def mask_log_rows(rows):
    """批量脱敏日志行：仅替换 ip 字段，其他字段保持原样。"""
    masked = []
    for row in rows or []:
        item = dict(row)
        if "ip" in item:
            item["ip"] = mask_ip(item["ip"])
        masked.append(item)
    return masked
