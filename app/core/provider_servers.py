import sys
import json
import random
import os
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

COUNTRY_TO_CODE = {
    'Afghanistan': 'AF', 'Albania': 'AL', 'Algeria': 'DZ', 'Andorra': 'AD', 'Angola': 'AO',
    'Argentina': 'AR', 'Armenia': 'AM', 'Australia': 'AU', 'Austria': 'AT', 'Azerbaijan': 'AZ',
    'Bahamas': 'BS', 'Bahrain': 'BH', 'Bangladesh': 'BD', 'Barbados': 'BB', 'Belarus': 'BY',
    'Belgium': 'BE', 'Belize': 'BZ', 'Benin': 'BJ', 'Bermuda': 'BM', 'Bolivia': 'BO',
    'Bosnia and Herzegovina': 'BA', 'Botswana': 'BW', 'Brazil': 'BR', 'Brunei': 'BN',
    'Bulgaria': 'BG', 'Burkina Faso': 'BF', 'Cambodia': 'KH', 'Cameroon': 'CM', 'Canada': 'CA',
    'Chile': 'CL', 'China': 'CN', 'Colombia': 'CO', 'Costa Rica': 'CR', 'Croatia': 'HR',
    'Cyprus': 'CY', 'Czech Republic': 'CZ', 'Czechia': 'CZ', 'Denmark': 'DK',
    'Dominican Republic': 'DO', 'Ecuador': 'EC', 'Egypt': 'EG', 'El Salvador': 'SV',
    'Estonia': 'EE', 'Finland': 'FI', 'France': 'FR', 'Georgia': 'GE', 'Germany': 'DE',
    'Ghana': 'GH', 'Gibraltar': 'GI', 'Greece': 'GR', 'Greenland': 'GL', 'Guatemala': 'GT',
    'Honduras': 'HN', 'Hong Kong': 'HK', 'Hungary': 'HU', 'Iceland': 'IS', 'India': 'IN',
    'Indonesia': 'ID', 'Iran': 'IR', 'Ireland': 'IE', 'Israel': 'IL', 'Italy': 'IT',
    'Japan': 'JP', 'Kazakhstan': 'KZ', 'Kenya': 'KE', 'Latvia': 'LV', 'Lithuania': 'LT',
    'Luxembourg': 'LU', 'Malaysia': 'MY', 'Mexico': 'MX', 'Moldova': 'MD', 'Monaco': 'MC',
    'Mongolia': 'MN', 'Montenegro': 'ME', 'Morocco': 'MA', 'Netherlands': 'NL', 'New Zealand': 'NZ',
    'Nigeria': 'NG', 'North Macedonia': 'MK', 'Norway': 'NO', 'Pakistan': 'PK', 'Panama': 'PA',
    'Paraguay': 'PY', 'Peru': 'PE', 'Philippines': 'PH', 'Poland': 'PL', 'Portugal': 'PT',
    'Romania': 'RO', 'Russia': 'RU', 'Saudi Arabia': 'SA', 'Serbia': 'RS', 'Singapore': 'SG',
    'Slovakia': 'SK', 'Slovenia': 'SI', 'South Africa': 'ZA', 'South Korea': 'KR', 'Spain': 'ES',
    'Sweden': 'SE', 'Switzerland': 'CH', 'Taiwan': 'TW', 'Thailand': 'TH', 'Turkey': 'TR',
    'Ukraine': 'UA', 'United Arab Emirates': 'AE', 'United Kingdom': 'GB', 'United States': 'US',
    'Uruguay': 'UY', 'Uzbekistan': 'UZ', 'Venezuela': 'VE', 'Vietnam': 'VN'
}

CODE_TO_COUNTRY = {v: k for k, v in COUNTRY_TO_CODE.items()}
CODE_TO_COUNTRY['UK'] = 'United Kingdom'

