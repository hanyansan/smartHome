#!/usr/bin/env python3
"""录入唤醒词模板 + 校准阈值（配合 kws.py 使用）。

用法（在 services\\pc-voice 目录下）：
    py enroll.py --word 小黑小黑            # 录 10 遍唤醒词模板
    py enroll.py --negatives 8             # 再录 8 段「别的话」，用于校准阈值
    py enroll.py --calibrate               # 只重新计算阈值（不录音）

产出：
    templates/*.wav    唤醒词模板（10 个文件，每个几秒钟）
    negatives/*.wav    负样本（随便说点别的）
    config.json        建议阈值（写进去后 satellite.py 会读）
"""

from __future__ import annotations

import argparse
import pathlib
import sys

import numpy as np

import kws

HERE = pathlib.Path(__file__).resolve().parent


def record_utterance(
    max_sec: float = 4.0,
    start_timeout: float = 6.0,
    silence_sec: float = 0.7,
    threshold: float = 0.02,
    skip_sec: float = 0.5,
    start_hits: int = 2,
) -> np.ndarray | None:
    """等你说完一句：检测到声音开始录，静音 silence_sec 后停。返回 float32 波形。

    skip_sec：按下回车后先丢这么久。2026-12-13 实测：回车键的"咔"会被录进模板，
    变成「咔 + 停顿 + 词」，导致另一种语速的模板全部被当成离群。
    start_hits：要连续这么多块超阈值才算开口，单个瞬态（键盘/碰麦）不算。
    """
    import sounddevice as sd

    block = int(0.03 * kws.SR)  # 30 ms
    blocks: list[np.ndarray] = []
    pending: list[np.ndarray] = []
    started = False
    hits = 0
    silent_blocks = 0
    waited = 0.0
    quiet_limit = int(silence_sec / 0.03)
    timeout_limit = int(start_timeout / 0.03)
    max_blocks = int(max_sec / 0.03)

    with sd.InputStream(samplerate=kws.SR, channels=1, dtype="int16", blocksize=block) as stream:
        for _ in range(int(skip_sec / 0.03)):
            stream.read(block)
        while True:
            data, _ = stream.read(block)
            mono = data[:, 0].astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(mono ** 2)))

            if not started:
                waited += 1
                if rms > threshold:
                    hits += 1
                    pending.append(mono)
                    if len(pending) > start_hits:
                        pending.pop(0)
                    if hits >= start_hits:
                        started = True
                        blocks.extend(pending)
                else:
                    hits = 0
                    pending.clear()
                    if waited > timeout_limit:
                        return None
            else:
                blocks.append(mono)
                silent_blocks = silent_blocks + 1 if rms <= threshold * 0.7 else 0
                if silent_blocks >= quiet_limit or len(blocks) >= max_blocks:
                    break

    wave = np.concatenate(blocks) if blocks else np.zeros(0, dtype=np.float32)
    return trim_silence(wave, threshold)


def trim_silence(samples: np.ndarray, threshold: float = 0.02, pad: float = 0.1) -> np.ndarray:
    block = int(0.02 * kws.SR)
    if samples.size < block:
        return samples
    n = samples.size // block
    rms = np.array([
        float(np.sqrt(np.mean(samples[i * block:(i + 1) * block] ** 2))) for i in range(n)
    ])
    loud = np.where(rms > threshold)[0]
    if loud.size == 0:
        return samples
    pad_blocks = int(pad / 0.02)
    start = max(0, (loud[0] - pad_blocks) * block)
    end = min(samples.size, (loud[-1] + 1 + pad_blocks) * block)
    return samples[start:end]


def record_set(folder: pathlib.Path, count: int, prompt: str, prefix: str) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    saved = 0
    for i in range(1, count + 1):
        print(f"\n[{i}/{count}] {prompt}")
        input("  准备好后按回车开始录 …")
        wav = record_utterance()
        if wav is None or wav.size < kws.SR // 4:
            print("  ✗ 没听到声音（或太短），跳过这一个")
            continue
        path = folder / f"{prefix}_{i:02d}.wav"
        kws.write_wav(path, wav)
        print(f"  ✓ 已保存 {path.name}  时长 {wav.size / kws.SR:.2f}s")
        saved += 1
    return saved


