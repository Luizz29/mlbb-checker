"""MLBB account checker via User ID + Server/Zone ID (no target login).

Primary source : Ryzumi API  (GET /api/stalk/mobile-legends) -> creation date + age + region.
                 Requires the calling server IP to be whitelisted in a Ryzumi account.
Fallback source: GoPay game validation -> nickname + create-country only (no creation date).
                 Works without auth; used to confirm an ID exists when Ryzumi is unavailable.

Nothing here fabricates data. If a source can't return real data, we raise a typed error.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Optional

import requests

WIB = dt.timezone(dt.timedelta(hours=7))

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni",
         "Juli", "Agustus", "September", "Oktober", "November", "Desember"]

RYZUMI_BASE = "https://api.ryzumi.net"
RYZUMI_PATHS = ["/api/stalk/mobile-legends"]
GOPAY_URL = "https://gopay.co.id/games/v1/order/user-account"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


class CheckError(Exception):
    """Base checker error with a user-facing message."""
    def __init__(self, message: str, code: str = "error"):
        super().__init__(message)
        self.code = code
        self.message = message


class WhitelistRequired(CheckError):
    def __init__(self, ip: str):
        super().__init__(
            f"Server IP {ip} belum di-whitelist di akun Ryzumi. "
            "Daftar di api.ryzumi.net lalu whitelist IP ini di dashboard.",
            code="whitelist",
        )
        self.ip = ip


class AccountNotFound(CheckError):
    def __init__(self):
        super().__init__(
            "Akun tidak ditemukan. Pastikan User ID dan Server ID benar "
            "(lihat profil di dalam game).",
            code="not_found",
        )


class SourceUnavailable(CheckError):
    def __init__(self, detail: str = ""):
        super().__init__(
            "Sumber data sedang tidak bisa dihubungi. Coba lagi sebentar."
            + (f" ({detail})" if detail else ""),
            code="unavailable",
        )


@dataclass
class CheckResult:
    user_id: str
    zone_id: str
    nickname: str = ""
    create_country: str = ""        # country code, e.g. "id"
    last_login_country: str = ""
    created_at: Optional[dt.datetime] = None   # timezone-aware (WIB)
    last_login: Optional[dt.datetime] = None
    age: Optional[dict] = None      # {years,months,days,hours,minutes,seconds}
    source: str = ""
    has_creation_date: bool = False
    raw: dict = field(default_factory=dict)

    def created_str(self) -> str:
        if not self.created_at:
            return "-"
        d = self.created_at.astimezone(WIB)
        return f"{d.day} {BULAN[d.month - 1]} {d.year}, {d.hour:02d}:{d.minute:02d} WIB"

    def age_str(self) -> str:
        a = self.age
        if not a:
            return "-"
        parts = []
        for key, label in (("years", "tahun"), ("months", "bulan"), ("days", "hari")):
            v = a.get(key) or 0
            if v:
                parts.append(f"{v} {label}")
        if not parts:
            h = a.get("hours") or 0
            parts.append(f"{h} jam")
        return ", ".join(parts)


def _parse_ts(value) -> Optional[dt.datetime]:
    """Parse user_reg_time / timestamp: unix seconds (str/int) or ISO date string."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return _from_unix(value)
    s = str(value).strip()
    if re.fullmatch(r"\d{9,13}", s):
        n = int(s)
        if len(s) >= 13:  # milliseconds
            n = n / 1000.0
        return _from_unix(n)
    # try ISO / common formats
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(WIB)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d-%m-%Y %H:%M:%S"):
        try:
            d = dt.datetime.strptime(s, fmt).replace(tzinfo=WIB)
            return d
        except ValueError:
            continue
    return None


def _from_unix(n: float) -> Optional[dt.datetime]:
    try:
        if n <= 0:
            return None
        return dt.datetime.fromtimestamp(n, dt.timezone.utc).astimezone(WIB)
    except (OverflowError, OSError, ValueError):
        return None


def _age_from(created: dt.datetime) -> dict:
    now = dt.datetime.now(WIB)
    c = created.astimezone(WIB)
    years = now.year - c.year
    months = now.month - c.month
    days = now.day - c.day
    if days < 0:
        months -= 1
        prev_month = (now.replace(day=1) - dt.timedelta(days=1)).day
        days += prev_month
    if months < 0:
        years -= 1
        months += 12
    delta = now - c
    hours = delta.seconds // 3600
    minutes = (delta.seconds % 3600) // 60
    seconds = delta.seconds % 60
    return {"years": years, "months": months, "days": days,
            "hours": hours, "minutes": minutes, "seconds": seconds}


def _clean_id(v: str) -> str:
    return re.sub(r"\D", "", str(v or ""))


def check(user_id: str, zone_id: str, timeout: float = 25.0,
          ryzumi_base: str = RYZUMI_BASE) -> CheckResult:
    """Check an MLBB account. Raises CheckError subclasses on failure."""
    uid = _clean_id(user_id)
    zid = _clean_id(zone_id)
    if not uid or not zid:
        raise CheckError("User ID dan Server ID harus angka.", code="bad_input")

    # 1) Try Ryzumi (full data incl. creation date)
    try:
        return _check_ryzumi(uid, zid, timeout, ryzumi_base)
    except WhitelistRequired:
        raise  # propagate so the bot can show setup instructions
    except AccountNotFound:
        raise
    except CheckError:
        pass  # other ryzumi failure -> try fallback
    except requests.RequestException:
        pass

    # 2) Fallback: GoPay (nickname + country only)
    return _check_gopay(uid, zid, timeout)


