#!/usr/bin/env python3
import time, sys
import mlbb_protocol as P

def attempt(req, label, did=None, ver="2.2.23.1235.1", ch="and_usa"):
    conn = P.GameConnection(did or P.generate_device_id("random"))
    conn.client_version=ver; conn.channel=ch
    try:
        conn.connect()
        conn.send_data(1, P.SdpStruct(req))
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
                        print(label,"-> PAYLOAD", P.SdpStruct(f5)); return True
                    print(label,"->",dict(r)); return False
        print(label,"-> NORESP")
    except Exception as e:
        print(label,"-> EXC",str(e)[:60])
    finally:
        conn.cleanup()
    return False

did=P.generate_device_id("random")
c=P.GameConnection(did)
info=f"gps_adid={c.advertising_id}&android_id={c.android_id}&device_unique_id={c.imei_md5}"
V="2.2.23.1235.1"
# minimal
attempt({0:did,2:V,3:"and_usa"},"minimal")
# with login-type flags field5/6
attempt({0:did,1:info,2:V,3:"and_usa",4:"en",5:0},"flag5=0")
attempt({0:did,1:info,2:V,3:"and_usa",4:"en",5:1},"flag5=1")
attempt({0:did,1:info,2:V,3:"and_usa",4:"en",6:1},"flag6=1")
# 64-hex device id style
import secrets
did2="and_"+secrets.token_hex(32)
attempt({0:did2,1:info,2:V,3:"and_usa",4:"en"},"hex64did",did=did2)
# try register pid 3 then login
conn=P.GameConnection(P.generate_device_id("random")); conn.client_version=V
try:
    conn.connect()
    conn.send_data(3,P.SdpStruct({0:conn.device_id,1:info,2:V,3:"and_usa",4:"en"}))
    pid,res=conn.recv_data()
    print("pid3 register ->",pid, (dict(res) if res else None))
except Exception as e:
    print("pid3 EXC",str(e)[:60])
finally:
    conn.cleanup()