def calibrate() -> int:
    all_templates = kws.load_templates(kws.TEMPLATE_DIR)
    if len(all_templates) < 3:
        print(f"模板太少（{len(all_templates)} 个）：先跑 py enroll.py --word 小黑小黑")
        return 1

    clusters = kws.cluster_templates(all_templates)
    durs = [round(t.shape[0] * 0.01, 2) for t in all_templates]
    print(f"\n=== 模板分簇（按 DTW 距离，跨语速不再整批丢弃）===")
    for idx, cl in enumerate(clusters, 1):
        print(f"  簇{idx}: {len(cl)} 个，时长 {min(durs[i] for i in cl):.2f}–{max(durs[i] for i in cl):.2f}s")

    neg_dir = HERE / "negatives"
    negatives = kws.load_templates(neg_dir) if neg_dir.exists() else []
    if not negatives:
        print("没有负样本：建议再跑 py enroll.py --negatives 8，否则阈值只能靠猜")
        return 1

    # 模板离群会毁掉分离度：从多到少试，找「留得最多且能分开」的那一档
    best_choice = None
    print("\n=== 模板择优（离群模板拉低分离度）===")
    for keep in range(len(all_templates), 2, -1):
        kept = kws.keep_best(all_templates, keep)
        pos = kws.cluster_pos(kept)   # 同簇内比较，跨语速不参与
        neg = [kws.score(kept, n) for n in negatives]
        if not pos or not neg:
            continue
        pos_max, neg_min = max(pos), min(neg)
        sep = neg_min - pos_max
        print(f"  keep={keep:2d}  pos_max={pos_max:.3f}  neg_min={neg_min:.3f}  "
              f"margin={sep:+.3f}  {'可分' if sep > 0 else '重叠'}")
        # 选 margin 最大的档（但至少保留 5 个模板，否则泛化太窄）；
        # margin 相同则保留更多模板
        if sep > 0 and keep >= 5:
            if best_choice is None or sep > best_choice[3] + 1e-9 or (
                    abs(sep - best_choice[3]) <= 1e-9 and keep > best_choice[0]):
                best_choice = (keep, pos_max, neg_min, sep)

    if best_choice is None:
        print("\n⚠️ 所有档位都重叠 —— 现在这个唤醒词的模板区分度不够。")
        print("   建议：① 重录 10 遍，注意每遍都完整说「唤醒词」并保持安静；")
        print("         ② 换一个更独特的唤醒词（例如 3-4 个不常见音节）。")
        return 1

    keep, pos_max, neg_min, sep = best_choice
    suggested = round((pos_max + neg_min) / 2.0, 3)
    print(f"\n✅ 采用 keep={keep}（丢弃 {len(all_templates) - keep} 个离群模板）")
    print(f"   唤醒词最大距离 {pos_max:.3f} < 别的话最小距离 {neg_min:.3f}，margin {sep:+.3f}")
    print(f"   建议阈值 = {suggested}")

    cfg = kws.load_config()
    cfg["threshold"] = float(suggested)
    cfg["template_limit"] = int(keep)
    kws.save_config(cfg)
    print(f"已写入 {kws.CONFIG_PATH}（template_limit={keep}）")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="录入唤醒词模板并校准阈值")
    parser.add_argument("--word", help="唤醒词，例如 小黑小黑（用于提示语）")
    parser.add_argument("--count", type=int, default=10, help="录几遍模板，默认 10")
    parser.add_argument("--negatives", type=int, help="录几段「别的话」用于校准")
    parser.add_argument("--calibrate", action="store_true", help="只重算阈值")
    args = parser.parse_args()

    if args.calibrate:
        return calibrate()

    try:
        import sounddevice  # noqa: F401
    except ImportError:
        print("缺少 sounddevice：py -m pip install sounddevice")
        return 1

    if args.negatives:
        n = record_set(HERE / "negatives", args.negatives,
                       "随便说点别的话（模拟日常聊天/命令，但不要说唤醒词）", "neg")
        print(f"\n录了 {n} 段负样本。接着跑：py enroll.py --calibrate")
        return 0

    if args.word:
        n = record_set(kws.TEMPLATE_DIR, args.count,
                       f"清楚地说一遍「{args.word}」（每遍之间可以换个距离/语速）", "wake")
        print(f"\n录了 {n} 个模板。接下来：")
        print("  1) py enroll.py --negatives 8     # 录几段别的话")
        print("  2) py enroll.py --calibrate       # 算出阈值")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
