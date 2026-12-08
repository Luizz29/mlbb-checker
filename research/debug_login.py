#!/usr/bin/env python3
"""Debug login: show raw response pid + struct for various client versions."""
import json, sys, time
import mlbb_protocol as P

def dump(s, depth=0):
    if depth > 3: return "<deep>"
    out = {}
    for k, v in s.items():
        if isinstance(v, P.SdpStruct): out[k] = dump(v, depth+1)
        elif isinstance(v, bytes): out[k] = v.hex()[:80]
        elif isinstance(v, list): out[k] = [dump(x, depth+1) if isinstance(x, P.SdpStruct) else x for x in v[:10]]
        else: out[k] = v
    return out

versions = sys.argv[1:] or [P.CLIENT_VERSION]
for ver in versions:
    did = P.generate_device_id("random")
    conn = P.GameConnection(did)
    conn.client_version = ver
    try:
        conn.connect()
        conn.send_data(1, P.SdpStruct({
            0: conn.device_id,
            1: f"gps_adid={conn.advertising_id}&android_id={conn.android_id}&device_unique_id={conn.imei_md5}",
            2: ver,
            3: conn.channel,
            4: P.LANGUAGE,
        }))
        pid, res = conn.recv_data()
        print(f"--- version={ver} -> pid={pid}")
        if res is not None:
            print(json.dumps(dump(res), ensure_ascii=False, default=str)[:1500])
        else:
            print("res=None")
    except Exception as e:
        print(f"--- version={ver} EXC: {e}")
    finally:
        conn.cleanup()
    time.sleep(0.5)
