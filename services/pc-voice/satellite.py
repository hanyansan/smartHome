#!/usr/bin/env python3
"""PC 语音卫星：常听 → 唤醒词 → 录一句话 → Whisper 转文字 → 交给 HA。

设计（2026-12-13）：
  1) 麦克风常听，只做「能量 + DTW 模板」判断，音频不上传、不转写
  2) 命中唤醒词 → 响一声提示音 → 录你说的那句话（静音自动停）
  3) 那句话送本地 Whisper（wyoming）转文字
  4) 文字（去掉唤醒词）POST 给 HA 的 conversation/process，由 HA 判断该做什么
     —— 以后要接 DSH，只改 send_to_ha() 这一处

  软门（2026-12-13 加）：DTW 距离在 (阈值, 软门上限] 之间时，用 Whisper 复核这段音频里
  有没有「豆」——有才唤醒。硬门不可行：孤立短片段 whisper 只有 6/10 听得出（实测），
  会丢掉 40% 的正常唤醒；软门只影响边缘那 0.04 的窄带。

用法：
    py satellite.py                # 常驻：喊「小豆豆」→ 说命令
    py satellite.py --once         # 只跑一轮（测试用）
    py satellite.py --threshold 0.62

依赖：numpy、sounddevice（已装）；HA_TOKEN 需在用户环境变量里。
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

import numpy as np

import kws

HERE = pathlib.Path(__file__).resolve().parent
SR = kws.SR
BLOCK = int(0.03 * SR)          # 30 ms 一块
SPEECH_RMS_FLOOR = 0.012        # 低于它当静音（自适应噪声会再抬）
SILENCE_TO_STOP = 0.70          # 说完后静音多久算一句结束
MAX_UTTERANCE = 5.0             # 单句最长 5 秒
WAKE_TIMEOUT = 6.0              # 唤醒后等你开口的时间
PREBUFFER_SEC = 1.0             # sherpa 唤醒时回填的预缓冲（"连说"要用）
# 唤醒词是「小豆豆」（2026-12-13 换）；长词优先剥，后面是 STT 常见同音误写
WAKE_WORDS = ("小豆豆", "豆豆", "兜兜", "逗逗")
# 软门复核用的字：whisper 对 0.4 s 孤立片段常只吐出「豆豆」或整段听错，
# 所以只检查有没有这个字，不要求整词
WAKE_TEXT_HINTS = ("豆", "兜", "逗")


# ------------------------------------------------------------------ HA 调用
def get_token() -> str | None:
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


def send_to_ha(text: str, token: str, base: str = "http://127.0.0.1:8123") -> str:
    """把一句话交给 HA Assist 判断并执行，返回 HA 的回应文字。

    以后要接 DSH：把这里的 URL/载荷换成 DSH 的桥即可，其余代码不用动。
    """
    payload = json.dumps({"text": text, "language": "zh-CN"}).encode("utf-8")
    req = urllib.request.Request(
        base.rstrip("/") + "/api/services/conversation/process?return_response",
        data=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    try:
        return data["service_response"]["response"]["speech"]["plain"]["speech"]
    except (KeyError, TypeError):
        return json.dumps(data, ensure_ascii=False)[:200]


# ------------------------------------------------------------------ 录音工具
def beep(ok: bool = True) -> None:
    try:
        import winsound

        winsound.Beep(880 if ok else 440, 90)
    except Exception:
        pass


def record_from_stream(
    stream,
    threshold: float,
    start_timeout: float,
    silence: float = SILENCE_TO_STOP,
    max_sec: float = MAX_UTTERANCE,
    prefill: list[np.ndarray] | None = None,
) -> np.ndarray | None:
    """在**已打开**的输入流上录一句：开口起录，静音 silence 秒结束。

    prefill：唤醒那一刻的预缓冲（约 1 秒）。sherpa KWS 命中时关键词已经过去，
    不塞回去的话「小豆豆，打开书房灯」会被切掉开头——这是支持"连说"的关键。
    """
    blocks: list[np.ndarray] = list(prefill or [])
    started = bool(blocks)
    quiet = 0
    waited = 0.0
    quiet_limit = int(silence / 0.03)
    max_blocks = int(max_sec / 0.03) + len(blocks)

    while True:
        data, _ = stream.read(BLOCK)
        mono = data[:, 0].astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(mono ** 2)))

        if not started:
            waited += 0.03
            if rms > threshold:
                started = True
                blocks.append(mono)
            elif waited > start_timeout:
                return None
        else:
            blocks.append(mono)
            quiet = quiet + 1 if rms <= threshold * 0.7 else 0
            if quiet >= quiet_limit or len(blocks) >= max_blocks:
                break

    wave = np.concatenate(blocks) if blocks else np.zeros(0, dtype=np.float32)
    return wave if wave.size > SR // 4 else None


def record_segment(
    threshold: float,
    start_timeout: float,
    silence: float = SILENCE_TO_STOP,
    max_sec: float = MAX_UTTERANCE,
) -> np.ndarray | None:
    """DTW 链路用：自己开流，录一句就关。"""
    import sounddevice as sd

    with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=BLOCK) as stream:
        return record_from_stream(stream, threshold, start_timeout, silence, max_sec)


def noise_floor(seconds: float = 1.5) -> float:
    """开机测一下环境噪声，用于自适应门限。"""
    import sounddevice as sd

    n = int(seconds / 0.03)
    vals = []
    with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=BLOCK) as stream:
        for _ in range(n):
            data, _ = stream.read(BLOCK)
            mono = data[:, 0].astype(np.float32) / 32768.0
            vals.append(float(np.sqrt(np.mean(mono ** 2))))
    return float(np.percentile(vals, 90))


# ------------------------------------------------------------------ 主流程
def strip_wake(text: str) -> str:
    cleaned = text.strip(" ，,。.！!？?")
    for word in WAKE_WORDS:
        for _ in range(2):  # 重复说两遍时剥两次
            if cleaned.startswith(word):
                cleaned = cleaned[len(word):].lstrip(" ，,。.！!？?")
    return cleaned


def handle_command(wav: np.ndarray, stt, token: str, threshold: float) -> str | None:
    """转写 + 交 HA。返回 HA 的回复文字（没有命令或调用失败时返回 None）。"""
    wav = kws.trim_silence(wav, threshold=0.02)
    text = stt.transcribe(kws.to_pcm16(wav))
    print(f"  识别: {text!r}")
    command = strip_wake(text)
    if not command:
        print("  (只有唤醒词，没有命令，忽略)")
        return None
    try:
        reply = send_to_ha(command, token)
        print(f"  HA 回应: {reply}")
        return reply
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"  HA 调用失败: {exc}")
        return None


def speak(tts, text: str | None, state: dict) -> None:
    """把 HA 的回复念出来（piper，10200）。失败两次就本会话关掉 TTS，不刷屏。"""
    if not text or tts is None or not state.get("enabled", True):
        return
    try:
        pcm, rate = tts.synthesize(text)
    except Exception as exc:  # 连接失败/容器没起都走这里
        state["fails"] = state.get("fails", 0) + 1
        print(f"  TTS 不可用（第 {state['fails']} 次）: {exc}")
        if state["fails"] >= 2:
            state["enabled"] = False
            print("  TTS 已停用（本会话不再尝试；检查 docker compose up -d piper）")
        return
    state["fails"] = 0
    try:
        from wyoming_tts import play_pcm

        print(f"  播报 {len(pcm) / 2 / max(rate, 1):.1f}s（{rate} Hz）")
        play_pcm(pcm, rate)
    except Exception as exc:
        print(f"  播报失败: {exc}")


def process_command(cmd_wav: np.ndarray, stt, tts, speak_state: dict, token: str, threshold: float, no_stt: bool) -> None:
    """一句命令的收尾：转写 → HA → 播报。两个唤醒引擎共用。"""
    if no_stt:
        print(f"  收到 {cmd_wav.size / SR:.2f}s 音频（--no-stt，不转写）")
        return
    reply = handle_command(cmd_wav, stt, token, threshold)
    speak(tts, reply, speak_state)


def run_dtw(templates, stt, tts, speak_state, token, args, wake, threshold, gate_max, speech_gate) -> int:
    """旧链路：整段 DTW 比对（分两段说：先唤醒词，再命令）。"""
    print(f"常听中… 说「{wake}」，然后再说话（Ctrl+C 退出）")
    while True:
        wake_wav = record_segment(speech_gate, start_timeout=3600)
        if wake_wav is None:
            continue

        # 裁掉首尾静音再比对：不裁会把距离拉高（现场实测 0.61 → 裁完应回到 0.45 左右）
        wake_wav = kws.trim_silence(wake_wav, threshold=max(0.02, speech_gate * 0.6))
        dist = kws.score(templates, kws.mfcc(wake_wav))
        triggered = dist <= threshold
        note = ""
        if not triggered and not args.no_stt and dist <= gate_max:
            heard = stt.transcribe(kws.to_pcm16(wake_wav))
            triggered = any(hint in heard for hint in WAKE_TEXT_HINTS)
            note = f"  软门听成 {heard!r} → {'放行' if triggered else '拦下'}"
        print(f"[{time.strftime('%H:%M:%S')}] 听到一段 {wake_wav.size / SR:.2f}s  "
              f"距离={dist:.3f} {'★ 唤醒' if triggered else '(不是唤醒词)'}{note}")

        if not triggered:
            continue

        beep(True)
        cmd_wav = record_segment(speech_gate, start_timeout=WAKE_TIMEOUT)
        if cmd_wav is None:
            print("  …没听到命令，回到常听")
            beep(False)
            continue
        process_command(cmd_wav, stt, tts, speak_state, token, threshold, args.no_stt)
        if args.once:
            return 0


def run_sherpa(kws_engine, stt, tts, speak_state, token, args, wake, threshold, speech_gate) -> int:
    """新链路：流式 KWS，唤醒词和命令可以一次说完（预缓冲 1 秒）。"""
    import sounddevice as sd
    from collections import deque

    ring: deque = deque(maxlen=int(PREBUFFER_SEC / 0.03))
    print(f"常听中（sherpa KWS）… 说「{wake}」可以直接连说命令（Ctrl+C 退出）")
    with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=BLOCK) as stream:
        while True:
            data, _ = stream.read(BLOCK)
            mono = data[:, 0].astype(np.float32) / 32768.0
            ring.append(mono)
            kws_engine.accept(mono)
            hit = kws_engine.poll()
            if not hit:
                continue
            print(f"[{time.strftime('%H:%M:%S')}] ★ 唤醒（{hit}，预缓冲 {len(ring) * 0.03:.1f}s）")
            beep(True)
            cmd_wav = record_from_stream(stream, speech_gate, WAKE_TIMEOUT, prefill=list(ring))
            ring.clear()
            if cmd_wav is None:
                print("  …没听到命令，回到常听")
                beep(False)
                continue
            process_command(cmd_wav, stt, tts, speak_state, token, threshold, args.no_stt)
            if args.once:
                return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="PC 语音卫星（唤醒 + 任意语句 → HA）")
    parser.add_argument("--once", action="store_true", help="只跑一轮就退出")
    parser.add_argument("--threshold", type=float, help="覆盖 config.json 里的距离阈值")
    parser.add_argument("--no-stt", action="store_true", help="只做唤醒检测，不调 Whisper")
    parser.add_argument("--no-speak", action="store_true", help="不念 HA 的回复（默认会念）")
    parser.add_argument("--wake-engine", choices=("dtw", "sherpa"), help="覆盖 config.json 的 wake_engine")
    args = parser.parse_args()

    import sounddevice as sd
    from wyoming_stt import WyomingStt
    from wyoming_tts import WyomingTts

    cfg = kws.load_config()
    wake = cfg.get("wake_word", "小黑小黑")
    threshold = args.threshold if args.threshold is not None else float(cfg["threshold"])

    token = get_token()
    if not args.no_stt and not token:
        print("缺少 HA_TOKEN（用户环境变量），无法交给 HA")
        return 1

    stt = WyomingStt()
    speak_state = {"enabled": bool(cfg.get("speak", True)) and not args.no_speak, "fails": 0}
    tts = WyomingTts(port=int(cfg.get("tts_port", 10200))) if speak_state["enabled"] else None
    floor = noise_floor()
    speech_gate = max(SPEECH_RMS_FLOOR, floor * 3)
    # 软门上限：比阈值宽 6%（0.623 → 0.660）。只在 --no-stt 之外生效
    gate_max = float(cfg.get("gate_threshold", round(threshold * 1.06, 3)))

    engine = (args.wake_engine or cfg.get("wake_engine", "dtw")).lower()
    kws_engine = None
    templates = []
    if engine == "sherpa":
        try:
            from kws_sherpa import SherpaKws

            model_dir = HERE / cfg.get("kws_model_subdir", "models/kws")
            kws_engine = SherpaKws(
                model_dir=model_dir,
                keywords_file=model_dir / "keywords.txt",
                score=float(cfg.get("kws_score", 1.0)),
                threshold=float(cfg.get("kws_threshold", 0.25)),
            )
            print(f"唤醒引擎：sherpa-onnx KWS（{model_dir}）")
        except Exception as exc:  # 没装/没模型都退回 DTW，别让卫星起不来
            print(f"sherpa 唤醒不可用（{exc}）→ 回退 DTW")
            engine = "dtw"
    if engine == "dtw":
        templates = kws.keep_best(kws.load_templates(), int(cfg.get("template_limit", 6)))
        if not templates:
            print("没有模板：先跑 py enroll.py --word 小豆豆")
            return 1
        print(f"唤醒词「{wake}」  模板 {len(templates)} 个  阈值 {threshold:.3f}")
        if not args.no_stt:
            print(f"软门：{threshold:.3f} < 距离 ≤ {gate_max:.3f} 时请 whisper 复核「豆」")
    print(f"环境噪声 rms={floor:.4f} → 说话门限 {speech_gate:.4f}")
    if speak_state["enabled"]:
        print(f"播报：piper 127.0.0.1:{cfg.get('tts_port', 10200)}（不可用会自动降级成只有提示音）")
    else:
        print("播报：关（--no-speak 或 config.json 里 speak=false）")

    try:
        if engine == "sherpa":
            return run_sherpa(kws_engine, stt, tts, speak_state, token, args, wake, threshold, speech_gate)
        return run_dtw(templates, stt, tts, speak_state, token, args, wake, threshold, gate_max, speech_gate)
    except KeyboardInterrupt:
        print("\n已退出")
    finally:
        stt.close()
        if tts is not None:
            tts.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
