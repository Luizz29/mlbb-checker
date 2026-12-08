#!/usr/bin/env python3
"""Check if login server sends a greeting before we send anything;
also try reading-then-login and multiple login hosts."""
import socket, time, sys
import mlbb_protocol as P

HOSTS = ["login.ml.youngjoygame.com", "global-login.ml.youngjoygame.com"]
PORT = 30021

def probe(host, send_login):
    try:
        s=socket.socket(); s.settimeout(4); s.connect((host,PORT)); s.settimeout(3)
        if not send_login:
            # just read greeting
            try:
                d=s.recv(8192)
                print(f"{host} READ-FIRST: {len(d)} bytes: {d[:60].hex()}")
            except socket.timeout:
                print(f"{host} READ-FIRST: no greeting (timeout)")
            s.close(); return
        # send login then read all
        c=P.GameConnection(P.generate_device_id("random")); c.client_version="2.2.23.1235.1"
        pkt=P._frame(1,1,P.SdpStruct({0:c.device_id,1:f"gps_adid={c.advertising_id}&android_id={c.android_id}&device_unique_id={c.imei_md5}",2:"2.2.23.1235.1",3:"and_usa",4:"en"}).data)
        s.send(pkt)
        buf=b""; dl=time.time()+4
        while time.time()<dl:
            try:
                d=s.recv(8192)
                if not d: break
                buf+=d
            except socket.timeout: break
        print(f"{host} LOGIN resp {len(buf)} bytes: {buf[:80].hex()}")
        s.close()
    except Exception as e:
        print(f"{host} EXC {e}")

for h in HOSTS:
    probe(h, False)
    probe(h, True)
