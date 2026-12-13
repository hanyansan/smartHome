#!/usr/bin/env python3
"""语音栈一键自检（2026-12-13）—— 只读，不改任何东西。

对应 docs/VOICE_STACK.md §5 的验收判据，逐项打出来：
  A 端口（piper 10200 / whisper 10300 / HA 8123）
  B TTS 合成（实际问 piper 要一段音频，报 bytes/秒/峰值）
  C KWS 依赖（3.13 venv 有没有 sherpa-onnx、模型与词表在不在）
  D KWS 离线命中率（调用 venv 里的 kws_sherpa.py 跑 templates / negatives）
  E 卫星配置与日志尾

用法：
    py tools\\voice_check.py            # A B C E
    py tools\\voice_check.py --offline  # 再加 D（会跑几十秒）
"""

from __future__ import annotations

import argparse
import json
import pathlib
import socket
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
PC_VOICE = REPO / "services" / "pc-voice"
VENV_PY = PC_VOICE / ".venv" / "Scripts" / "python.exe"
MODEL_DIR = PC_VOICE / "models" / "kws"
LOG = REPO / "logs" / "pc-voice.log"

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


def check_offline() -> bool:
    print("D. KWS 离线命中率（真唤醒 / 负样本）")
    py = str(VENV_PY) if VENV_PY.exists() else sys.executable
    ok = True
    for sub in ("templates", "negatives"):
        directory = PC_VOICE / sub
        if not directory.exists():
            print(f"  {WARN} {sub}\\ 不存在，跳过")
            ok = False
            continue
        out = subprocess.run(
            [py, str(PC_VOICE / "kws_sherpa.py"), "--model-dir", str(MODEL_DIR), "--test-dir", str(directory)],
            capture_output=True, text=True, timeout=600, cwd=str(PC_VOICE),
        )
        tail = [line for line in out.stdout.strip().splitlines() if line.strip()]
        if out.returncode == 0 and tail:
            print(f"  {OK if '(0/' not in tail[-1] or sub == 'templates' else WARN} {tail[-1]}")
        else:
            msg = (out.stderr.strip().splitlines() or ["(没有输出)"])[-1]
            print(f"  {WARN} {sub}: {msg}")
            ok = False
    return ok


def check_config() -> None:
    print("E. 卫星配置与日志")
    cfg_path = PC_VOICE / "config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"  {WARN} 读不到 config.json：{exc}")
        cfg = {}
    print(f"      唤醒词={cfg.get('wake_word')} 阈值={cfg.get('threshold')} 软门={cfg.get('gate_threshold')} "
          f"引擎={cfg.get('wake_engine', 'dtw')} 播报={cfg.get('speak')} tts_port={cfg.get('tts_port')}")
    if LOG.exists():
        lines = LOG.read_text(encoding="utf-8", errors="replace").splitlines()
        print(f"  {OK} 日志 {LOG}（{len(lines)} 行）最后 3 行：")
        for line in lines[-3:]:
            print("       " + line[:110])
    else:
        print(f"  {WARN} 还没有日志：{LOG}")


def main() -> int:
    parser = argparse.ArgumentParser(description="语音栈自检")
    parser.add_argument("--offline", action="store_true", help="加跑 KWS 离线命中率（慢）")
    args = parser.parse_args()

    print("=== 语音栈自检（只读）===")
    check_ports()
    tts_ok = check_tts()
    kws_ok = check_kws()
    if args.offline:
        check_offline()
    check_config()
    print()
    print(f"结论：TTS {'可用' if tts_ok else '不可用'}；KWS {'就绪' if kws_ok else '未就绪'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
