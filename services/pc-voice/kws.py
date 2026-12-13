#!/usr/bin/env python3
"""本地唤醒词检测：MFCC + 子序列 DTW 模板匹配（只有 numpy 依赖）。

为什么这么做：
  唤醒词只需要认「一个人喊一个固定的词」。用通用大模型是杀鸡用牛刀，
  用本机录的模板 + DTW 反而更准（还能贴你自己的口音）。

原理：
  1) 把音频切成 25ms 帧 / 10ms 步长，算 13 维 MFCC（倒谱系数）
  2) 模板是若干段「小黑小黑」录音的特征；候选是麦克风滑窗的特征
  3) 子序列 DTW：允许候选里模板出现在任意位置（不用对齐窗口），
     返回按模板长度归一化的距离，越小越像
  4) 距离 < 阈值 → 判定唤醒

阈值怎么来：enroll.py 会同时录「唤醒词」和「其它随便说的话」，
  用两类距离的分布给出建议阈值，人工确认后写进 config.json。
"""

from __future__ import annotations

import json
import pathlib
import wave

import numpy as np

SR = 16000
FRAME = int(0.025 * SR)   # 25 ms
HOP = int(0.010 * SR)     # 10 ms
N_FFT = 512
N_MELS = 26
N_MFCC = 13
PRE_EMPH = 0.97

HERE = pathlib.Path(__file__).resolve().parent
TEMPLATE_DIR = HERE / "templates"
CONFIG_PATH = HERE / "config.json"


