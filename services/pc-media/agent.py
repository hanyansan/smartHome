#!/usr/bin/env python3
"""PC 侧媒体控制代理（语音项目用）。

为什么要这个东西：
    Home Assistant 跑在 Docker 容器里，**执行不了 PC 上的脚本**，也无法把按键送进
    交互桌面。所以反过来：本代理**主动轮询 HA**，看到"指令脚本"被触发（last_triggered
    变化）就用 ctypes 发系统媒体键（VK_MEDIA_*）。

为什么只轮询 3 个单实体，而不是 /api/states：
    2026-12-13 实测：全量 /api/states = 275,689 B，单实体 = 462 B。每 0.5 秒拉全量
    约 540 KB/s，纯浪费；只取这 3 个约 2.8 KB/s（少 190 倍）。
    并用 http.client 复用同一条 TCP 连接，不再每次握手。

前置：
    - HA 的 scripts.yaml 里有 pc_play_pause / pc_next / pc_prev 三条信箱脚本
    - 环境变量 HA_TOKEN（用户级 setx 设置的即可）
    - **必须由用户在自己的终端里启动**（沙箱里注入按键无效，2026-12-13 实测）

用法：
    py services/pc-media/agent.py    # 无参数即启动；Ctrl+C 结束
    日志行（ASCII，避免 GBK 控制台乱码）：
     18:20:01 trigger pc_play_pause -> VK 0xB3

只用标准库。
"""

from __future__ import annotations

import ctypes
import http.client
import json
import os
import sys
import time
import urllib.parse

HA_URL = os.environ.get("HA_URL", "http://127.0.0.1:8123").rstrip("/")
POLL_SECONDS = 0.4
KEYEVENTF_KEYUP = 0x0002

# VK_MEDIA_PLAY_PAUSE / NEXT / PREV ；VK_VOLUME_UP / DOWN
WATCH = {
    "script.pc_play_pause": 0xB3,
    "script.pc_next": 0xB0,
    "script.pc_prev": 0xB1,
    "script.pc_volume_up": 0xAF,
    "script.pc_volume_down": 0xAE,
}

user32 = ctypes.windll.user32


def get_token() -> str | None:
    """先读进程环境变量；没有就读用户级环境变量（setx 写的那份）。"""
    token = os.environ.get("HA_TOKEN")
    if token:
        return token
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, "HA_TOKEN")
            return value or None
    except OSError:
        return None


class HaClient:
    """复用一条 TCP 连接，只取关心的几个实体。"""

    def __init__(self, base_url: str, token: str) -> None:
        parts = urllib.parse.urlsplit(base_url)
        self.host = parts.hostname or "127.0.0.1"
        self.port = parts.port or 80
        self.token = token
        self.conn: http.client.HTTPConnection | None = None

    def _connect(self) -> http.client.HTTPConnection:
        if self.conn is None:
            self.conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        return self.conn

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def last_triggered(self, entity: str) -> str | None:
        conn = self._connect()
        try:
            conn.request("GET", f"/api/states/{entity}",
                         headers={"Authorization": f"Bearer {self.token}"})
            resp = conn.getresponse()
            body = resp.read()
        except (OSError, http.client.HTTPException):
            self.close()
            raise
        if resp.status != 200:
            raise OSError(f"HTTP {resp.status} for {entity}")
        data = json.loads(body)
        return data.get("attributes", {}).get("last_triggered")

    def snapshot(self) -> dict[str, str | None]:
        return {entity: self.last_triggered(entity) for entity in WATCH}


def send_media_key(vk: int) -> None:
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.06)
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def main() -> int:
    token = get_token()
    if not token:
        print("ERROR: HA_TOKEN not found (env or HKCU\\Environment)")
        return 1

    client = HaClient(HA_URL, token)
    try:
        prev = client.snapshot()
    except (OSError, http.client.HTTPException) as exc:
        print(f"ERROR: cannot reach HA at {HA_URL}: {exc}")
        return 1

    print(f"watching {HA_URL} for {len(WATCH)} trigger scripts, poll {POLL_SECONDS}s")
    for entity in sorted(prev):
        print(f"  {entity} last_triggered={prev[entity]}")
    print("-" * 60)

    while True:
        try:
            time.sleep(POLL_SECONDS)
            cur = client.snapshot()
        except (OSError, http.client.HTTPException) as exc:
            print(f"poll failed, retry: {exc}")
            client.close()
            time.sleep(1.0)
            continue

        for entity, vk in WATCH.items():
            old, new = prev.get(entity), cur.get(entity)
            if new and new != old:
                send_media_key(vk)
                print(f"{time.strftime('%H:%M:%S')} trigger {entity.split('.')[-1]}"
                      f" -> VK 0x{vk:02X}")
        prev = cur


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nstopped")
        sys.exit(0)
