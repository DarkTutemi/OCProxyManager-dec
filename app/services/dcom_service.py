import os
import time
import urllib.request
import xml.etree.ElementTree as ET
from typing import List, Dict, Any

class DcomService:
    COMMON_GATEWAYS = ["192.168.8.1", "192.168.0.1", "192.168.1.1", "192.168.100.1", "192.168.9.1"]

    @staticmethod
    async def scan_hilink_devices() -> List[Dict[str, Any]]:
        devices = []
        for gw in DcomService.COMMON_GATEWAYS:
            try:
                url = f"http://{gw}/api/webserver/SesTokInfo"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=1.2) as resp:
                    if resp.status == 200:
                        dev_info = {"gateway": gw, "type": "hilink", "ip": gw, "name": f"HiLink ({gw})", "carrier": "Viettel / Vina / Mobi"}
                        devices.append(dev_info)
            except Exception:
                pass
        return devices

    @staticmethod
    async def rotate_hilink_ip(gateway: str) -> bool:
        try:
            token_url = f"http://{gateway}/api/webserver/SesTokInfo"
            session_id, token = "", ""
            with urllib.request.urlopen(token_url, timeout=2) as resp:
                xml = resp.read().decode("utf-8", errors="ignore")
                root = ET.fromstring(xml)
                session_id = root.findtext("SesInfo", "")
                token = root.findtext("TokInfo", "")

            headers = {
                "Cookie": session_id,
                "__RequestVerificationToken": token,
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"
            }

            off_xml = '<?xml version="1.0" encoding="UTF-8"?><request><dataswitch>0</dataswitch></request>'
            req_off = urllib.request.Request(f"http://{gateway}/api/dialup/mobile-dataswitch", data=off_xml.encode(), headers=headers, method="POST")
            urllib.request.urlopen(req_off, timeout=2)
            time.sleep(2)

            on_xml = '<?xml version="1.0" encoding="UTF-8"?><request><dataswitch>1</dataswitch></request>'
            req_on = urllib.request.Request(f"http://{gateway}/api/dialup/mobile-dataswitch", data=on_xml.encode(), headers=headers, method="POST")
            urllib.request.urlopen(req_on, timeout=2)
            time.sleep(2)
            return True
        except Exception as e:
            print(f"[DCOM] Error rotating HiLink IP on {gateway}: {e}")
            return False

dcom_service = DcomService()
