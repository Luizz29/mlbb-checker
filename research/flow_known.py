#!/usr/bin/env python3
"""Full flow with a KNOWN-REGISTERED device id: login -> game server -> search player.
Dump raw player struct + timestamp candidates to locate the creation-date field."""
import json, sys, time, datetime
import mlbb_protocol as P

KNOWN_IOS = "ios_4C36ED29-F890-405A-B338-3EEC8E5438BFB"
TARGET = int(sys.argv[1]) if len(sys.argv) > 1 else 96505358

def dump(s, depth=0, maxd=5):
    if depth > maxd: return "<deep>"
    out={}
    for k,v in s.items():
        if isinstance(v,P.SdpStruct): out[k]=dump(v,depth+1,maxd)
        elif isinstance(v,dict): out[k]={kk:(dump(vv,depth+1,maxd) if isinstance(vv,P.SdpStruct) else vv) for kk,vv in v.items()}
        elif isinstance(v,list): out[k]=[(dump(x,depth+1,maxd) if isinstance(x,P.SdpStruct) else x) for x in v[:30]]
        elif isinstance(v,bytes): out[k]=v.hex()[:80]
        else: out[k]=v
    return out

def ts_hits(d):
    now=time.time(); lo=datetime.datetime(2016,1,1).timestamp(); hits=[]
    def walk(o,p):
        if isinstance(o,dict):
            for k,v in o.items(): walk(v,f"{p}.{k}")
        elif isinstance(o,list):
            for i,v in enumerate(o): walk(v,f"{p}[{i}]")
        elif isinstance(o,int) and lo<=o<=now:
            hits.append((p,o,datetime.datetime.fromtimestamp(o,datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")))
    walk(d,""); return hits

conn=P.GameConnection(KNOWN_IOS)
conn.client_version="2.2.23.1235.1"
conn.channel="ios_usa"
conn.connect()
ok=conn.login_to_login_server()
print("[login] ok=",ok,"aid=",conn.account_id,"zone=",conn.zone_id,"skey=",str(conn.session_key)[:30],"ban=",conn.ban_status, file=sys.stderr)
if not ok or not conn.account_id:
    print("LOGIN FAILED/NO ACCOUNT"); sys.exit(1)
if not conn.get_game_server():
    print("GET GS FAILED"); sys.exit(1)
print("[gs]",conn.game_server_host,conn.game_server_port, file=sys.stderr)
if not conn.connect_to_game_server():
    print("GS HANDSHAKE FAILED"); sys.exit(1)
print("[gs] handshake ok", file=sys.stderr)
res=conn.lookup_player(TARGET)
conn.cleanup()
if not res:
    print("LOOKUP NONE"); sys.exit(1)
d=dump(res)
print("=== RAW PLAYER STRUCT ===")
print(json.dumps(d,indent=1,ensure_ascii=False,default=str))
print("=== TIMESTAMP CANDIDATES (2016..now) ===")
for p,v,h in ts_hits(d):
    print(f"{p} = {v}  -> {h}")
