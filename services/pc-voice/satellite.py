#!/usr/bin/env python3
"""PC 语音卫星：常听 → 唤醒词 → 录一句话 → STT 转文字 → 交给 HA。

流程（2026-12-15 定稿）：
  1) 麦克风常听，sherpa-onnx KWS 流式判断唤醒词（模型/词表在 models/kws）
  2) 命中唤醒词 → 响一声提示音 → 录你说的那句话（带 1 s 预缓冲，连说或停一下都行）
  3) 录音送本机 Wyoming STT（Qwen3-ASR，容器 whisper，10300）转文字
  4) 文字（去标点/唤醒词）POST 给 HA 的 conversation/process，由 HA 判断该做什么
     —— 以后要接 DSH，只改 send_to_ha() 这一处

用法：
    py satellite.py                # 常驻：喊「棉花糖」→ 说命令
    py satellite.py --once         # 只跑一轮（测试用）

依赖：numpy、sounddevice、sherpa-onnx（3.13 venv）；HA_TOKEN 需在用户环境变量里。
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
SR = 16000
BLOCK = int(0.03 * SR)          # 30 ms 一块
SPEECH_RMS_FLOOR = 0.004        # 低于它当静音（自适应噪声会再抬；0.012 对正常说话太高，2026-12-14 实测）
SILENCE_TO_STOP = 0.70          # 说完后静音多久算一句结束
MAX_UTTERANCE = 5.0             # 单句最长 5 秒
WAKE_TIMEOUT = 6.0              # 唤醒后等你开口的时间
MIN_COMMAND_SEC = 0.35          # 唤醒后累计语音的“命令级”下限（唤醒词尾音不算）
SHORT_FALLBACK = "没听懂"        # HA 默认兜底回复很长，口头只念短版（2026-12-15）
FALLBACK_HINTS = ("无法理解您的意思", "couldn't understand")
PREBUFFER_SEC = 1.0             # sherpa 唤醒时回填的预缓冲（"连说"要用）
# 唤醒词是「棉花糖」（2026-12-15 换；3 音节）
# 只留当前词 + ASR 实际误听出的完整词；不要放会误剥命令前缀的短词
WAKE_WORDS = ("棉花糖", "绵花糖", "绵滑腾")


# ------------------------------------------------------------------ 配置与音频工具
DEFAULT_CONFIG = {"wake_word": "棉花糖", "speak": True, "tts_port": 10200}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            pass
    return cfg


def to_pcm16(samples: np.ndarray) -> bytes:
    """float32 [-1,1] → 16 bit 小端 PCM 字节（给 wyoming 客户端用）。"""
    return (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()


def trim_silence(samples: np.ndarray, threshold: float = 0.02, pad: float = 0.08) -> np.ndarray:
    """按 20 ms 块的能量裁掉首尾静音。"""
    block = int(0.02 * SR)
    if samples.size < block * 2:
        return samples
    n = samples.size // block
    rms = np.sqrt(np.mean(samples[: n * block].reshape(n, block) ** 2, axis=1))
    loud = np.where(rms > threshold)[0]
    if loud.size == 0:
        return samples
    pad_blocks = int(pad / 0.02)
    start = max(0, (loud[0] - pad_blocks)) * block
    end = min(samples.size, (loud[-1] + 1 + pad_blocks) * block)
    return samples[start:end]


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
    不塞回去的话「棉花糖，打开书房灯」会被切掉开头——这是支持"连说"的关键。

    2026-12-15：唤醒词自身的尾音会立刻越过门限；不能一看到 0.7 s 停顿就当命令说完，
    否则「棉花糖」停一下再说「暂停」会只剩唤醒词。要求唤醒后的语音累计达到
    MIN_COMMAND_SEC 才允许静音收尾，否则继续等（最多等 start_timeout 秒）。
    """
    blocks: list[np.ndarray] = list(prefill or [])
    quiet_limit = int(silence / 0.03)
    quiet = 0
    spoken = 0.0        # 唤醒后累计语音秒数（不含预缓冲）
    elapsed = 0.0       # 唤醒后累计时间
    hard_limit = start_timeout + max_sec

    while True:
        data, _ = stream.read(BLOCK)
        mono = data[:, 0].astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(mono ** 2)))
        blocks.append(mono)
        elapsed += 0.03
        if rms > threshold:
            spoken += 0.03
        quiet = quiet + 1 if rms <= threshold * 0.7 else 0

        if spoken < MIN_COMMAND_SEC:
            # 只有唤醒词尾音（或还没开口）：等够时间就放弃
            if elapsed > start_timeout:
                return None
            continue
        if quiet >= quiet_limit or elapsed > hard_limit:
            break

    wave = np.concatenate(blocks) if blocks else np.zeros(0, dtype=np.float32)
    return wave if wave.size > SR // 4 else None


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
def clean_stt_text(text: str) -> str:
    """去掉标点/emoji/空白：ASR 会输出「棉花糖，打开书房灯。」，HA 会被 emoji 绊倒。"""
    return re.sub(r"[\W_]+", "", text)