DEFAULT_COUNTRIES = [
    {"code": "US", "name": "United States", "count": 304},
    {"code": "CA", "name": "Canada", "count": 41},
    {"code": "GB", "name": "United Kingdom", "count": 41},
    {"code": "AU", "name": "Australia", "count": 38},
    {"code": "FR", "name": "France", "count": 36},
    {"code": "DE", "name": "Germany", "count": 33},
    {"code": "NL", "name": "Netherlands", "count": 31},
    {"code": "JP", "name": "Japan", "count": 15},
    {"code": "SG", "name": "Singapore", "count": 15},
    {"code": "PL", "name": "Poland", "count": 11},
    {"code": "VN", "name": "Vietnam", "count": 4}
]

class ProviderServerRegistry:
    def __init__(self, base_dir: Optional[Path] = None):
        candidate_dirs = []
        if base_dir:
            candidate_dirs.append(Path(base_dir))
        if getattr(sys, "frozen", False):
            candidate_dirs.append(Path(sys.executable).resolve().parent)
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                candidate_dirs.append(Path(meipass))
        candidate_dirs.append(Path(__file__).resolve().parent.parent.parent)
        candidate_dirs.append(Path.cwd())

        self.resources_dir = None
        for cd in candidate_dirs:
            p1 = cd / "data" / "resources" / "servers"
            if p1.exists() and any(p1.glob("*.json")):
                self.resources_dir = p1
                break
            p2 = cd / "data" / "resources"
            if p2.exists() and any(p2.glob("*.json")):
                self.resources_dir = p2
                break
        
        if not self.resources_dir:
            self.resources_dir = candidate_dirs[0] / "data" / "resources" / "servers"

        self._cache: Dict[str, List[Dict[str, Any]]] = {}

    def _normalize_provider(self, provider: str) -> str:
        prov = (provider or "protonvpn").lower().strip()
        prov = prov.replace("_wg", "").replace("_ovpn", "")
        return prov

    def load_servers(self, provider: str) -> List[Dict[str, Any]]:
        prov = self._normalize_provider(provider)
        if prov in self._cache:
            return self._cache[prov]

        candidate_files = [
            self.resources_dir / f"{prov}.json",
            self.resources_dir / "servers" / f"{prov}.json",
            self.resources_dir.parent / "servers" / f"{prov}.json" if self.resources_dir else None
        ]
        
        fpath = None
        for cf in candidate_files:
            if cf and cf.exists():
                fpath = cf
                break

        if not fpath or not fpath.exists():
            fallbacks = ["protonvpn", "pia", "surfshark"]
            for fb in fallbacks:
                for cf in [self.resources_dir / f"{fb}.json", self.resources_dir / "servers" / f"{fb}.json"]:
                    if cf.exists():
                        fpath = cf
                        break
                if fpath: break

        if not fpath or not fpath.exists():
            return []

        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
                raw_servers = data.get("servers", []) if isinstance(data, dict) else data
                
                parsed = []
                for s in raw_servers:
                    vpn = s.get("vpn", "openvpn").lower()
                    raw_country = s.get("country", "")
                    raw_region = s.get("region", "")
                    
                    country_name = raw_country
                    country_code = "XX"
                    
                    if country_name in COUNTRY_TO_CODE:
                        country_code = COUNTRY_TO_CODE[country_name]
                    elif raw_region:
                        prefix = raw_region.split(" ")[0].upper()
                        if prefix in CODE_TO_COUNTRY:
                            country_code = prefix
                            country_name = CODE_TO_COUNTRY[prefix]
                    
                    ips = s.get("ips", [])
                    if not ips and s.get("ip"):
                        ips = [s.get("ip")]
                    if not ips:
                        continue

                    parsed.append({
                        "vpn": vpn,
                        "provider": prov,
                        "country": country_name or "Unknown",
                        "country_code": country_code,
                        "city": s.get("city") or raw_region or "",
                        "region": raw_region,
                        "server_name": s.get("server_name") or s.get("hostname", ""),
                        "hostname": s.get("hostname", ""),
                        "wgpubkey": s.get("wgpubkey", ""),
                        "port": 51820 if vpn == "wireguard" else (443 if s.get("tcp") else 1194),
                        "ips": ips
                    })
                
                self._cache[prov] = parsed
                return parsed
        except Exception as e:
            print(f"[ProviderServerRegistry] Error loading {fpath}: {e}")
            return []

    def get_countries(self, provider: str = "protonvpn", vpn_type: str = "wireguard") -> List[Dict[str, Any]]:
        servers = self.load_servers(provider)
        matching = [s for s in servers if (vpn_type is None or s.get("vpn") == vpn_type)]
        
        country_counts: Dict[str, Dict[str, Any]] = {}
        for s in matching:
            code = s.get("country_code", "XX")
            name = s.get("country", "Unknown")
            if code not in country_counts:
                country_counts[code] = {"code": code, "name": name, "count": 0}
            country_counts[code]["count"] += 1
            
        res = list(country_counts.values())
        res.sort(key=lambda x: x["count"], reverse=True)
        return res if res else DEFAULT_COUNTRIES

    def select_servers(
        self,
        provider: str,
        country: Optional[str] = None,
        count: int = 1,
        vpn_type: str = "wireguard",
        server_usage: Optional[Dict[str, int]] = None,
        exclude_ips: Optional[List[str]] = None
    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        if server_usage is None:
            server_usage = {}
        if exclude_ips is None:
            exclude_ips = []

        all_servers = self.load_servers(provider)
        vpn_servers = [s for s in all_servers if s.get("vpn") == vpn_type]
        if vpn_type == "wireguard":
            vpn_servers = [s for s in vpn_servers if s.get("wgpubkey")]

        if not vpn_servers:
            vpn_servers = all_servers

        if not vpn_servers:
            return [], None

        expansion_warning = None
        target_country = (country or "").upper().strip()
        matched = []

        if target_country and target_country not in ("ALL", "RANDOM", "GLOBAL", "XX"):
            matched = [
                s for s in vpn_servers 
                if s.get("country_code") == target_country 
                or s.get("country", "").upper() == target_country
                or CODE_TO_COUNTRY.get(target_country, "").upper() == s.get("country", "").upper()
            ]

            if len(matched) < count:
                needed = count - len(matched)
                expansion_warning = (
                    f"⚠️ Quốc gia {country} chỉ có {len(matched)} server {vpn_type} khả dụng. "
                    f"Hệ thống đã tự động bổ sung {needed} server từ các khu vực khác để đảm bảo 100% Unique IP không bị tranh chấp!"
                )
                other_servers = [s for s in vpn_servers if s not in matched]
                random.shuffle(other_servers)
                matched.extend(other_servers[:needed])
        else:
            matched = list(vpn_servers)

        def server_sort_key(srv):
            ips = srv.get("ips", [])
            min_use = min([server_usage.get(ip, 0) for ip in ips] or [0])
            has_excluded = any(ip in exclude_ips for ip in ips)
            return (1 if has_excluded else 0, min_use, random.random())

        matched.sort(key=server_sort_key)
        selected_candidates = matched[:count]

        while len(selected_candidates) < count:
            selected_candidates.append(random.choice(vpn_servers))

        results = []
        for srv in selected_candidates:
            ips = srv.get("ips", [])
            ips_sorted = sorted(ips, key=lambda ip: (1 if ip in exclude_ips else 0, server_usage.get(ip, 0), random.random()))
            chosen_ip = ips_sorted[0] if ips_sorted else "0.0.0.0"
            
            server_usage[chosen_ip] = server_usage.get(chosen_ip, 0) + 1
            
            c_name = srv.get("country", "Unknown")
            c_code = srv.get("country_code", "XX")
            city = srv.get("city", "")
            s_name = srv.get("server_name", "")
            
            loc_parts = [c_name]
            if city: loc_parts.append(city)
            if s_name: loc_parts.append(f"({s_name})")
            location_str = " - ".join(loc_parts[:2])
            if s_name: location_str += f" ({s_name})"

            results.append({
                "ip": chosen_ip,
                "target_ip": chosen_ip,
                "server_ip": chosen_ip,
                "port": srv.get("port", 51820),
                "wgpubkey": srv.get("wgpubkey", ""),
                "country": c_name,
                "country_code": c_code.lower(),
                "city": city,
                "server_name": s_name,
                "hostname": srv.get("hostname", ""),
                "server_location": location_str,
                "region": location_str
            })

        return results, expansion_warning

provider_servers = ProviderServerRegistry()
