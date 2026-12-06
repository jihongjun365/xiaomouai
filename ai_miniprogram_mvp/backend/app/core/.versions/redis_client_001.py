"""共享的异步 Redis 客户端（用于会话上下文、分布式锁、限流等）."""
import redis.asyncio as redis

from app.core.config import settings

redis_client: redis.Redis = redis.from_url(
    settings.redis_url, decode_responses=True, encoding="utf-8"
)


async def get_redis() -> redis.Redis:
    """FastAPI 依赖：返回全局共享的 Redis 客户端."""
    return redis_client