def shorten_reply(text: str) -> str:
    """HA 的默认兜底回复念一遍要 4.6s；口头只念「没听懂」。"""
    if any(hint in text for hint in FALLBACK_HINTS):
        return SHORT_FALLBACK
    return text


def strip_wake(text: str, wake_words: tuple[str, ...] = WAKE_WORDS) -> str:
    cleaned = text.strip(" ，,。.！!？?")
    for word in wake_words:
        for _ in range(2):  # 重复说两遍时剥两次
            if cleaned.startswith(word):
                cleaned = cleaned[len(word):].lstrip(" ，,。.！!？?")
    return cleaned


def handle_command(
    wav: np.ndarray,
    stt,
    token: str,
    wake_words: tuple[str, ...] = WAKE_WORDS,
) -> str | None:
    """转写 + 交 HA。返回 HA 的回复文字（没有命令或调用失败时返回 None）。"""
    wav = trim_silence(wav, threshold=0.02)
    t_stt = time.perf_counter()
    text = stt.transcribe(to_pcm16(wav))
    stt_s = time.perf_counter() - t_stt
    clean = clean_stt_text(text)
    print(f"  识别: {text!r}" + (f" → {clean!r}" if clean != text else ""))
    command = strip_wake(clean, wake_words)
    if not command:
        print(f"  耗时 STT {stt_s:.2f}s")
        print("  (只有唤醒词，没有命令，忽略)")
        return None
    t_ha = time.perf_counter()
    try:
        reply = send_to_ha(command, token)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"  耗时 STT {stt_s:.2f}s，HA {time.perf_counter() - t_ha:.2f}s（失败）")
        print(f"  HA 调用失败: {exc}")
        return None
    print(f"  耗时 STT {stt_s:.2f}s，HA {time.perf_counter() - t_ha:.2f}s")
    print(f"  HA 回应: {reply}")
    return reply


def speak(tts, text: str | None, state: dict) -> None:
    """把 HA 的回复念出来（piper，10200）。失败两次就本会话关掉 TTS，不刷屏。"""
    if not text or tts is None or not state.get("enabled", True):
        return
    original = text
    text = shorten_reply(text)
    if text != original:
        print(f"  播报缩短: {text!r}")
    t_synth = time.perf_counter()
    try:
        pcm, rate = tts.synthesize(text)
    except Exception as exc:  # 连接失败/容器没起都走这里
        state["fails"] = state.get("fails", 0) + 1
        print(f"  TTS 不可用（第 {state['fails']} 次）: {exc}")
        if state["fails"] >= 2:
            state["enabled"] = False
            print("  TTS 已停用（本会话不再尝试；检查 docker compose up -d piper）")
        return
    synth_s = time.perf_counter() - t_synth
    state["fails"] = 0
    try:
        from wyoming_tts import play_pcm

        print(f"  播报 {len(pcm) / 2 / max(rate, 1):.1f}s（{rate} Hz）")
        t_play = time.perf_counter()
        play_pcm(pcm, rate)
        play_s = time.perf_counter() - t_play
        print(f"  耗时 TTS 合成 {synth_s:.2f}s，播放 {play_s:.2f}s")
    except Exception as exc:
        print(f"  耗时 TTS 合成 {synth_s:.2f}s，播放失败")
        print(f"  播报失败: {exc}")


def process_command(
    cmd_wav: np.ndarray,
    stt,
    tts,
    speak_state: dict,
    token: str,
    no_stt: bool,
    wake_words: tuple[str, ...] = WAKE_WORDS,
) -> None:
    """一句命令的收尾：转写 → HA → 播报。"""
    if no_stt:
        print(f"  收到 {cmd_wav.size / SR:.2f}s 音频（--no-stt，不转写）")
        return
    reply = handle_command(cmd_wav, stt, token, wake_words)
    speak(tts, reply, speak_state)


