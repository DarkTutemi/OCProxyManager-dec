import sys
import os
import webbrowser
import threading
import time
import multiprocessing

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import uvicorn
from app.core.config import settings
from app.main import app

def open_browser(port):
    time.sleep(1.2)
    url = f"http://localhost:{port}/"
    print(f"[*] Opening browser at {url}")
    webbrowser.open(url)

if __name__ == "__main__":
    multiprocessing.freeze_support()
    port = settings.port
    print("=" * 60)
    print(f"[*] KHOI CHAY OCProxy Manager v2.0")
    print(f"    - Dia chi Web UI:  http://localhost:{port}/")
    print(f"    - Swagger API:     http://localhost:{port}/docs")
    print(f"    - Ban quyen:       SPECIAL TIER 2 (Vinh vien)")
    print("=" * 60)

    threading.Thread(target=open_browser, args=(port,), daemon=True).start()
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
