#!/usr/bin/env python3
"""Wyoming 协议的最小 STT 客户端（只用标准库）。

用途：把一段 16bit PCM 音频发给本机的 wyoming-whisper 容器，拿回文字。
不依赖 sounddevice / numpy —— 音频从哪来（麦克风、wav、串口）由调用方决定。

协议要点（2026-12-13 按 rhasspy/wyoming-whisper 1.12.0 实测）：
  - 事件是「一行 JSON + 可选二进制 payload」，payload 长度写在 payload_length
  - 顺序：transcribe -> audio-start -> audio-chunk(可多个) -> audio-stop
  - 服务端回：transcript {"text": ...}
"""

from __future__ import annotations

import json
import socket

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 10300

RATE = 16000
WIDTH = 2  # 16 bit
CHANNELS = 1


class WyomingStt:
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
    def _send(self, event: dict, payload: bytes | bytearray | memoryview | None = None) -> None:
        sock = self._connect()
        # 注意：payload 可能是 numpy 缓冲/bytearray，不能用 `if payload:` 判断（数组真值有歧义）
        if payload is not None and len(payload) > 0:
            payload = bytes(payload)
            event = dict(event, payload_length=len(payload))
        body = bytes(payload) if payload else b""
        sock.sendall(json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n" + body)

    # ---------------------------------------------------------------- 接收
    def _read_event(self) -> dict:
        sock = self._connect()
        while b"\n" not in self._buf:
            chunk = sock.recv(65536)
            if not chunk:
                raise ConnectionError("wyoming server closed the connection")
            self._buf += chunk
        line, self._buf = self._buf.split(b"\n", 1)
        event = json.loads(line.decode("utf-8"))

        # Wyoming 有两种附加内容：
        #   data_length    -> 后面跟 data_length 字节的 JSON（服务端常用这种把 data 拆出去）
        #   payload_length -> 后面跟二进制 payload（音频块用这种）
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
                raise ConnectionError("wyoming server closed during payload")
            self._buf += chunk

    # ---------------------------------------------------------------- 主流程
    def transcribe(self, pcm: bytes, language: str = "zh", chunk_bytes: int = 32000) -> str:
        """pcm: 16 kHz / 16 bit / 单声道 的裸 PCM。返回识别文字（可能为空串）。"""
        # wyoming-whisper 每次转写完会关掉连接（实测 2026-12-13：第二次 sendall 报
        # WinError 10053），所以失败一次就重连重试一次，不要复用死 socket
        for attempt in (1, 2):
            try:
                return self._transcribe_once(pcm, language, chunk_bytes)
            except (ConnectionError, OSError):
                self.close()
                if attempt == 2:
                    raise
        raise ConnectionError("unreachable")

    def _transcribe_once(self, pcm: bytes, language: str, chunk_bytes: int) -> str:
        self._send({"type": "transcribe", "data": {"language": language}})
        self._send({
            "type": "audio-start",
            "data": {"rate": RATE, "width": WIDTH, "channels": CHANNELS},
        })
        for offset in range(0, len(pcm), chunk_bytes):
            piece = pcm[offset:offset + chunk_bytes]
            self._send({
                "type": "audio-chunk",
                "data": {"rate": RATE, "width": WIDTH, "channels": CHANNELS},
            }, piece)
        self._send({"type": "audio-stop"})

        while True:
            event = self._read_event()
            if event.get("type") == "transcript":
                return (event.get("data") or {}).get("text", "")
            if event.get("type") == "error":
                raise RuntimeError(f"wyoming error: {event}")
            # 其它事件（如 audio-start 回执）忽略


if __name__ == "__main__":
    import sys
    import wave

    if len(sys.argv) < 2:
        print("usage: py wyoming_stt.py <file.wav> [language]")
        raise SystemExit(1)

    with wave.open(sys.argv[1]) as w:
        if (w.getframerate(), w.getsampwidth(), w.getnchannels()) != (RATE, WIDTH, CHANNELS):
            print(f"WARN: expected {RATE}Hz/16bit/mono, got "
                  f"{w.getframerate()}Hz/{w.getsampwidth() * 8}bit/{w.getnchannels()}ch")
        pcm = w.readframes(w.getnframes())

    client = WyomingStt()
    try:
        print("transcript:", client.transcribe(pcm, language=(sys.argv[2] if len(sys.argv) > 2 else "zh")))
    finally:
        client.close()
