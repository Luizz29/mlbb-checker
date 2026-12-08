#!/usr/bin/env python3
"""Probe: login with a fresh guest device, then dump raw player-search fields.
Goal: locate the account-creation timestamp field index."""
import json, sys, time, datetime
import mlbb_protocol as P

def dump_struct(s, depth=0, maxdepth=4):
    out = {}
    if depth > maxdepth:
        return "<deep>"
    for k, v in s.items():
        if isinstance(v, P.SdpStruct):
            out[k] = dump_struct(v, depth+1, maxdepth)
        elif isinstance(v, dict):
            out[k] = {kk: (dump_struct(vv, depth+1, maxdepth) if isinstance(vv, P.SdpStruct) else vv) for kk, vv in v.items()}
        elif isinstance(v, list):
            out[k] = [ (dump_struct(x, depth+1, maxdepth) if isinstance(x, P.SdpStruct) else x) for x in v[:20] ]
        elif isinstance(v, bytes):
            out[k] = v.hex()[:64]
        else:
            out[k] = v
    return out

def ts_candidates(d, path=""):
    """Find integer fields that look like unix timestamps 2016..now."""
    now = time.time()
    lo = datetime.datetime(2016,1,1).timestamp()
    hits = []
    def walk(o, p):
        if isinstance(o, dict):
            for k,v in o.items(): walk(v, f"{p}.{k}")
        elif isinstance(o, list):
            for i,v in enumerate(o): walk(v, f"{p}[{i}]")
        elif isinstance(o, int) and lo <= o <= now:
            hits.append((p, o, datetime.datetime.fromtimestamp(o, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")))
    walk(d, path)
    return hits

def main():
    target = int(sys.argv[1]) if len(sys.argv) > 1 else None
    did = P.generate_device_id("random")
    print("[*] device_id:", did[:40], "...", file=sys.stderr)
    conn = P.GameConnection(did)
    conn.connect()
    if not conn.login_to_login_server():
        print("LOGIN FAILED"); return
    print(f"[+] login ok aid={conn.account_id} zone={conn.zone_id} ban={conn.ban_status}", file=sys.stderr)
    if not conn.account_id:
        print("NO ACCOUNT (unregistered device)"); return
    if not conn.get_game_server():
        print("GET GS FAILED"); return
    print(f"[+] gs={conn.game_server_host}:{conn.game_server_port}", file=sys.stderr)
    if not conn.connect_to_game_server():
        print("GS HANDSHAKE FAILED"); return
    print("[+] gs handshake ok", file=sys.stderr)
    search_id = target if target else conn.account_id
    print(f"[*] lookup_player({search_id})", file=sys.stderr)
    res = conn.lookup_player(search_id)
    conn.cleanup()
    if not res:
        print("LOOKUP NONE"); return
    d = dump_struct(res)
    print("=== RAW RESULT ===")
    print(json.dumps(d, indent=1, ensure_ascii=False, default=str))
    print("=== TIMESTAMP CANDIDATES ===")
    for p, v, h in ts_candidates(d):
        print(f"{p} = {v}  -> {h} UTC")

if __name__ == "__main__":
    main()
