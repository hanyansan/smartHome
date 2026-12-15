#!/usr/bin/env python3
"""语音栈一键自检（2026-12-13）—— 只读，不改任何东西。

对应 docs/VOICE_STACK.md §5 的验收判据，逐项打出来：
  A 端口（piper 10200 / whisper 10300 / HA 8123）
  B TTS 合成（实际问 piper 要一段音频，报 bytes/秒/峰值）
  C KWS 依赖（3.13 venv 有没有 sherpa-onnx、模型与词表在不在）
  E 卫星配置与日志尾
  F 家居链路（Clash 7897 / HA REST / 32 个灯 / 只读对话查询）

用法：
    py tools\\voice_check.py
"""

from __future__ import annotations

import json
import os
import pathlib
import socket
import subprocess
import sys
import urllib.request

REPO = pathlib.Path(__file__).resolve().parent.parent
PC_VOICE = REPO / "services" / "pc-voice"
VENV_PY = PC_VOICE / ".venv" / "Scripts" / "python.exe"
MODEL_DIR = PC_VOICE / "models" / "kws"
LOG = REPO / "logs" / "pc-voice.log"
HA_BASE = "http://127.0.0.1:8123"
HA_HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))

OK, BAD, WARN = "[ok]  ", "[FAIL]", "[--]  "


def port_open(port: int, timeout: float = 1.5) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def get_ha_token() -> str | None:
    """只取 token，不打印；先环境变量，再 HKCU\\Environment。"""
    token = os.environ.get("HA_TOKEN")
    if token:
        return token
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, "HA_TOKEN")
            return value or None
    except (ImportError, OSError):
        return None


def ha_request(path: str, token: str, payload: dict | None = None, timeout: float = 20.0):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        HA_BASE + path,
        data=data,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST" if data is not None else "GET",
    )
    with HA_HTTP.open(req, timeout=timeout) as resp:
        return json.load(resp)


def ha_conversation(text: str, token: str) -> str:
    data = ha_request(
        "/api/services/conversation/process?return_response",
        token,
        {"text": text, "language": "zh-CN"},
    )
    try:
        return data["service_response"]["response"]["speech"]["plain"]["speech"]
    except (KeyError, TypeError):
        return json.dumps(data, ensure_ascii=False)[:200]


def check_ports() -> dict:
    print("A. 端口")
    state = {}
    for name, port in (("piper", 10200), ("whisper", 10300), ("homeassistant", 8123)):
        state[name] = port_open(port)
        print(f"  {OK if state[name] else WARN} {name:<14} 127.0.0.1:{port}")
    return state


def check_tts() -> bool:
    print("B. TTS 合成（piper，问一段音频）")
    sys.path.insert(0, str(PC_VOICE))
    try:
        from wyoming_tts import WyomingTts
    except Exception as exc:  # pragma: no cover
        print(f"  {BAD} 导入 wyoming_tts 失败：{exc}")
        return False
    client = WyomingTts()
    try:
        pcm, rate = client.synthesize("书房灯已打开")
    except Exception as exc:
        print(f"  {WARN} piper 不可用：{exc}")
        return False
    finally:
        client.close()
    import array

    samples = array.array("h")
    samples.frombytes(pcm)
    peak = max((abs(v) for v in samples), default=0) / 32768.0
    seconds = len(pcm) / 2 / max(rate, 1)
    good = seconds > 0.8 and peak > 0.05
    print(f"  {OK if good else BAD} bytes={len(pcm)} rate={rate} seconds={seconds:.2f} peak={peak:.3f}")
    print(f"        （判据：> 0.8 s 且峰值 > 0.05）")
    return good


