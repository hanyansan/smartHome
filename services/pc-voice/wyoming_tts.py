#!/usr/bin/env python3
"""Wyoming 协议的最小 TTS 客户端（只用标准库）—— 2026-12-13。

用途：把一句话发给本机的 wyoming-piper 容器（10200），拿回 PCM 音频。
播放用 sounddevice（由 satellite.py 负责），本模块不依赖 numpy / sounddevice。

协议要点（与 wyoming_stt.py 同一套帧格式）：
  - 事件是「一行 JSON + 可选二进制 payload」，payload 长度写在 payload_length
  - 顺序：synthesize -> audio-start(rate/width/channels) -> audio-chunk* -> audio-stop
  - 服务端可能先回 synthesize-start，忽略未知事件即可

用法：
    py wyoming_tts.py --say "书房灯已打开" --out out.wav
    py wyoming_tts.py --say "书房灯已打开" --play        # 直接放（需要 numpy+sounddevice）
"""

from __future__ import annotations

import argparse
import json
import socket
import sys

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 10200
DEFAULT_RATE = 22050  # piper 中文音色 zh_CN-huayan-medium 的采样率


class WyomingTts:
    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, timeout: float = 60.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._buf = b""

    # ---------------------------------------------------------------- 连接
    def _connect(self) -> socket.socket:
        if self._sock is None:
            self._sock = socket.create_connection((self.host, self.port), self.timeout)
            self._sock.settimeout(self.timeout)
            self._buf = b""
        return self._sock

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None

    # ---------------------------------------------------------------- 发送
    def _send(self, event: dict, payload: bytes | None = None) -> None:
        sock = self._connect()
        if payload:
            event = dict(event, payload_length=len(payload))
        sock.sendall(json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n" + (payload or b""))

    # ---------------------------------------------------------------- 接收
    def _read_event(self) -> dict:
        sock = self._connect()
        while b"\n" not in self._buf:
            chunk = sock.recv(65536)
            if not chunk:
                raise ConnectionError("wyoming tts closed the connection")
            self._buf += chunk
        line, self._buf = self._buf.split(b"\n", 1)
        event = json.loads(line.decode("utf-8"))

        data_len = event.get("data_length") or 0
        if data_len:
            self._fill(data_len)
            event["data"] = json.loads(self._buf[:data_len].decode("utf-8"))
            self._buf = self._buf[data_len:]

        payload_len = event.get("payload_length") or 0
        if payload_len:
            self._fill(payload_len)
            event["payload"] = self._buf[:payload_len]
            self._buf = self._buf[payload_len:]

        return event

    def _fill(self, size: int) -> None:
        sock = self._connect()
        while len(self._buf) < size:
            chunk = sock.recv(65536)
            if not chunk:
                raise ConnectionError("wyoming tts closed during payload")
            self._buf += chunk

    # ---------------------------------------------------------------- 主流程
    def synthesize(self, text: str, voice: str | None = None) -> tuple[bytes, int]:
        """返回 (16bit 单声道 PCM, 采样率)。text 为空时抛 ValueError。"""
        text = (text or "").strip()
        if not text:
            raise ValueError("empty text")
        payload: dict = {"text": text}
        if voice:
            payload["voice"] = {"name": voice}

        # piper 每个请求后可能关连接（与 whisper 同样行为），失败重连一次
        for attempt in (1, 2):
            try:
                return self._synthesize_once(payload)
            except (ConnectionError, OSError):
                self.close()
                if attempt == 2:
                    raise
        raise ConnectionError("unreachable")

    def _synthesize_once(self, payload: dict) -> tuple[bytes, int]:
        self._send({"type": "synthesize", "data": payload})
        rate, width, channels = DEFAULT_RATE, 2, 1
        chunks: list[bytes] = []
        while True:
            event = self._read_event()
            kind = event.get("type")
            data = event.get("data") or {}
            if kind == "audio-start":
                rate = int(data.get("rate", rate))
                width = int(data.get("width", width))
                channels = int(data.get("channels", channels))
            elif kind == "audio-chunk":
                rate = int(data.get("rate", rate))
                if event.get("payload"):
                    chunks.append(event["payload"])
            elif kind == "audio-stop":
                break
            elif kind == "error":
                raise RuntimeError(f"wyoming tts error: {event}")
            # synthesize-start / 其它事件忽略
        if width != 2 or channels != 1:
            raise RuntimeError(f"unexpected audio format: {width * 8}bit x {channels}ch")
        return b"".join(chunks), rate


def play_pcm(pcm: bytes, rate: int) -> None:
    """本机播放 16bit 单声道 PCM（需要 numpy + sounddevice）。"""
    import numpy as np
    import sounddevice as sd

    samples = np.frombuffer(pcm, dtype=np.int16)
    if samples.size == 0:
        return
    sd.play(samples, samplerate=rate, blocking=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Wyoming TTS 自检（piper 容器必须在跑）")
    parser.add_argument("--say", required=True, help="要合成的话")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--out", help="写成 wav（默认只报数字）")
    parser.add_argument("--play", action="store_true", help="合成后直接播放")
    parser.add_argument("--voice", help="覆盖音色（一般不用）")
    args = parser.parse_args()

    client = WyomingTts(args.host, args.port)
    try:
        pcm, rate = client.synthesize(args.say, voice=args.voice)
    finally:
        client.close()

    import array

    peak = 0.0
    if pcm:
        samples = array.array("h")
        samples.frombytes(pcm)
        peak = max(abs(v) for v in samples) / 32768.0
    seconds = len(pcm) / 2 / rate if rate else 0.0
    print(f"bytes={len(pcm)}  rate={rate}  seconds={seconds:.2f}  peak={peak:.3f}")

    if args.out:
        import wave

        with wave.open(args.out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)
        print(f"wrote {args.out}")

    if args.play:
        play_pcm(pcm, rate)
    return 0 if pcm else 1


if __name__ == "__main__":
    sys.exit(main())
