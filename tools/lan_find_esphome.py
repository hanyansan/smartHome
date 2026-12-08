#!/usr/bin/env python3
"""在局域网里找 ESPHome 设备（含本项目语音音箱）。

手段：
  1. mDNS 查询 _esphomelib._tcp.local / homeassistantvoice.local
  2. 读本机 ARP 表，按 MAC 匹配（说明书 MAC a4:cf:12:c6:a0:4e 或 Espressif OUI）

用法：
  py tools\\lan_find_esphome.py             # mDNS + 现有 ARP 表
  py tools\\lan_find_esphome.py --sweep     # 先 ping 扫网段（约 40s）再读 ARP

只用标准库。
"""

from __future__ import annotations

import argparse
import ipaddress
import re
import socket
import struct
import subprocess
import sys
import time

MDNS = ("224.0.0.251", 5353)
TARGET_MAC = "a4:cf:12:c6:a0:4e"
ESP_OUIS = {
    "a4:cf:12", "24:0a:c4", "24:62:ab", "2c:3a:e8", "30:ae:a4", "3c:61:05",
    "3c:71:bf", "4c:11:ae", "5c:cf:7f", "60:01:94", "68:c6:3a", "7c:9e:bd",
    "80:64:6f", "84:cc:a8", "84:f3:eb", "8c:aa:b5", "90:38:0c", "a0:20:a6",
    "a4:7b:9d", "a8:03:2a", "ac:67:b2", "b4:e6:2d", "b8:f0:09", "bc:dd:c2",
    "c4:4f:33", "c8:c9:a3", "cc:50:e3", "d8:a0:1d", "d8:bc:38", "dc:4f:22",
    "e0:98:06", "e8:68:e7", "e8:db:84", "ec:62:60", "f0:08:d1", "f4:cf:a2",
}


def enc_name(name: str) -> bytes:
    out = b""
    for label in name.split("."):
        if label:
            out += bytes([len(label)]) + label.encode("idna")
    return out + b"\x00"


def dec_name(data: bytes, offset: int) -> tuple[str, int]:
    labels, jumped, nxt = [], False, offset
    while offset < len(data):
        length = data[offset]
        if length == 0:
            if not jumped:
                nxt = offset + 1
            break
        if length & 0xC0 == 0xC0:
            if not jumped:
                nxt = offset + 2
            jumped = True
            offset = struct.unpack("!H", data[offset:offset + 2])[0] & 0x3FFF
            continue
        labels.append(data[offset + 1:offset + 1 + length].decode("utf-8", "replace"))
        offset += 1 + length
        if not jumped:
            nxt = offset
    return ".".join(labels), nxt



def mdns_query(names: list[str], timeout: float = 3.0) -> dict[str, list[str]]:
    """发一次 mDNS 查询，收集所有应答记录。"""
    answers: dict[str, list[str]] = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
    sock.settimeout(0.4)
    try:
        packet = struct.pack("!HHHHHH", 0, 0, len(names), 0, 0, 0)
        for name in names:
            packet += enc_name(name) + struct.pack("!HH", 12, 1)
        sock.sendto(packet, MDNS)
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                data, addr = sock.recvfrom(9000)
            except socket.timeout:
                continue
            try:
                for key, value in parse_mdns(data, addr[0]):
                    answers.setdefault(key, []).append(value)
            except Exception:
                pass
    finally:
        sock.close()
    return {k: sorted(set(v)) for k, v in answers.items()}


def parse_mdns(data: bytes, sender: str) -> list[tuple[str, str]]:
    if len(data) < 12:
        return []
    _, _, qd, an, ns, ar = struct.unpack("!HHHHHH", data[:12])
    offset = 12
    for _ in range(qd):
        _, offset = dec_name(data, offset)
        offset += 4
    out: list[tuple[str, str]] = []
    for _ in range(an + ns + ar):
        name, offset = dec_name(data, offset)
        rtype, _, _, rdlen = struct.unpack("!HHIH", data[offset:offset + 10])
        offset += 10
        rdata = data[offset:offset + rdlen]
        if rtype == 1 and rdlen == 4:
            value = socket.inet_ntoa(rdata)
        elif rtype == 12:
            value, _ = dec_name(data, offset)
        elif rtype == 16:
            value = rdata.decode("utf-8", "replace").strip("\x00")
        elif rtype == 33 and rdlen >= 6:
            port = struct.unpack("!H", rdata[4:6])[0]
            target, _ = dec_name(data, offset + 6)
            value = f"{target} port {port}"
        else:
            value = f"<type{rtype}>"
        out.append((name, value))
        out.append((f"_from[{sender}]", value))
        offset += rdlen
    return out


def arp_map() -> dict[str, str]:
    result = subprocess.run(["arp", "-a"], capture_output=True, text=True, errors="replace")
    mapping: dict[str, str] = {}
    for line in result.stdout.splitlines():
        match = re.match(r"\s*(\d+\.\d+\.\d+\.\d+)\s+([0-9a-f-]{17})", line, re.I)
        if match:
            mapping[match.group(1)] = match.group(2).lower().replace("-", ":")
    return mapping


def detect_subnet() -> str:
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-NetRoute -DestinationPrefix 0.0.0.0/0 | "
         "Sort-Object RouteMetric | Select-Object -First 1).NextHop"],
        capture_output=True, text=True, errors="replace",
    )
    try:
        return ".".join(result.stdout.strip().split(".")[:3])
    except Exception:
        return "192.168.1"


def sweep(subnet: str, timeout_ms: int = 120) -> None:
    print(f"ping 扫描 {subnet}.1-254（每个 {timeout_ms} ms，约 40 秒）...")
    for i in range(1, 255):
        subprocess.run(["ping", "-n", "1", "-w", str(timeout_ms), f"{subnet}.{i}"],
                       capture_output=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="局域网查找 ESPHome 设备")
    parser.add_argument("--sweep", action="store_true", help="先 ping 扫网段再读 ARP")
    parser.add_argument("--subnet", help="网段前三段，如 192.168.31")
    parser.add_argument("--timeout", type=float, default=3.0, help="mDNS 等待秒数")
    args = parser.parse_args()

    print("=== 本机 ===")
    for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
        print(f"  {info[4][0]}")

    subnet = args.subnet or detect_subnet()

    print("\n=== 1) mDNS ===")
    names = ["_esphomelib._tcp.local", "_esphome._tcp.local",
             "homeassistantvoice.local", "_http._tcp.local"]
    found = mdns_query(names, args.timeout)
    hits = {k: v for k, v in found.items()
            if re.search(r"esphome|homeassistantvoice", k, re.I)}
    if hits:
        for key, values in sorted(hits.items()):
            for value in values:
                print(f"  {key} = {value}")
    else:
        print("  无 mDNS 响应（设备未联网 / AP 隔离 / 防火墙）")

    if args.sweep:
        print()
        sweep(subnet)

    print("\n=== 2) ARP 表里的 ESP 设备 ===")
    mapping = arp_map()
    count = 0
    for ip, mac in sorted(mapping.items(), key=lambda kv: ipaddress.ip_address(kv[0])):
        if mac == TARGET_MAC:
            print(f"  * {ip}  {mac}  <= 说明书 MAC（语音音箱）")
            count += 1
        elif mac[:8] in ESP_OUIS:
            print(f"  - {ip}  {mac}  (Espressif)")
            count += 1
    if not count:
        print("  无（加 --sweep 先扫一遍）")

    print(f"\nARP 共 {len(mapping)} 条记录。拿到 IP 后可试 http://<ip>/ 看 ESPHome Web UI。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

