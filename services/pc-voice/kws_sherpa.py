#!/usr/bin/env python3
"""sherpa-onnx 关键词唤醒（开放词表，替代 MFCC+DTW 模板）—— 2026-12-13。

为什么换：
  DTW 模板是「指纹比对」，换语速/距离/环境就要重录（S25）；sherpa 的 KWS 是
  「微型 ASR + 关键词约束」——关键词写在文件里，改词**不用重训模型**。

模型：sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20（中英，encoder int8 4.4 MB）
  下载：https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/
  关键词文件由 sherpa-onnx-cli 生成（本文件的 --make-keywords 干这件事）：
    sherpa-onnx-cli text2token --tokens tokens.txt --tokens-type phone+ppinyin \
        --lexicon en.phone keywords_raw.txt keywords.txt
  每行的 `:分数`（越大越易触发）和 `#阈值`（越小越易触发）都可按关键词单独调。

用法：
    py kws_sherpa.py --model-dir models\\kws --make-keywords words_raw.txt keywords.txt
    py kws_sherpa.py --model-dir models\\kws --test-dir templates     # 离线命中率
    py kws_sherpa.py --model-dir models\\kws --test-dir negatives     # 离线误报率

satellite.py 里用的是 SherpaKws.accept()/poll() 流式接口。
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import wave

import numpy as np

SR = 16000
DEFAULT_MODEL_DIR = pathlib.Path(__file__).resolve().parent / "models" / "kws"


def _find(model_dir: pathlib.Path, pattern: str, required: bool = True) -> str:
    """在模型目录里按通配找文件；优先 int8（更快），找不到再退回 fp32。"""
    hits = sorted(model_dir.glob(pattern))
    if not hits:
        if required:
            raise FileNotFoundError(f"{model_dir} 里没有 {pattern}")
        return ""
    int8 = [p for p in hits if ".int8." in p.name]
    return str((int8 or hits)[0])


class SherpaKws:
    """流式唤醒：accept() 喂 16 kHz float32，poll() 问「刚才命中了吗」。"""

    def __init__(
        self,
        model_dir: pathlib.Path | str = DEFAULT_MODEL_DIR,
        keywords_file: pathlib.Path | str | None = None,
        score: float = 1.0,
        threshold: float = 0.25,
        num_threads: int = 2,
    ) -> None:
        import sherpa_onnx  # 只有 3.13 及以下有轮子；导入失败要让调用方看得见

        model_dir = pathlib.Path(model_dir)
        keywords_file = pathlib.Path(keywords_file) if keywords_file else model_dir / "keywords.txt"
        if not keywords_file.exists():
            raise FileNotFoundError(f"关键词文件不存在：{keywords_file}（先跑 --make-keywords）")

        self.spotter = sherpa_onnx.KeywordSpotter(
            tokens=str(model_dir / "tokens.txt"),
            encoder=_find(model_dir, "encoder*.onnx"),
            decoder=_find(model_dir, "decoder*.onnx"),
            joiner=_find(model_dir, "joiner*.onnx"),
            num_threads=num_threads,
            max_active_paths=4,
            keywords_file=str(keywords_file),
            keywords_score=score,
            keywords_threshold=threshold,
            provider="cpu",
        )
        self.stream = self.spotter.create_stream()
        self.hits: list[str] = []

    # ------------------------------------------------------------- 流式接口
    def accept(self, samples: np.ndarray, rate: int = SR) -> None:
        self.stream.accept_waveform(rate, np.asarray(samples, dtype=np.float32))

    def poll(self) -> str | None:
        """把已喂进去的音频解码完，返回命中的关键词（没有则 None）。"""
        while self.spotter.is_ready(self.stream):
            self.spotter.decode_stream(self.stream)
            text = self.spotter.get_result(self.stream)
            if text:
                self.hits.append(text)
                self.stream = self.spotter.create_stream()  # 命中后重置，避免重复触发
                return text
        return None

    # ------------------------------------------------------------- 离线测试
    def detect_in_wav(self, path: pathlib.Path) -> list[str]:
        with wave.open(str(path)) as w:
            rate = w.getframerate()
            if w.getnchannels() != 1 or w.getsampwidth() != 2:
                raise ValueError(f"{path}: 只支持单声道 16bit")
            pcm = w.readframes(w.getnframes())
        samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        self.stream = self.spotter.create_stream()
        found: list[str] = []
        step = int(0.1 * rate)
        for offset in range(0, len(samples), step):
            self.accept(samples[offset:offset + step], rate)
            hit = self.poll()
            if hit:
                found.append(hit)
        return found


def make_keywords(model_dir: pathlib.Path, raw: pathlib.Path, out: pathlib.Path) -> int:
    """把「小豆豆 :2.0 #0.6」这种原始词表转成 sherpa 的 token 词表。"""
    phone = model_dir / "en.phone"
    # sherpa-onnx-cli 装在 venv 的 Scripts 里，不在 PATH 上 → 优先用它旁边的
    cli = pathlib.Path(sys.executable).parent / ("sherpa-onnx-cli.exe" if sys.platform == "win32" else "sherpa-onnx-cli")
    if not cli.exists():
        cli = pathlib.Path("sherpa-onnx-cli")
    cmd = [
        str(cli), "text2token",
        "--tokens", str(model_dir / "tokens.txt"),
        "--tokens-type", ("phone+ppinyin" if phone.exists() else "ppinyin"),
    ]
    if phone.exists():
        cmd += ["--lexicon", str(phone)]
    cmd += [str(raw), str(out)]
    print("+ " + " ".join(cmd))
    code = subprocess.call(cmd)
    if code != 0:
        print(f"text2token failed: exit={code}")
    return code


def test_dir(kws: SherpaKws, directory: pathlib.Path) -> int:
    wavs = sorted(directory.glob("*.wav"))
    if not wavs:
        print(f"{directory} 里没有 wav")
        return 1
    hit = 0
    for path in wavs:
        found = kws.detect_in_wav(path)
        ok = bool(found)
        hit += ok
        print(f"  {path.name:<14} {'命中 ' + ','.join(found) if ok else '—'}")
    print(f"{directory.name}: {hit}/{len(wavs)} 命中")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="sherpa-onnx KWS 自检 / 词表生成")
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR))
    parser.add_argument("--keywords-file")
    parser.add_argument("--score", type=float, default=1.0)
    parser.add_argument("--threshold", type=float, default=0.25)
    parser.add_argument("--test-dir", help="目录里的 wav 逐个跑，打印命中率")
    parser.add_argument("--make-keywords", nargs=2, metavar=("RAW", "OUT"), help="原始词表 -> token 词表")
    args = parser.parse_args()

    model_dir = pathlib.Path(args.model_dir)
    if args.make_keywords:
        raw, out = (pathlib.Path(p) for p in args.make_keywords)
        return make_keywords(model_dir, raw, out)

    try:
        kws = SherpaKws(model_dir, args.keywords_file, args.score, args.threshold)
    except ImportError:
        print("没装 sherpa-onnx：py -3.13 -m pip install sherpa-onnx")
        return 2
    try:
        if args.test_dir:
            return test_dir(kws, pathlib.Path(args.test_dir))
        print("用法：--test-dir <dir> 或 --make-keywords RAW OUT")
        return 0
    finally:
        pass


if __name__ == "__main__":
    sys.exit(main())
