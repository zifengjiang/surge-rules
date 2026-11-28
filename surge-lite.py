#!/usr/bin/env python3
"""Minimal Surge controller client (Controller Protocol 45).

Surge's iOS/macOS app speaks a line-delimited JSON protocol on port 6170:

    -> <password>\\r\\n
    <- {"result":"Welcome to Surge CLI", ...}\\r\\n
    -> {"argv":["status"]}\\r\\n
    <- {...}\\r\\n

`profile section set` carries the section text base64-encoded inside argv.
This script wraps that so any platform with python3 can drive a Surge instance.

Usage:
    export SURGE_PASSWORD=...            # controller password
    ./surge-lite.py --host 192.168.31.75:6170 status
    ./surge-lite.py --host .:6170 rule match example.com
    ./surge-lite.py --host .:6170 --raw profile section list
    ./surge-lite.py --host .:6170 --raw profile section get Host > h.json
    ./surge-lite.py --host .:6170 profile section set Host h.conf [revision]
    ./surge-lite.py --host .:6170 reload

`--raw` prints the server's JSON verbatim; without it, a plain `result`
string is printed as-is and everything else is pretty-printed JSON.
"""
import argparse
import base64
import json
import os
import socket
import sys


def read_line(sock, limit=64 * 1024 * 1024):
    buf = b""
    while not buf.endswith(b"\n"):
        chunk = sock.recv(65536)
        if not chunk:
            break
        buf += chunk
        if len(buf) > limit:
            raise RuntimeError("response too large")
    return buf


def request(host, port, password, argv, timeout=60):
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.sendall(password.encode() + b"\r\n")
        hello = json.loads(read_line(sock).decode("utf-8", "replace"))
        if "result" not in hello:
            raise RuntimeError("auth failed: %s" % hello)
        sock.sendall(json.dumps({"argv": argv}, ensure_ascii=False).encode() + b"\r\n")
        raw = read_line(sock)
    return json.loads(raw.decode("utf-8", "replace"))


def main():
    ap = argparse.ArgumentParser(description="Surge controller client (protocol 45)")
    ap.add_argument("--host", default="127.0.0.1:6170", help="host:port (default 127.0.0.1:6170)")
    ap.add_argument("--password", default=os.environ.get("SURGE_PASSWORD"))
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args()

    if not args.cmd:
        ap.error("no command given")
    if not args.password:
        ap.error("set SURGE_PASSWORD or pass --password")

    host, _, port = args.host.partition(":")
    port = int(port or 6170)

    argv = args.cmd
    # profile section set <name> <file> [revision]  ->  base64 the file
    if len(argv) >= 5 and argv[:3] == ["profile", "section", "set"]:
        name, path = argv[3], argv[4]
        with open(path, "rb") as fh:
            payload = base64.b64encode(fh.read()).decode()
        argv = argv[:3] + [name, payload] + argv[5:]

    try:
        res = request(host, port, args.password, argv, timeout=args.timeout)
    except (OSError, RuntimeError) as exc:
        print("Error:", exc, file=sys.stderr)
        return 2

    if args.raw:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if isinstance(res.get("result"), str):
        print(res["result"])
        return 0
    if "error" in res:
        print("Error:", res["error"], file=sys.stderr)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
