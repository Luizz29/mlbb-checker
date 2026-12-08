#!/usr/bin/env python3
"""Login as user (known device), search a DIFFERENT account, dump full raw incl bytes.
Look for device_id strings and creation-era timestamps for the OTHER account."""
import json, sys, time, datetime, re
import mlbb_protocol as P

KNOWN_IOS="ios_4C36ED29-F890-405A-B338-3EEC8E5438BFB"
OTHER=int(sys.argv[1]) if len(sys.argv)>1 else 688700997

def dump(s,depth=0,maxd=7):
    if depth>maxd: return "<deep>"
    out={}
    for k,v in s.items():
        if isinstance(v,P.SdpStruct): out[k]=dump(v,depth+1,maxd)
        elif isinstance(v,dict): out[k]={kk:(dump(vv,depth+1,maxd) if isinstance(vv,P.SdpStruct) else vv) for kk,vv in v.items()}
        elif isinstance(v,list): out[k]=[(dump(x,depth+1,maxd) if isinstance(x,P.SdpStruct) else x) for x in v[:50]]
        elif isinstance(v,bytes):
            txt=v.decode('latin-1')
            if re.search(r'(ios_|and_|[0-9a-f]{8}-[0-9a-f]{4})',txt,re.I):
                out[k]={"_str":txt[:200]}
            else:
                try: out[k]={"_parsed":dump(P.SdpStruct(v),depth+1,maxd)}
                except Exception: out[k]=v.hex()[:120]
        else: out[k]=v
    return out

conn=P.GameConnection(KNOWN_IOS); conn.client_version="2.2.23.1235.1"; conn.channel="ios_usa"
conn.connect()
assert conn.login_to_login_server(), "login fail"
print("[login] aid",conn.account_id, file=sys.stderr)
assert conn.get_game_server(), "gs fail"
assert conn.connect_to_game_server(), "handshake fail"
res=conn.lookup_player(OTHER)
conn.cleanup()
if not res:
    print("LOOKUP NONE for",OTHER); sys.exit(1)
d=dump(res)
print("=== SEARCH OTHER ACCOUNT",OTHER,"===")
print(json.dumps(d,indent=1,ensure_ascii=False,default=str))
# scan for creation-era ts and device strings
flat=json.dumps(d,default=str)
print("=== device-id mentions ===", re.findall(r'(ios_[0-9A-Fa-f-]+|and_[0-9a-f]+)',flat)[:5])
now=time.time(); lo=datetime.datetime(2016,1,1).timestamp(); hi=datetime.datetime(2020,1,1).timestamp()
hits=[]
def walk(o,p):
    if isinstance(o,dict):
        for k,v in o.items(): walk(v,f"{p}.{k}")
    elif isinstance(o,list):
        for i,v in enumerate(o): walk(v,f"{p}[{i}]")
    elif isinstance(o,int) and lo<=o<=hi:
        hits.append((p,o,datetime.datetime.fromtimestamp(o,datetime.timezone.utc).strftime("%Y-%m-%d")))
walk(d,"")
print("=== 2016..2020 ts ===", hits)
