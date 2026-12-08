#!/usr/bin/env python3
"""iOS login sweep: try iOS device-id formats/channels/info-strings.
Goal: get a login PAYLOAD (not error -2/-14)."""
import time, sys, uuid, secrets
import mlbb_protocol as P

def raw_login(device_id, info, ver, ch, lang="en"):
    conn = P.GameConnection(device_id)
    conn.client_version = ver; conn.channel = ch
    try:
        conn.connect()
        conn.send_data(1, P.SdpStruct({0: device_id, 1: info, 2: ver, 3: ch, 4: lang}))
        s=conn.socket; buf=b""; dl=time.time()+4
        while time.time()<dl:
            d=s.recv(8192)
            if not d: break
            buf+=d
            if len(buf)>=4:
                fl=int.from_bytes(buf[:4],"big"); sz,ct=fl&16777215,fl>>24
                if len(buf)>=sz:
                    r=P.SdpStruct(P._decode(ct,buf[4:sz]))
                    f5=r.get(5)
                    if isinstance(f5,bytes):
                        inner=P.SdpStruct(f5)
                        return ("PAYLOAD", {k:(str(v)[:50]) for k,v in inner.items()})
                    return ("ERR", dict(r))
        return ("NORESP",{})
    except Exception as e:
        return ("EXC", str(e)[:50])
    finally:
        conn.cleanup()

V="2.2.23.1235.1"
known_ios="ios_4C36ED29-F890-405A-B338-3EEC8E5438BFB"
fresh_ios="ios_"+str(uuid.uuid4()).upper()
u=known_ios[4:]
u32=u.replace("-","")

tests=[]
# known-working device id from user's purchased output, various channels/info
for ch in ["ios_usa","ios_id","ios_sg","and_usa"]:
    tests.append((known_ios, f"gps_adid={u}&android_id=&device_unique_id={u32}", V, ch, "known ios gps_adid"))
    tests.append((known_ios, f"idfv={u}&idfa={u}", V, ch, "known ios idfv"))
    tests.append((known_ios, u, V, ch, "known ios uuid-only"))
# fresh ios device
for ch in ["ios_usa","ios_sg"]:
    fu=fresh_ios[4:]; fu32=fu.replace("-","")
    tests.append((fresh_ios, f"gps_adid={fu}&android_id=&device_unique_id={fu32}", V, ch, "fresh ios gps_adid"))
    tests.append((fresh_ios, f"idfv={fu}&idfa={fu}", V, ch, "fresh ios idfv"))

for did,info,ver,ch,label in tests:
    tag,res=raw_login(did,info,ver,ch)
    print(f"{label:24} ch={ch:8} -> {tag} {res}")
    if tag=="PAYLOAD":
        print("!!! LOGIN SUCCESS !!!"); sys.exit(0)
    time.sleep(0.2)
print("done, no payload")
