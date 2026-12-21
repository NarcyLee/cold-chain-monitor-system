"""敏感输出脱敏工具单元测试：IPv4/IPv6 掩码、短文本掩码与日志行批量脱敏。"""

from common.masking import mask_ip, mask_log_rows, mask_secret


def test_mask_ipv4_keeps_network_segment():
    """IPv4 保留前两段，主机段掩码。"""
    assert mask_ip("192.168.1.10") == "192.168.*.*"


def test_mask_ipv4_all_private_ranges():
    """不同网段均按同一规则脱敏。"""
    assert mask_ip("10.0.0.5") == "10.0.*.*"
    assert mask_ip("172.16.31.8") == "172.16.*.*"


def test_mask_ipv6_keeps_first_segment():
    """IPv6 仅保留首段。"""
    assert mask_ip("2001:db8::1") == "2001:****"


def test_mask_ip_empty_and_invalid():
    """空值原样返回，非法格式统一掩码。"""
    assert mask_ip(None) is None
    assert mask_ip("") == ""
    assert mask_ip("not-an-ip") == "*.*"


def test_mask_secret_keeps_head_and_tail():
    """短文本保留首尾字符。"""
    assert mask_secret("abcdef") == "ab****ef"


def test_mask_secret_short_value_fully_masked():
    """长度不足时全部掩码，避免泄露完整值。"""
    assert mask_secret("abc", keep_head=2, keep_tail=2) == "***"


def test_mask_log_rows_only_changes_ip():
    """批量脱敏仅替换 ip 字段，其余字段与顺序不变。"""
    rows = [
        {"id": 1, "operator": "admin", "ip": "192.168.1.5"},
        {"id": 2, "operator": "op", "ip": None},
    ]
    masked = mask_log_rows(rows)
    assert masked[0]["ip"] == "192.168.*.*"
    assert masked[0]["operator"] == "admin"
    assert masked[1]["ip"] is None
    # 不修改原始行，避免影响调用方数据
    assert rows[0]["ip"] == "192.168.1.5"


def test_mask_log_rows_handles_none():
    """空列表直接返回空列表。"""
    assert mask_log_rows(None) == []
