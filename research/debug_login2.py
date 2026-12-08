#!/usr/bin/env python3
"""Dump the FULL outer login response struct (all fields)."""
import json, sys, time
import mlbb_protocol as P

def dump(s, depth=0):
    if depth > 4: return "<deep>"
    out = {}
    for k, v in s.items():
        if isinstance(v, P.SdpStruct): out[k] = dump(v, depth+1)
        elif isinstance(v, bytes):
            # try to parse nested sdp from bytes
            try:
                inner = P.SdpStruct(v)
                out[k] = {"_bytes_len": len(v), "_parsed": dump(inner, depth+1)}
            except Exception:
                out[k] = {"_bytes_len": len(v), "_hex": v.hex()[:120]}
        elif isinstance(v, list): out[k] = [dump(x, depth+1) if isinstance(x, P.SdpStruct) else x for x in v[:10]]
        else: out[k] = v
    return out

ver = sys.argv[1] if len(sys.argv) > 1 else P.CLIENT_VERSION
did = P.generate_device_id("random")
conn = P.GameConnection(did)
conn.client_version = ver
conn.connect()
conn.send_data(1, P.SdpStruct({
    0: conn.device_id,
    1: f"gps_adid={conn.advertising_id}&android_id={conn.android_id}&device_unique_id={conn.imei_md5}",
    2: ver,
    3: conn.channel,
    4: P.LANGUAGE,
}))
# manual recv to capture outer struct
s = conn.socket
buf = b""
deadline = time.time() + 8
while time.time() < deadline:
    try:
        d = s.recv(8192)
        if not d: break
        buf += d
        if len(buf) >= 4:
            flags = int.from_bytes(buf[:4], "big")
            size, ct = flags & 16777215, flags >> 24
            if len(buf) >= size:
                data = P._decode(ct, buf[4:size])
                r = P.SdpStruct(data)
                print(f"version={ver} ct={ct} outer_size={len(data)}")
                print(json.dumps(dump(r), ensure_ascii=False, default=str)[:4000])
                break
    except Exception as e:
        print("recv exc:", e); break
conn.cleanup()
