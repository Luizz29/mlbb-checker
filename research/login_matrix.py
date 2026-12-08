#!/usr/bin/env python3
"""Systematic login variation tester: channels x versions x request shapes."""
import json, sys, time, itertools
import mlbb_protocol as P

def try_login(did, ver, channel, extra=None, lang="en"):
    conn = P.GameConnection(did)
    conn.client_version = ver
    conn.channel = channel
    try:
        conn.connect()
        req = {
            0: conn.device_id,
            1: f"gps_adid={conn.advertising_id}&android_id={conn.android_id}&device_unique_id={conn.imei_md5}",
            2: ver,
            3: channel,
            4: lang,
        }
        if extra: req.update(extra)
        conn.send_data(1, P.SdpStruct(req))
        # read outer
        s = conn.socket; buf=b""; deadline=time.time()+4
        while time.time()<deadline:
            d=s.recv(8192)
            if not d: break
            buf+=d
            if len(buf)>=4:
                flags=int.from_bytes(buf[:4],"big"); size,ct=flags&16777215,flags>>24
                if len(buf)>=size:
                    r=P.SdpStruct(P._decode(ct,buf[4:size]))
                    f5=r.get(5)
                    if isinstance(f5,bytes):
                        inner=P.SdpStruct(f5)
                        return ("PAYLOAD", {k:(v if not isinstance(v,(bytes,P.SdpStruct)) else str(v)[:60]) for k,v in inner.items()})
                    return ("ERR", dict(r))
        return ("NORESP", {})
    except Exception as e:
        return ("EXC", str(e)[:80])
    finally:
        conn.cleanup()

channels = ["and_usa","and_id","and_sg","and_my","and_ph","ios_usa"]
versions = ["2.2.23.1235.1","2.2.23.12351","2.1.88.1205.1"]
did = P.generate_device_id("random")
print("device:", did[:30], file=sys.stderr)
for ch in channels:
    for ver in versions:
        tag, info = try_login(did, ver, ch)
        print(f"ch={ch:8} ver={ver:16} -> {tag} {info}")
        if tag=="PAYLOAD":
            print("SUCCESS!!!"); sys.exit(0)
        time.sleep(0.2)