def check_kws() -> bool:
    print("C. KWS 依赖")
    good = True
    if VENV_PY.exists():
        print(f"  {OK} venv：{VENV_PY}")
    else:
        print(f"  {WARN} 没有 venv（services\\pc-voice\\.venv）")
        good = False
    py = str(VENV_PY) if VENV_PY.exists() else sys.executable
    try:
        out = subprocess.run(
            [py, "-c", "import sherpa_onnx, sys; print(sherpa_onnx.__version__ if hasattr(sherpa_onnx,'__version__') else 'ok')"],
            capture_output=True, text=True, timeout=60,
        )
        if out.returncode == 0:
            print(f"  {OK} sherpa-onnx：{out.stdout.strip()}")
        else:
            print(f"  {WARN} 没装 sherpa-onnx（{out.stderr.strip().splitlines()[-1] if out.stderr.strip() else 'import 失败'}）")
            good = False
    except Exception as exc:
        print(f"  {WARN} 检查 sherpa 失败：{exc}")
        good = False

    files = sorted(MODEL_DIR.glob("*")) if MODEL_DIR.exists() else []
    needed = ("tokens.txt", "keywords.txt")
    has_enc = any(p.name.startswith("encoder") and p.suffix == ".onnx" for p in files)
    has_dec = any(p.name.startswith("decoder") and p.suffix == ".onnx" for p in files)
    has_join = any(p.name.startswith("joiner") and p.suffix == ".onnx" for p in files)
    missing = [n for n in needed if not (MODEL_DIR / n).exists()]
    if has_enc and has_dec and has_join and not missing:
        print(f"  {OK} 模型目录：{MODEL_DIR}（{len(files)} 个文件）")
    else:
        print(f"  {WARN} 模型不全：encoder={has_enc} decoder={has_dec} joiner={has_join} 缺={missing}")
        good = False
    return good


def check_config() -> None:
    print("E. 卫星配置与日志")
    cfg_path = PC_VOICE / "config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"  {WARN} 读不到 config.json：{exc}")
        cfg = {}
    print(f"      唤醒词={cfg.get('wake_word')} 播报={cfg.get('speak')} tts_port={cfg.get('tts_port')}")
    if LOG.exists():
        lines = LOG.read_text(encoding="utf-8", errors="replace").splitlines()
        print(f"  {OK} 日志 {LOG}（{len(lines)} 行）最后 3 行：")
        for line in lines[-3:]:
            print("       " + line[:110])
    else:
        print(f"  {WARN} 还没有日志：{LOG}")


def check_home() -> bool:
    print("F. 家居/灯光链路")
    ok = True
    clash = port_open(7897)
    print(f"  {OK if clash else BAD} clash          127.0.0.1:7897")
    if not clash:
        print("        Clash Verge 没开：容器到小米云会断，灯会陆续 unavailable")
        ok = False

    token = get_ha_token()
    if not token:
        print(f"  {WARN} 没找到 HA_TOKEN（环境变量/用户环境）；跳过 HA 检查")
        return False
    try:
        states = ha_request("/api/states", token)
    except Exception as exc:
        print(f"  {BAD} HA REST /api/states 失败：{exc}")
        return False

    lights = [s for s in states if str(s.get("entity_id", "")).startswith("light.")]
    unavailable = [s for s in lights if s.get("state") == "unavailable"]
    counts: dict[str, int] = {}
    for state in lights:
        key = str(state.get("state"))
        counts[key] = counts.get(key, 0) + 1
    summary = " ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    if not lights:
        print(f"  {BAD} /api/states 里没有 light.* 实体")
        ok = False
    elif unavailable:
        names = []
        for item in unavailable[:5]:
            attrs = item.get("attributes") or {}
            names.append(str(attrs.get("friendly_name") or item.get("entity_id")))
        more = "…" if len(unavailable) > 5 else ""
        print(f"  {BAD} light.* {len(lights)} 个，unavailable={len(unavailable)}（{', '.join(names)}{more}）")
        ok = False
    else:
        print(f"  {OK} light.* {len(lights)} 个：{summary}")

    try:
        reply = ha_conversation("书房灯现在多亮", token)
        bad = any(word in reply for word in ("抱歉", "找不到", "无法理解"))
        print(f"  {OK if not bad else BAD} 只读查询「书房灯现在多亮」→ {reply[:120]}")
        if bad:
            ok = False
    except Exception as exc:
        print(f"  {BAD} HA conversation 查询失败：{exc}")
        ok = False
    return ok


def main() -> int:
    print("=== 语音栈自检（只读）===")
    check_ports()
    tts_ok = check_tts()
    kws_ok = check_kws()
    check_config()
    home_ok = check_home()
    print()
    print(f"结论：TTS {'可用' if tts_ok else '不可用'}；KWS {'就绪' if kws_ok else '未就绪'}；"
          f"家居链路 {'正常' if home_ok else '有异常'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
