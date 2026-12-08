#!/usr/bin/env python3
"""扫本机 ARP 表里的所有主机，找出开放指定端口的那台。

用途：定位 ESPHome 语音音箱（6053 = ESPHome API，80 = Web UI），
以及确认局域网里是否已有别的机器在跑 Home Assistant（8123）。

用法：
  py tools\\port_scan.py                    # 默认扫 6053,80,8123
  py tools\\port_scan.py -p 6053 -t 0.4
  py tools\\port_scan.py --arp              # 只打印 ARP 表
"""

from __future__ import annotations

import argparse
import re
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

DEFAULT_PORTS = (6053, 80, 8123)


def arp_hosts() -> list[tuple[str, str]]:
    out = subprocess.run(["arp", "-a"], capture_output=True, text=True, errors="replace")
    rows: list[tuple[str, str]] = []
    for line in out.stdout.splitlines():
        match = re.match(r"\s*(\d+\.\d+\.\d+\.\d+)\s+([0-9a-f-]{17})", line, re.I)
        if match:
            rows.append((match.group(1), match.group(2).lower()))
    return rows


def probe(ip: str, port: int, timeout: float) -> bool:
    sock = socket.socket()
    sock.settimeout(timeout)
    try:
        sock.connect((ip, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def ping(ip: str, timeout_ms: int = 150) -> bool:
    return subprocess.run(
        ["ping", "-n", "1", "-w", str(timeout_ms), ip],
        capture_output=True,
    ).returncode == 0


def discover(subnet: str) -> int:
    """并发 ping 整个 /24，让 ARP 表填满，返回在线台数。"""
    targets = [f"{subnet}.{i}" for i in range(1, 255)]
    with ThreadPoolExecutor(max_workers=128) as pool:
        alive = list(pool.map(ping, targets))
    print(f"ping {subnet}.1-254：在线 {sum(alive)} 台")
    return sum(alive)


def main() -> int:
    parser = argparse.ArgumentParser(description="扫描 ARP 主机端口")
    parser.add_argument("-p", "--ports", default=",".join(str(p) for p in DEFAULT_PORTS))
    parser.add_argument("-t", "--timeout", type=float, default=0.3)
    parser.add_argument("--arp", action="store_true", help="只列 ARP 表")
    parser.add_argument("--discover", metavar="SUBNET",
                        help="先并发 ping 整个网段，如 192.168.31")
    args = parser.parse_args()

    if args.discover:
        discover(args.discover)

    hosts = arp_hosts()
    if args.arp:
        for ip, mac in hosts:
            print(f"{ip:16} {mac}")
        return 0

    ports = [int(p) for p in args.ports.split(",") if p.strip()]
    print(f"ARP 共 {len(hosts)} 台主机，扫描端口 {ports}（超时 {args.timeout}s）...\n")

    tasks = [(ip, mac, port) for ip, mac in hosts for port in ports]
    with ThreadPoolExecutor(max_workers=64) as pool:
        results = list(pool.map(lambda t: probe(t[0], t[2], args.timeout), tasks))

    hits = [(t[0], t[1], t[2]) for t, ok in zip(tasks, results) if ok]
    if not hits:
        print("没有主机开放这些端口。")
    for ip, mac, port in sorted(hits, key=lambda h: (h[0].split(".")[-1].zfill(3), h[2])):
        label = {6053: "ESPHome API", 80: "HTTP", 8123: "Home Assistant"}.get(port, "")
        print(f"  {ip:16} {mac:18} :{port:<5} {label}")
    print("\n提示：ESPHome 设备的 MAC 通常是 a4:cf:12 / 84:0d:8e / 08:b6:1f（Espressif）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
