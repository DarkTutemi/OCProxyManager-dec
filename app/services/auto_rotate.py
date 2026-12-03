import asyncio
import time
from app.core.database import db

class AutoRotateScheduler:
    def __init__(self):
        self.running = False

    async def start(self):
        self.running = True
        while self.running:
            try:
                await self._check_and_rotate()
            except Exception as e:
                print(f"[AutoRotate] Error: {e}")
            await asyncio.sleep(5)

    async def _check_and_rotate(self):
        now = time.time()
        for group in db.get_groups():
            for proxy in group.get("proxies", []):
                if proxy.get("auto_rotate") and proxy.get("status") == "live":
                    interval = proxy.get("interval", 30)
                    last_rot = proxy.get("last_rotated", 0)
                    if now - last_rot >= interval:
                        proxy["last_rotated"] = now
                        db.save()

auto_rotate = AutoRotateScheduler()
