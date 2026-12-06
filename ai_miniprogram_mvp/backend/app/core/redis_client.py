"""共享的异步 Redis 客户端（用于会话上下文、分布式锁、限流等）.

PREVIEW_MODE=true 时，底层会替换为进程内内存实现（见 app/core/fake_redis.py），
不需要真实 Redis 服务即可运行；替换通过下面的 `get_redis()` 依赖注入和模块级
`redis_client` 变量完成，`credit_service.py` / `api/skills.py` 等调用方代码
完全不用修改，仍然按 `redis.lock(...)` / `await lock.acquire()` 的方式使用。

PREVIEW_MODE 为 false（默认）或未设置时，行为与原来完全一致：仍然通过
`redis.asyncio` 连接 settings.redis_url 指向的真实 Redis，不受本次改动影响。
"""
from typing import Union

import redis.asyncio as redis

from app.core.config import settings
from app.core.fake_redis import FakeRedis

RedisLike = Union[redis.Redis, FakeRedis]

if settings.preview_mode:
    # 预览模式：无需真实 Redis，使用进程内内存锁/缓存模拟 SETNX + Lock 行为。
    redis_client: RedisLike = FakeRedis()
else:
    redis_client = redis.from_url(settings.redis_url, decode_responses=True, encoding="utf-8")


async def get_redis() -> RedisLike:
    """FastAPI 依赖：返回全局共享的 Redis 客户端（预览模式下为内存模拟实现）."""
    return redis_client