# ------------------------------------------------------------------ 音频读取
def read_wav(path: str | pathlib.Path) -> np.ndarray:
    """读 16 kHz / 16 bit / 单声道 wav，返回 float32 [-1,1]。"""
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getsampwidth(), w.getnchannels()) != (SR, 2, 1):
            raise ValueError(
                f"{path}: 需要 {SR}Hz/16bit/单声道，实际 "
                f"{w.getframerate()}Hz/{w.getsampwidth() * 8}bit/{w.getnchannels()}ch"
            )
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def write_wav(path: str | pathlib.Path, pcm: np.ndarray) -> None:
    """写 16 kHz / 16 bit / 单声道 wav。"""
    data = np.clip(pcm, -1.0, 1.0)
    ints = (data * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(ints.tobytes())


def to_pcm16(samples: np.ndarray) -> bytes:
    """float32 [-1,1] → 16 bit 小端 PCM 字节（给 wyoming 客户端用）。"""
    return (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()


def trim_silence(samples: np.ndarray, threshold: float = 0.02, pad: float = 0.08) -> np.ndarray:
    """按 20 ms 块的能量裁掉首尾静音 —— 不裁的话 DTW 距离会被拉高、识别也会变差。"""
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


# ------------------------------------------------------------------ MFCC
def _mel_filterbank(sr: int = SR, n_fft: int = N_FFT, n_mels: int = N_MELS) -> np.ndarray:
    def hz_to_mel(hz: float) -> float:
        return 2595.0 * np.log10(1.0 + hz / 700.0)

    def mel_to_hz(mel: float) -> float:
        return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)

    low, high = hz_to_mel(20.0), hz_to_mel(sr / 2)
    mel_points = np.linspace(low, high, n_mels + 2)
    hz_points = mel_to_hz(mel_points)
    bins = np.floor((n_fft + 1) * hz_points / sr).astype(int)

    fb = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for m in range(1, n_mels + 1):
        left, center, right = bins[m - 1], bins[m], bins[m + 1]
        center = max(center, left + 1)
        right = max(right, center + 1)
        for k in range(left, min(center, fb.shape[1])):
            fb[m - 1, k] = (k - left) / (center - left)
        for k in range(center, min(right, fb.shape[1])):
            fb[m - 1, k] = (right - k) / (right - center)
    return fb


_FB = _mel_filterbank()


def _dct_matrix(n_out: int, n_in: int) -> np.ndarray:
    n = np.arange(n_in)
    k = np.arange(n_out)[:, None]
    mat = np.cos(np.pi / n_in * (n + 0.5) * k) * np.sqrt(2.0 / n_in)
    mat[0] /= np.sqrt(2.0)
    return mat.astype(np.float32)


_DCT = _dct_matrix(N_MFCC, N_MELS)


def mfcc(samples: np.ndarray, with_delta: bool = True) -> np.ndarray:
    """返回 (T, 13) 或 (T, 26)（含一阶差分）。输入 float32 [-1,1]。"""
    if samples.size < FRAME:
        return np.zeros((0, N_MFCC * (2 if with_delta else 1)), dtype=np.float32)

    x = np.append(samples[0], samples[1:] - PRE_EMPH * samples[:-1]).astype(np.float32)
    n_frames = 1 + (x.size - FRAME) // HOP
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(n_frames)[:, None]
    frames = x[idx]
    frames = frames * np.hamming(FRAME).astype(np.float32)

    spec = np.fft.rfft(frames, n=N_FFT)
    power = (np.abs(spec) ** 2).astype(np.float32)
    mel = power @ _FB.T
    logmel = np.log(mel + 1e-9)
    feats = logmel @ _DCT.T  # (T, 13)

    if with_delta:
        # 一阶差分（±2 帧），对语速变化更稳
        pad = np.pad(feats, ((2, 2), (0, 0)), mode="edge")
        delta = (pad[4:] - pad[:-4]) / 4.0
        feats = np.concatenate([feats, delta], axis=1)

    # CMVN：逐句去均值/归一方差，抵消音量与距离差异
    mean = feats.mean(axis=0, keepdims=True)
    std = feats.std(axis=0, keepdims=True) + 1e-6
    return ((feats - mean) / std).astype(np.float32)


# ------------------------------------------------------------------ DTW
BAND_RATIO = 0.3   # 斜带宽度（占较长序列帧数的比例），防止病态弯折


def anchored_dtw(a: np.ndarray, b: np.ndarray, band_ratio: float = BAND_RATIO) -> float:
    """两端锚定的 DTW，局部代价用余弦距离；按较长序列归一化。

    2026-12-13 离线实测（本项目 10 段「小黑小黑」+ 8 段别的话）：
      - 子序列 DTW（起点自由）：正负样本重叠，不可用
      - 自由弯折的整句 DTW：仍重叠
      - 本函数（余弦 + 斜带 0.3）：剔除 3 个离群模板后 pos_max 0.662 < neg_min 0.691，可分
    """
    if a.size == 0 or b.size == 0:
        return float("inf")
    n, m = a.shape[0], b.shape[0]
    band = max(6, int(band_ratio * max(n, m)))

    prev = np.full(m + 1, np.inf, dtype=np.float32)
    cur = np.full(m + 1, np.inf, dtype=np.float32)
    prev[0] = 0.0
    for i in range(1, n + 1):
        cur[:] = np.inf
        center = int(i * m / n)
        lo = max(1, center - band)
        hi = min(m, center + band)
        t = a[i - 1]
        tn = float(np.linalg.norm(t)) + 1e-9
        for j in range(lo, hi + 1):
            c = b[j - 1]
            cost = 1.0 - float(np.dot(t, c) / (tn * (float(np.linalg.norm(c)) + 1e-9)))
            cur[j] = cost + min(prev[j - 1], prev[j], cur[j - 1])
        prev, cur = cur, prev
    return float(prev[m]) / max(n, m)


# ------------------------------------------------------------------ 模板库
def load_templates(directory: pathlib.Path = TEMPLATE_DIR) -> list[np.ndarray]:
    feats = []
    if not directory.exists():
        return feats
    for path in sorted(directory.glob("*.wav")):
        try:
            samples = read_wav(path)
        except (ValueError, wave.Error):
            continue
        f = mfcc(samples)
        if f.shape[0] >= 20:  # 至少 0.2 秒
            feats.append(f)
    return feats


def rank_templates(templates: list[np.ndarray]) -> list[tuple[float, int]]:
    """按「与其它模板的平均距离」排序，返回 [(平均距离, 下标)]，越小越典型。"""
    ranked = []
    for i, t in enumerate(templates):
        others = [anchored_dtw(t, o) for j, o in enumerate(templates) if j != i]
        ranked.append((float(np.mean(others)) if others else float("inf"), i))
    ranked.sort()
    return ranked


CLUSTER_CUT = 0.55   # 平均连线距离小于它算同一"说话方式"（语速/音量/距离）


def cluster_templates(templates: list[np.ndarray], cut: float = CLUSTER_CUT) -> list[list[int]]:
    """按 DTW 距离做平均连线层次聚类，返回下标分组。

    为什么要聚类（2026-12-13）：同一个人说同一个词，快/中/慢三档之间的距离
    常比"慢版 vs 随便一句话"还大（实测 0.65–0.77 vs 0.678）。全局 keep_best 会把
    其中一档整批当离群丢掉 → 另一种语速就永远唤不醒。分簇保留才不丢整档。
    """
    n = len(templates)
    if n <= 2:
        return [list(range(n))]

    dist = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = anchored_dtw(templates[i], templates[j])
            dist[i][j] = dist[j][i] = d

    clusters = [[i] for i in range(n)]
    while len(clusters) > 1:
        best = None
        for a in range(len(clusters)):
            for b in range(a + 1, len(clusters)):
                pairs = [(i, j) for i in clusters[a] for j in clusters[b]]
                d = sum(dist[i][j] for i, j in pairs) / len(pairs)
                if best is None or d < best[0]:
                    best = (d, a, b)
        if best is None or best[0] > cut:
            break
        _, a, b = best
        clusters[a] = clusters[a] + clusters[b]
        del clusters[b]

    clusters.sort(key=len, reverse=True)
    return clusters


def keep_best(templates: list[np.ndarray], keep: int, cut: float = CLUSTER_CUT) -> list[np.ndarray]:
    """保留最典型的 keep 个模板；名额按"说话方式"分簇分配（每簇至少 1 个）。"""
    if len(templates) <= keep:
        return templates

    clusters = cluster_templates(templates, cut)
    # 只剩单例的簇没有"同簇可参照"的对象，留着会把 pos 顶到很远；只按多元素簇分配名额
    clusters = [c for c in clusters if len(c) >= 2]
    if len(clusters) < 2:
        return [templates[i] for _, i in rank_templates(templates)[:keep]]
    if keep < len(clusters):      # 名额不够每簇 1 个：退回全局择优，避免超发
        return [templates[i] for _, i in rank_templates(templates)[:keep]]

    total = len(templates)
    quotas = [max(1, round(keep * len(c) / total)) for c in clusters]
    while sum(quotas) > keep:          # 超了就削最大的簇
        biggest = max(range(len(quotas)), key=lambda k: (quotas[k], len(clusters[k])))
        if quotas[biggest] <= 1:
            break
        quotas[biggest] -= 1
    while sum(quotas) < keep:          # 不够就从最大的簇补
        biggest = max(range(len(quotas)), key=lambda k: len(clusters[k]))
        quotas[biggest] += 1

    kept: list[np.ndarray] = []
    for cluster, quota in zip(clusters, quotas):
        members = [templates[i] for i in cluster]
        if len(members) <= quota:
            kept.extend(members)
            continue
        # 簇内按典型度排序（只看簇内距离）
        local_rank = []
        for i, t in enumerate(members):
            others = [anchored_dtw(t, o) for j, o in enumerate(members) if j != i]
            local_rank.append((float(np.mean(others)), i))
        local_rank.sort()
        kept.extend(members[i] for _, i in local_rank[:quota])
    return kept


def cluster_pos(templates: list[np.ndarray], cut: float = CLUSTER_CUT) -> list[float]:
    """每模板对"同簇其它模板"的最小距离 —— 标定阈值时用它，避免跨语速把 pos 抬高。"""
    clusters = cluster_templates(templates, cut)
    pos: list[float] = []
    for cluster in clusters:
        if len(cluster) == 1:
            i = cluster[0]
            others = [templates[j] for j in range(len(templates)) if j != i]
            pos.append(score(others, templates[i]))
        else:
            for i in cluster:
                pos.append(min(anchored_dtw(templates[i], templates[j]) for j in cluster if j != i))
    return pos


def score(templates: list[np.ndarray], candidate: np.ndarray) -> float:
    """候选窗口对模板库的距离：取最像的那一个（最小的那个）。"""
    if not templates:
        return float("inf")
    return min(anchored_dtw(t, candidate) for t in templates)


# ------------------------------------------------------------------ 配置
DEFAULT_CONFIG = {
    "wake_word": "小黑小黑",
    # 距离 < 阈值 → 唤醒。余弦距离取值范围 ~[0,2]，enroll.py --calibrate 会写成实测值
    "threshold": 0.6,
    "template_limit": 6,    # 只保留最典型的 N 个模板（离群的会拉低分离度）
    "window_seconds": 1.6,  # 每次比对的候选窗口长度
    "step_seconds": 0.25,   # 滑窗步长（越小越灵敏，CPU 越多）
    "silence_rms": 0.008,   # 低于这个 RMS 认为是静音，跳过比对（省 CPU）
}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            pass
    return cfg


def save_config(cfg: dict) -> None:
    # 防止把 inf/nan 写进 JSON（那样文件不是合法 JSON，下次读会失败）
    clean = {}
    for key, value in cfg.items():
        if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
            continue
        clean[key] = value
    CONFIG_PATH.write_text(json.dumps(clean, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
