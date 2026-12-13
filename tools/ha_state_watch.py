"""盯住 HA 里某些实体的状态变化，用来"学习"语音模块到底发出了什么值。

只依赖标准库：轮询 REST API /api/states，比较前后快照，打印变化。

用法：
    setx HA_TOKEN "eyJ..."                     # HA → 用户 → 安全 → 长期访问令牌
    py tools/ha_state_watch.py --match voice    # 只看实体名含 voice 的
    py tools/ha_state_watch.py --match .        # 全部实体（噪声大）
    py tools/ha_state_watch.py --match voice --interval 0.3

典型场景：对着 Wi-Fi 语音控制器说一句口令，观察
`sensor.xxx_ha_voice_string` 从旧值变成什么，再把那个值写进自动化。
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request


def fetch(base_url: str, token: str, timeout: float = 5.0) -> dict:
    req = urllib.request.Request(
        base_url.rstrip("/") + "/api/states",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return {s["entity_id"]: s["state"] for s in json.load(resp)}


def main() -> int:
    ap = argparse.ArgumentParser(description="轮询 HA 实体状态并打印变化")
    ap.add_argument("--base-url", default=os.environ.get("HA_URL", "http://localhost:8123"))
    ap.add_argument("--token", default=os.environ.get("HA_TOKEN"))
    # 默认值：既能匹配旧的 *_ha_voice_string，也能匹配本项目的 *_voice_command_string
    ap.add_argument("--match", default="voice|shuangxiangyuyin",
                    help="entity_id 正则，默认 voice|shuangxiangyuyin")
    ap.add_argument("--interval", type=float, default=0.5, help="轮询间隔秒，默认 0.5")
    args = ap.parse_args()

    if not args.token:
        print("请先设置环境变量 HA_TOKEN（HA → 左下角用户 → 长期访问令牌）")
        return 1

    try:
        pattern = re.compile(args.match, re.I)
    except re.error as exc:
        print(f"--match 不是合法正则：{exc}")
        return 1

    print(f"监听 {args.base_url} 中匹配 /{args.match}/ 的实体，Ctrl+C 结束")
    try:
        prev = fetch(args.base_url, args.token)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"无法连接 HA：{exc}")
        return 1

    watched = sorted(e for e in prev if pattern.search(e) and not e.startswith("automation."))
    if watched:
        print("匹配到 " + str(len(watched)) + " 个实体：")
        for e in watched:
            print(f"  {e} = {prev[e]}")
    else:
        print("当前没有匹配的实体（设备还没上线？）")
    print("-" * 60)

    try:
        while True:
            time.sleep(args.interval)
            try:
                cur = fetch(args.base_url, args.token)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                print(f"轮询失败，稍后重试：{exc}")
                continue
            for entity in sorted(set(prev) | set(cur)):
                if not pattern.search(entity):
                    continue
                old, new = prev.get(entity), cur.get(entity)
                if old != new:
                    print(f"{time.strftime('%H:%M:%S')}  {entity}\n    旧值: {old!r}\n    新值: {new!r}")
            prev = cur
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