def _check_ryzumi(uid: str, zid: str, timeout: float, base: str) -> CheckResult:
    last_exc = None
    for path in RYZUMI_PATHS:
        url = f"{base}{path}"
        try:
            r = requests.get(url, params={"userId": uid, "zoneId": zid},
                             headers={"User-Agent": UA, "Accept": "application/json"},
                             timeout=timeout)
        except requests.RequestException as e:
            last_exc = e
            continue

        if r.status_code == 403 and "whitelist" in r.text.lower():
            m = re.search(r"IP Address:\s*([0-9.]+)", r.text)
            raise WhitelistRequired(m.group(1) if m else "server")

        try:
            j = r.json()
        except ValueError:
            last_exc = SourceUnavailable(f"HTTP {r.status_code}")
            continue

        # success shapes: {status:"success",data:{...}} or {success:true,data:{...}}
        ok = (j.get("status") == "success") or (j.get("success") is True)
        data = j.get("data") or {}
        if not ok or not data.get("username"):
            msg = (j.get("message") or j.get("error") or "").lower()
            # dead/missing API route is a source problem, NOT a missing account
            if "endpoint not found" in msg or j.get("route"):
                last_exc = SourceUnavailable(msg or f"HTTP {r.status_code}")
                continue
            # upstream failure (e.g. {"error":"Request failed with status code 405"})
            if "request failed" in msg or "status code" in msg:
                last_exc = SourceUnavailable(msg or f"HTTP {r.status_code}")
                continue
            if any(k in msg for k in ("invalid", "not found", "not registered",
                                      "tidak ditemukan", "tidak valid")):
                raise AccountNotFound()
            last_exc = SourceUnavailable(msg or f"HTTP {r.status_code}")
            continue

        created = _parse_ts(data.get("user_reg_time"))
        last_login = _parse_ts(data.get("timestamp"))
        age = j.get("accountAge")
        if not age and created:
            age = _age_from(created)
        return CheckResult(
            user_id=uid, zone_id=zid,
            nickname=str(data.get("username", "")).replace("+", " ").strip(),
            create_country=str(data.get("create_role_country", "")).lower(),
            last_login_country=str(data.get("this_login_country", "")).lower(),
            created_at=created, last_login=last_login, age=age,
            source="ryzumi", has_creation_date=created is not None, raw=j,
        )
    if isinstance(last_exc, CheckError):
        raise last_exc
    raise SourceUnavailable(str(last_exc) if last_exc else "")


def _check_gopay(uid: str, zid: str, timeout: float) -> CheckResult:
    try:
        r = requests.post(GOPAY_URL,
                          json={"code": "MOBILE_LEGENDS",
                                "data": {"userId": uid, "zoneId": zid}},
                          headers={"User-Agent": UA, "Content-Type": "application/json"},
                          timeout=timeout)
        j = r.json()
    except (requests.RequestException, ValueError) as e:
        raise SourceUnavailable(str(e))
    data = j.get("data") or {}
    if j.get("message") != "Success" or not data.get("username"):
        raise AccountNotFound()
    return CheckResult(
        user_id=uid, zone_id=zid,
        nickname=str(data.get("username", "")).replace("+", " ").strip(),
        create_country=str(data.get("countryOrigin", "")).lower(),
        source="gopay", has_creation_date=False, raw=j,
    )


COUNTRY_NAMES = {
    "id": "Indonesia", "my": "Malaysia", "sg": "Singapore", "ph": "Filipina",
    "th": "Thailand", "vn": "Vietnam", "kh": "Kamboja", "mm": "Myanmar",
    "la": "Laos", "bn": "Brunei", "tl": "Timor Leste", "in": "India",
    "us": "Amerika Serikat", "br": "Brasil", "mx": "Meksiko", "ru": "Rusia",
    "jp": "Jepang", "kr": "Korea Selatan", "cn": "Tiongkok", "sa": "Arab Saudi",
    "ae": "Uni Emirat Arab", "tr": "Turki", "de": "Jerman", "fr": "Prancis",
    "gb": "Inggris", "au": "Australia", "nz": "Selandia Baru", "za": "Afrika Selatan",
    "eg": "Mesir", "pk": "Pakistan", "bd": "Bangladesh", "np": "Nepal",
}


def country_name(code: str) -> str:
    if not code:
        return "-"
    return COUNTRY_NAMES.get(code.lower(), code.upper())


if __name__ == "__main__":
    import json
    import sys
    uid = sys.argv[1] if len(sys.argv) > 1 else "688700997"
    zid = sys.argv[2] if len(sys.argv) > 2 else "8742"
    try:
        res = check(uid, zid)
        print(json.dumps({
            "nickname": res.nickname, "source": res.source,
            "create_country": country_name(res.create_country),
            "created": res.created_str(), "age": res.age_str(),
            "has_creation_date": res.has_creation_date,
        }, ensure_ascii=False, indent=2))
    except CheckError as e:
        print(f"[{e.code}] {e.message}")
