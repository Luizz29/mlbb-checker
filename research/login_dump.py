#!/usr/bin/env python3
"""Dump the FULL login payload (field 6) to find the account creation timestamp."""
import json, sys, time, datetime
import mlbb_protocol as P

KNOWN_IOS="ios_4C36ED29-F890-405A-B338-3EEC8E5438BFB"

def dump(s,depth=0,maxd=6):
    if depth>maxd: return "<deep>"
    out={}
    for k,v in s.items():
        if isinstance(v,P.SdpStruct): out[k]=dump(v,depth+1,maxd)
        elif isinstance(v,dict): out[k]={kk:(dump(vv,depth+1,maxd) if isinstance(vv,P.SdpStruct) else vv) for kk,vv in v.items()}
        elif isinstance(v,list): out[k]=[(dump(x,depth+1,maxd) if isinstance(x,P.SdpStruct) else x) for x in v[:40]]
        elif isinstance(v,bytes):
            try: out[k]={"_parsed":dump(P.SdpStruct(v),depth+1,maxd)}
            except Exception: out[k]=v.hex()[:100]
        else: out[k]=v
    return out

def ts_hits(d,lo_y=2016,hi_y=2027):
    lo=datetime.datetime(lo_y,1,1).timestamp(); hi=datetime.datetime(hi_y,1,1).timestamp(); hits=[]
    def walk(o,p):
        if isinstance(o,dict):
            for k,v in o.items(): walk(v,f"{p}.{k}")
        elif isinstance(o,list):
            for i,v in enumerate(o): walk(v,f"{p}[{i}]")
        elif isinstance(o,int) and lo<=o<=hi:
            hits.append((p,o,datetime.datetime.fromtimestamp(o,datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")))
    walk(d,""); return hits

conn=P.GameConnection(KNOWN_IOS); conn.client_version="2.2.23.1235.1"; conn.channel="ios_usa"
conn.connect()
conn.send_data(1,P.SdpStruct({0:conn.device_id,1:f"gps_adid={conn.advertising_id}&android_id={conn.android_id}&device_unique_id={conn.imei_md5}",2:conn.client_version,3:conn.channel,4:"en"}))
# read outer, get field6 payload
s=conn.socket; buf=b""; dl=time.time()+6
outer=None
while time.time()<dl:
    d=s.recv(8192)
    if not d: break
    buf+=d
    if len(buf)>=4:
        fl=int.from_bytes(buf[:4],"big"); sz,ct=fl&16777215,fl>>24
        if len(buf)>=sz:
            outer=P.SdpStruct(P._decode(ct,buf[4:sz])); break
payload=outer.get(6) or outer.get(5)
login=P.SdpStruct(payload)
print("=== LOGIN PAYLOAD STRUCT ===")
print(json.dumps(dump(login),indent=1,ensure_ascii=False,default=str))
print("=== TS CANDIDATES 2016..2027 ===")
for p,v,h in ts_hits(login):
    print(f"{p} = {v} -> {h}")
conn.cleanup()
