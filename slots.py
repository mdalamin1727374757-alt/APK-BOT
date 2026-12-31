"""Up to BUILD_WORKERS builds at once; higher priority waits in front."""
import asyncio, heapq, itertools, os
from db import q

class PrioritySlot:
    def __init__(self, size=None):
        self.fixed = size
        self.active, self.waiting, self.order = 0, [], itertools.count()

    @property
    def size(self):
        """Read each time, so a change in Owner Settings applies without a restart."""
        if self.fixed:
            return self.fixed
        row = q("SELECT value FROM prefs WHERE key='workers'")
        value = (row[0][0] if row else "") or os.getenv("BUILD_WORKERS") or "1"
        return max(1, min(int(value), 8))

    def locked(self):
        return self.active >= self.size

    async def acquire(self, priority):
        if self.active < self.size:
            self.active += 1
            return
        future = asyncio.get_running_loop().create_future()
        heapq.heappush(self.waiting, (-priority, next(self.order), future))
        try:
            await future
        except asyncio.CancelledError:
            if future.done() and not future.cancelled():
                self.release()
            raise

    def release(self):
        while self.waiting and self.active <= self.size:
            future = heapq.heappop(self.waiting)[2]
            if not future.done():
                return future.set_result(None)
        self.active -= 1
