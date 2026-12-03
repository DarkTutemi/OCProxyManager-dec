import asyncio
import socket
import time
from typing import Dict, Any, List, Optional
import aiohttp
from aiohttp_socks import ProxyConnector

class ProxyQualityChecker:
    """
    Evaluates proxy trustworthiness, fraud risk, and platform compatibility:
    - Gmail / Google account registration
    - Meta (Facebook / Instagram) account registration & warm-up
    - TikTok account creation
    - Payment Gateways (Stripe, PayPal, Shopify Checkout)
    """

    DNSBL_PROVIDERS = [
        ("zen.spamhaus.org", "Spamhaus ZEN"),
        ("b.barracudacentral.org", "Barracuda"),
        ("dnsbl.sorbs.net", "SORBS DNSBL")
    ]

    def __init__(self):
        self._ip_cache: Dict[str, Dict[str, Any]] = {}
        self._cache_ttl = 3600  # 1 hour cache

    @staticmethod
    def check_dnsbl_sync(ip: str) -> Dict[str, Any]:
        """Check IP against major DNSBL databases in milliseconds."""
        results = {"listed": False, "details": []}
        try:
            parts = ip.strip().split(".")
            if len(parts) != 4:
                return results
            rev_ip = ".".join(reversed(parts))
            for bl_domain, name in ProxyQualityChecker.DNSBL_PROVIDERS:
                query = f"{rev_ip}.{bl_domain}"
                try:
                    res = socket.gethostbyname(query)
                    if res.startswith("127."):
                        results["listed"] = True
                        results["details"].append(f"{name} ({res})")
                except Exception:
                    pass
        except Exception:
            pass
        return results

    async def get_ip_intel(self, ip: str) -> Dict[str, Any]:
        """Fetch ASN, ISP, Hosting vs Residential status with in-memory caching."""
        now = time.time()
        if ip in self._ip_cache:
            entry = self._ip_cache[ip]
            if now - entry["timestamp"] < self._cache_ttl:
                return entry["data"]

        url = f"http://ip-api.com/json/{ip}?fields=status,message,country,countryCode,regionName,city,isp,org,as,asname,reverse,mobile,proxy,hosting,query"
        timeout = aiohttp.ClientTimeout(total=8)
        data = {}

        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
        except Exception:
            pass

        # Fallback to ipwho.is if ip-api is rate-limited
        if not data or data.get("status") != "success":
            try:
                fallback_url = f"http://ipwho.is/{ip}"
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(fallback_url) as resp:
                        if resp.status == 200:
                            fb = await resp.json(content_type=None)
                            if fb.get("success"):
                                conn = fb.get("connection", {})
                                isp = conn.get("isp") or fb.get("isp") or "Unknown"
                                org = conn.get("org") or isp
                                # Heuristic for hosting ASN in fallback
                                is_host = any(k in (org + " " + isp).lower() for k in ["hosting", "datacenter", "m247", "datapacket", "ovh", "digitalocean", "hetzner", "choopa", "linode"])
                                data = {
                                    "status": "success",
                                    "country": fb.get("country"),
                                    "countryCode": fb.get("country_code"),
                                    "city": fb.get("city"),
                                    "regionName": fb.get("region"),
                                    "isp": isp,
                                    "org": org,
                                    "as": f"AS{conn.get('asn', '')}",
                                    "asname": conn.get("org", ""),
                                    "reverse": "",
                                    "mobile": False,
                                    "proxy": True,
                                    "hosting": is_host,
                                    "query": ip
                                }
            except Exception:
                pass

        if data and data.get("status") == "success":
            self._ip_cache[ip] = {"data": data, "timestamp": now}

        return data

    async def probe_exit_ip(self, port: int, auth_user: Optional[str] = None, auth_pass: Optional[str] = None) -> Optional[str]:
        """Fast exit IP detection via SOCKS5 or HTTP fallback."""
        if auth_user and auth_pass:
            socks_url = f"socks5://{auth_user}:{auth_pass}@127.0.0.1:{port}"
        else:
            socks_url = f"socks5://127.0.0.1:{port}"

        conn = ProxyConnector.from_url(socks_url, rdns=True)
        timeout = aiohttp.ClientTimeout(total=12, connect=8)

        # 1. Try SOCKS5 probe
        try:
            async with aiohttp.ClientSession(connector=conn, timeout=timeout) as session:
                for target in ["http://api.ipify.org?format=json", "http://ip-api.com/json/?fields=query"]:
                    try:
                        async with session.get(target) as resp:
                            if resp.status == 200:
                                res = await resp.json(content_type=None)
                                ip = res.get("query") or res.get("ip")
                                if ip:
                                    return ip.strip()
                    except Exception:
                        pass
        except Exception:
            pass

        # 2. Try HTTP proxy fallback
        try:
            http_proxy = f"http://127.0.0.1:{port}"
            proxy_auth = aiohttp.BasicAuth(auth_user, auth_pass) if (auth_user and auth_pass) else None
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get("http://api.ipify.org?format=json", proxy=http_proxy, proxy_auth=proxy_auth) as resp:
                    if resp.status == 200:
                        res = await resp.json(content_type=None)
                        ip = res.get("ip")
                        if ip:
                            return ip.strip()
        except Exception:
            pass

        return None

    async def evaluate_proxy(self, port: int, known_ip: Optional[str] = None, auth_user: Optional[str] = None, auth_pass: Optional[str] = None) -> Dict[str, Any]:
        """Deep evaluation of a proxy port."""
        exit_ip = known_ip
        if not exit_ip:
            exit_ip = await self.probe_exit_ip(port, auth_user, auth_pass)

        if not exit_ip:
            return {
                "port": port,
                "status": "dead",
                "error": "Proxy không phản hồi kết nối",
                "trust_score": 0,
                "fraud_score": 100,
                "risk_level": "DEAD",
                "risk_label": "❌ Chết / Không phản hồi",
                "platforms": {
                    "gmail": {"status": "bad", "level": "Không khả dụng", "note": "Proxy không kết nối được."},
                    "facebook": {"status": "bad", "level": "Không khả dụng", "note": "Proxy không kết nối được."},
                    "tiktok": {"status": "bad", "level": "Không khả dụng", "note": "Proxy không kết nối được."},
                    "payments": {"status": "bad", "level": "Không khả dụng", "note": "Proxy không kết nối được."}
                },
                "recommendation": "Proxy không hoạt động. Vui lòng kiểm tra lại dịch vụ VPN."
            }

        # Fetch IP reputation & ASN details
        ip_data = await self.get_ip_intel(exit_ip)

        isp = ip_data.get("isp", "Unknown ISP")
        org = ip_data.get("org", isp)
        as_name = ip_data.get("asname") or ip_data.get("as") or ""
        country = ip_data.get("country", "")
        country_code = ip_data.get("countryCode", "")
        city = ip_data.get("city", "")

        is_hosting = bool(ip_data.get("hosting", False))
        is_proxy_flag = bool(ip_data.get("proxy", False))
        is_mobile = bool(ip_data.get("mobile", False))

        # Check DNSBL in executor
        loop = asyncio.get_event_loop()
        dnsbl_res = await loop.run_in_executor(None, self.check_dnsbl_sync, exit_ip)
        is_blacklisted = dnsbl_res["listed"]

        # Calculate Trust Score (0 - 100)
        trust_score = 100
        penalties = []

        if is_hosting:
            trust_score -= 35
            penalties.append("Datacenter / Hosting ASN (-35đ)")
        if is_proxy_flag:
            trust_score -= 15
            penalties.append("Cờ Proxy / VPN phát hiện (-15đ)")
        if is_blacklisted:
            trust_score -= 40
            penalties.append(f"Dính Blacklist {', '.join(dnsbl_res['details'])} (-40đ)")
        if is_mobile:
            trust_score = min(100, trust_score + 10)

        trust_score = max(5, min(100, trust_score))
        fraud_score = 100 - trust_score

        # Determine Risk Level
        if is_blacklisted or trust_score < 50:
            risk_level = "HIGH_RISK"
            risk_label = "🔴 Rủi ro cao / Bẩn"
        elif trust_score < 75 or is_hosting:
            risk_level = "MODERATE"
            risk_label = "🟡 Trung bình (Datacenter)"
        else:
            risk_level = "CLEAN"
            risk_label = "🟢 Sạch / Dân cư (Residential)"

        # Platform Suitability Analysis
        # 1. Gmail
        if is_blacklisted:
            gmail_eval = {"status": "bad", "level": "Nguy hiểm", "note": "Blacklisted: Bị Google từ chối hoặc bắt xác minh số điện thoại cứng."}
        elif is_hosting:
            gmail_eval = {"status": "warning", "level": "Trung bình", "note": "IP Datacenter: Có thể đăng ký nhưng dễ bị bắt SMS verify."}
        else:
            gmail_eval = {"status": "good", "level": "Rất tốt", "note": "IP Dân cư sạch: Đăng ký Gmail mượt mà, tỷ lệ pass SMS cao."}

        # 2. Facebook / Instagram
        if is_blacklisted:
            fb_eval = {"status": "bad", "level": "Nguy hiểm", "note": "Dễ bị Checkpoint 282 / 956 hoặc khóa tài khoản ngay lập tức."}
        elif trust_score >= 60:
            fb_eval = {"status": "good", "level": "Tốt", "note": "Phù hợp tạo nick, nuôi acc và ngâm tài khoản Meta."}
        else:
            fb_eval = {"status": "warning", "level": "Cảnh báo", "note": "Nên ngâm cookie kỹ trước khi tương tác mạnh."}

        # 3. TikTok
        if is_blacklisted:
            tiktok_eval = {"status": "bad", "level": "Nguy hiểm", "note": "Dính WAF Akamai: Khó tạo nick, dễ bị dính lỗi Captcha trượt."}
        elif trust_score >= 60:
            tiktok_eval = {"status": "good", "level": "Tốt", "note": "Đăng ký và lướt Feed bình thường, hạn chế bị Shadowban."}
        else:
            tiktok_eval = {"status": "warning", "level": "Trung bình", "note": "Cần vượt Captcha khi đăng ký mới."}

        # 4. Payment Gateways (Stripe, PayPal, Shopify Checkout)
        if is_blacklisted or is_hosting:
            pay_eval = {"status": "bad", "level": "Không khuyến nghị", "note": "Stripe Radar & PayPal tự động gắn cờ rủi ro cao với IP máy chủ (Hosting ASN). Dễ bị hủy đơn/khóa tài khoản."}
        else:
            pay_eval = {"status": "good", "level": "An toàn", "note": "IP Dân cư: Thích hợp thực hiện giao dịch thanh toán trực tuyến."}

        # Overall Recommendation
        if risk_level == "HIGH_RISK":
            recommendation = "IP chất lượng kém hoặc dính blacklist. Khuyến nghị xoay đổi server VPN khác ngay."
        elif is_hosting:
            recommendation = "IP thuộc dải Máy chủ / Datacenter. Phù hợp nuôi nick Facebook, TikTok, cào web. Hạn chế dùng tạo Gmail hoặc thanh toán thẻ ngân hàng."
        else:
            recommendation = "IP Dân cư sạch, độ tín nhiệm cao. Thích hợp cho tất cả mục đích (Gmail, Social, Checkout)."

        return {
            "port": port,
            "status": "ok",
            "exit_ip": exit_ip,
            "country": country,
            "country_code": country_code,
            "city": city,
            "isp": isp,
            "org": org,
            "as_name": as_name,
            "ip_type": "Hosting / Datacenter" if is_hosting else ("Mobile" if is_mobile else "Residential / ISP"),
            "is_hosting": is_hosting,
            "is_proxy": is_proxy_flag,
            "is_mobile": is_mobile,
            "dnsbl": {
                "is_listed": is_blacklisted,
                "lists": dnsbl_res["details"]
            },
            "trust_score": trust_score,
            "fraud_score": fraud_score,
            "risk_level": risk_level,
            "risk_label": risk_label,
            "penalties": penalties,
            "platforms": {
                "gmail": gmail_eval,
                "facebook": fb_eval,
                "tiktok": tiktok_eval,
                "payments": pay_eval
            },
            "recommendation": recommendation
        }

proxy_quality = ProxyQualityChecker()