def run_sherpa(kws_engine, stt, tts, speak_state, token, args, wake, speech_gate) -> int:
    """主流程：流式 KWS，唤醒词和命令可以一次说完（预缓冲 1 秒）。"""
    import sounddevice as sd
    from collections import deque

    ring: deque = deque(maxlen=int(PREBUFFER_SEC / 0.03))
    # 滚动环境噪声：取最近约 6 s 帧 RMS 的 20 分位，避开语音峰值；
    # 启动时一次大声/瞬态不会把整场说话门限固定在高位。
    rms_hist: deque = deque(maxlen=200)
    print(f"常听中（sherpa KWS）… 说「{wake}」后说命令（连说或停一下都行，Ctrl+C 退出）")
    with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=BLOCK) as stream:
        while True:
            data, _ = stream.read(BLOCK)
            mono = data[:, 0].astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(mono ** 2)))
            rms_hist.append(rms)
            if len(rms_hist) >= 30:
                ambient = float(np.percentile(rms_hist, 20))
                speech_gate = max(SPEECH_RMS_FLOOR, ambient * 3.0)
            ring.append(mono)
            kws_engine.accept(mono)
            hit = kws_engine.poll()
            if not hit:
                continue
            print(f"[{time.strftime('%H:%M:%S')}] ★ 唤醒（{hit}，预缓冲 {len(ring) * 0.03:.1f}s，门限 {speech_gate:.4f}）")
            beep(True)
            t_rec = time.perf_counter()
            cmd_wav = record_from_stream(stream, speech_gate, WAKE_TIMEOUT, prefill=list(ring))
            rec_s = time.perf_counter() - t_rec
            ring.clear()
            if cmd_wav is None:
                print(f"  …没听到命令，回到常听（拾音 {rec_s:.2f}s）")
                beep(False)
                continue
            print(f"  耗时 拾音 {rec_s:.2f}s（命令音频 {cmd_wav.size / SR:.2f}s，含预缓冲）")
            process_command(cmd_wav, stt, tts, speak_state, token, args.no_stt, WAKE_WORDS)
            if args.once:
                return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="PC 语音卫星（唤醒 + 任意语句 → HA）")
    parser.add_argument("--once", action="store_true", help="只跑一轮就退出")
    parser.add_argument("--no-stt", action="store_true", help="只做唤醒检测，不调 STT")
    parser.add_argument("--no-speak", action="store_true", help="不念 HA 的回复（默认会念）")
    args = parser.parse_args()

    from wyoming_stt import WyomingStt
    from wyoming_tts import WyomingTts

    cfg = load_config()
    wake = cfg.get("wake_word", "棉花糖")

    token = get_token()
    if not args.no_stt and not token:
        print("缺少 HA_TOKEN（用户环境变量），无法交给 HA")
        return 1

    stt = WyomingStt()
    speak_state = {"enabled": bool(cfg.get("speak", True)) and not args.no_speak, "fails": 0}
    tts = WyomingTts(port=int(cfg.get("tts_port", 10200))) if speak_state["enabled"] else None
    floor = noise_floor()
    speech_gate = max(SPEECH_RMS_FLOOR, floor * 3)

    from kws_sherpa import SherpaKws

    model_dir = HERE / cfg.get("kws_model_subdir", "models/kws")
    try:
        kws_engine = SherpaKws(
            model_dir=model_dir,
            keywords_file=model_dir / "keywords.txt",
            score=float(cfg.get("kws_score", 1.0)),
            threshold=float(cfg.get("kws_threshold", 0.25)),
        )
    except Exception as exc:  # 没装/没模型：直接报错退出
        print(f"sherpa KWS 不可用（{exc}）")
        return 1
    print(f"唤醒引擎：sherpa-onnx KWS（{model_dir}）")
    print(f"环境噪声 rms={floor:.4f} → 说话门限 {speech_gate:.4f}")
    if speak_state["enabled"]:
        print(f"播报：piper 127.0.0.1:{cfg.get('tts_port', 10200)}（不可用会自动降级成只有提示音）")
    else:
        print("播报：关（--no-speak 或 config.json 里 speak=false）")

    try:
        return run_sherpa(kws_engine, stt, tts, speak_state, token, args, wake, speech_gate)
    except KeyboardInterrupt:
        print("\n已退出")
    finally:
        stt.close()
        if tts is not None:
            tts.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
