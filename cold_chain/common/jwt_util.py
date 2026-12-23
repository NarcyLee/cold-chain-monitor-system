"""token 签发与校验：有效期从配置读取（默认 2 小时），密钥不硬编码。"""

from datetime import datetime, timedelta

import jwt

from config.config import get_security_config

# 进程内失效 token 集合；退出登录即撤销，进程重启后记录清空
_revoked_tokens = set()


def generate_token(user):
    """签发 token，有效期取配置项 token_expire_hours。"""
    security = get_security_config()
    payload = {
        "user_id": user.get("id"),
        "username": user.get("username"),
        "role": user.get("role"),
        "enterprise_id": user.get("enterprise_id"),
        "exp": datetime.utcnow() + timedelta(hours=security["token_expire_hours"]),
    }
    return jwt.encode(payload, security["token_secret"], algorithm="HS256")


def verify_token(token):
    """校验 token，已撤销或已过期返回 None。"""
    if not token or token in _revoked_tokens:
        return None
    security = get_security_config()
    try:
        return jwt.decode(token, security["token_secret"], algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def revoke_token(token):
    """将 token 加入失效列表，退出登录时调用。"""
    if token:
        _revoked_tokens.add(token)
    return True


def extract_token(header):
    """从 Authorization: Bearer <token> 中取出 token。"""
    if not header or not header.startswith("Bearer "):
        return None
    return header.split(" ", 1)[1]
