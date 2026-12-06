"""预览模式（PREVIEW_MODE=true）下使用的进程内内存 Redis 替代实现。

仅实现业务代码实际用到的最小接口子集——`credit_service.py` / `api/skills.py`
中都是通过 `redis.lock(name, timeout=..., blocking_timeout=...)` 拿到一个锁对象，
再 `await lock.acquire()` / `await lock.release()`，并没有用到 Redis 的其它能力
（get/set/incr 等）。本文件就只模拟这一种用法，调用方代码完全不用修改。

行为对齐说明：
- `acquire()`：blocking_timeout 为 None 时一直等待直到拿到锁；否则在超时后返回 False
  （与 redis-py `Lock.acquire()` 的语义一致）。
- `release()`：重复释放或未持有时静默忽略，避免预览场景下因为异常路径重复释放而炸出
  额外错误，掩盖了真正需要让用户看到的业务报错。

严禁在生产环境使用：这里的锁只在单个 Python 进程、单个事件循环内有效，没有真正的
跨进程/跨机器互斥能力，也没有 TTL 自动过期；一旦进程重启所有锁状态都会丢失。
在 PREVIEW_MODE=false（默认）时，本模块完全不会被 app/core/redis_client.py 使用。
"""
from __future__ import annotations

import asyncio
import time


class FakeLock:
    """模拟 `redis.asyncio.lock.Lock` 的最小子集（单进程内互斥，非跨进程）。"""

    def __init__(
        self,
        store: dict[str, asyncio.Lock],
        name: str,
        timeout: float | None = None,
        blocking_timeout: float | None = None,
    ) -> None:
        self._store = store
        self._name = name
        self._timeout = timeout  # 预留字段：真实 Redis 锁的 TTL，内存实现不需要主动过期
        self._blocking_timeout = blocking_timeout
        self._acquired = False

    def _get_or_create_lock(self) -> asyncio.Lock:
        lock = self._store.get(self._name)
        if lock is None:
            lock = asyncio.Lock()
            self._store[self._name] = lock
        return lock

    async def acquire(self) -> bool:
        """获取锁；在 blocking_timeout 内未获取到则返回 False。"""
        lock = self._get_or_create_lock()
        if self._blocking_timeout is None:
            await lock.acquire()
            self._acquired = True
            return True
        try:
            await asyncio.wait_for(lock.acquire(), timeout=self._blocking_timeout)
        except asyncio.TimeoutError:
            return False
        self._acquired = True
        return True

    async def release(self) -> None:
        """释放锁；重复释放或未持有时静默忽略。"""
        if not self._acquired:
            return
        lock = self._store.get(self._name)
        if lock is not None and lock.locked():
            lock.release()
        self._acquired = False

    async def __aenter__(self) -> "FakeLock":
        await self.acquire()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.release()


class FakeRedis:
    """进程内内存版 Redis 替代实现，仅用于 PREVIEW_MODE=true 本地预览。

    当前只实现代码库实际依赖的 `.lock()`；额外提供了一组极简的 get/set 内存缓存
    方法作为扩展占位（当前业务代码未使用），方便未来新增需要缓存的预览逻辑时复用。
    """

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._kv: dict[str, tuple[str, float | None]] = {}

    def lock(
        self,
        name: str,
        timeout: float | None = None,
        blocking_timeout: float | None = None,
    ) -> FakeLock:
        """模拟 `redis.asyncio.Redis.lock(...)`，返回的对象支持 acquire()/release()。"""
        return FakeLock(self._locks, name, timeout=timeout, blocking_timeout=blocking_timeout)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        """极简 SET（预留扩展，当前业务代码未调用）。"""
        expire_at = (time.monotonic() + ex) if ex else None
        self._kv[key] = (value, expire_at)
        return True

    async def get(self, key: str) -> str | None:
        """极简 GET，支持 ex 过期（预留扩展，当前业务代码未调用）。"""
        item = self._kv.get(key)
        if item is None:
            return None
        value, expire_at = item
        if expire_at is not None and time.monotonic() > expire_at:
            self._kv.pop(key, None)
            return None
        return value

    async def close(self) -> None:
        """兼容 `redis.asyncio.Redis.close()` 的空实现，供 shutdown 流程调用。"""
        return None
