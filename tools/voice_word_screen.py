"""离线筛选候选唤醒词：用系统中文 TTS 造伪模板 + 负样本，套 services\\pc-voice\\kws.py 打分。

为什么这么做（2026-12-13）：
  唤醒词好不好，取决于「模板之间一致性」和「与日常话的分离度」，
  这两个量都要有录音才能算。真人录音一次 10 遍要 2 分钟，
  所以先用 TTS 合成一批候选做**相对排序**，只把排名靠前的拿给真人录。

  局限（必须记住）：
    - TTS 是同一个女声、过于干净 → 绝对距离偏乐观，**只看相对排名**
    - 判别阈值仍要靠真人录音 + enroll.py --calibrate
    - 判别基准：已知「小黑小黑」和「皮卡皮卡」真人实测打平（现场距离 0.472 / 0.468），
      如果本脚本给出截然不同的排序，说明它不可信

用法：
    py tools\\voice_word_screen.py                 # 默认 12 个候选
    py tools\\voice_word_screen.py --candidates 小黑宝,小豹,豆豆
    py tools\\voice_word_screen.py --rates -2,-1,0,1,2
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import uuid

import numpy as np

PCV = pathlib.Path(__file__).resolve().parents[1] / "services" / "pc-voice"
sys.path.insert(0, str(PCV))

import kws  # noqa: E402  （项目内模块，路径见上）

DEFAULT_CANDIDATES = [
    "小黑小黑",   # 现役，基准
    "皮卡皮卡",   # 今晚试过，实测与小黑打平
    "小黑宝",
    "小宝",
    "阿宝",
    "小豹",
    "嘿小黑",
    "小黑同学",
    "豆豆",
    "阿丘",
    "小安同学",
    "哈啰小黑",
]

# 负样本：日常真会说的短句（TTS 合成，只用于相对比较）
DEFAULT_NEGATIVES = [
    "打开书房灯", "关掉客厅灯", "把主卧灯调暗", "今天天气怎么样", "我回来了",
    "帮我放首歌", "声音小一点", "阅读模式", "电影模式", "我要睡觉了",
    "楼下有人吗", "空调开到二十六度", "明天早上七点叫我", "客厅灯太亮了", "关闭所有灯光",
    "给我讲个笑话", "现在几点了", "厨房的灯关了吗", "阳台窗户关一下", "电视音量调大",
    "播放下一曲", "导航去公司", "我饿了", "帮我定个闹钟", "窗帘拉开",
    "加湿器打开", "扫地机器人回充", "冰箱温度太低", "出门记得锁门", "洗衣机还要多久",
]

# 纯 ASCII 的合成脚本（项目中 .ps1 必须 ASCII，中文只走 UTF-8 的 JSON）
_SYNTH_PS1 = r"""
param([Parameter(Mandatory=$true)][string]$JobsJson)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$jobs = Get-Content -LiteralPath $JobsJson -Encoding UTF8 -Raw | ConvertFrom-Json
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$names = @($synth.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name })
if ($names -contains 'Microsoft Huihui Desktop') { $synth.SelectVoice('Microsoft Huihui Desktop') }
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$ok = 0
foreach ($j in $jobs) {
    try {
        $synth.Rate = [int]$j.rate
        $synth.SetOutputToWaveFile([string]$j.path, $fmt)
        $synth.Speak([string]$j.text)
        $synth.SetOutputToNull()
        $ok++
    } catch {
        Write-Output ("FAIL " + $j.text + " : " + $_.Exception.Message)
    }
}
Write-Output ("SYNTH_OK " + $ok + "/" + @($jobs).Count)
"""


def synth(texts_rates, outdir: pathlib.Path) -> list[pathlib.Path]:
    """用 powershell 5.1 的 SAPI 合成 16k/16bit/mono wav，返回文件路径列表（顺序同输入）。"""
    outdir.mkdir(parents=True, exist_ok=True)
    jobs, paths = [], []
    for idx, (text, rate) in enumerate(texts_rates):
        path = outdir / f"{idx:03d}.wav"
        jobs.append({"text": text, "rate": rate, "path": str(path)})
        paths.append(path)

    jobs_json = outdir / "jobs.json"
    jobs_json.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    ps1 = outdir / "synth.ps1"
    ps1.write_text(_SYNTH_PS1, encoding="ascii")

    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(ps1), "-JobsJson", str(jobs_json)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
    )
    for line in (proc.stdout or "").splitlines():
        if line.startswith("FAIL") or line.startswith("SYNTH_OK"):
            print("  " + line)
    if proc.returncode != 0:
        print((proc.stderr or "")[-500:])
    return [p for p in paths if p.exists()]


def load_feats(paths: list[pathlib.Path]) -> list[np.ndarray]:
    feats = []
    for p in paths:
        try:
            wav = kws.read_wav(p)
        except (ValueError, OSError):
            continue
        wav = kws.trim_silence(wav, threshold=0.02)
        f = kws.mfcc(wav)
        if f.shape[0] >= 20:
            feats.append(f)
    return feats


def evaluate(feats: list[np.ndarray], neg_tts: list[np.ndarray], neg_real: list[np.ndarray]) -> dict:
    pos = [kws.score([x for j, x in enumerate(feats) if j != i], f) for i, f in enumerate(feats)]
    pos_mean = float(np.mean(pos)) if pos else float("inf")
    pos_max = float(max(pos)) if pos else float("inf")
    neg_tts_min = min((kws.score(feats, n) for n in neg_tts), default=float("inf"))
    neg_real_min = min((kws.score(feats, n) for n in neg_real), default=float("inf"))
    return {
        "pos_mean": pos_mean,
        "pos_max": pos_max,
        "neg_tts": neg_tts_min,
        "neg_real": neg_real_min,
        "margin_tts": neg_tts_min - pos_max,
        "margin_real": neg_real_min - pos_max,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="候选唤醒词离线筛选（TTS 伪模板 + DTW）")
    ap.add_argument("--candidates", default=",".join(DEFAULT_CANDIDATES), help="逗号分隔的候选词")
    ap.add_argument("--rates", default="-2,-1,0,1,2", help="TTS 语速档位，逗号分隔（SAPI -10..10）")
    ap.add_argument("--no-real-negatives", action="store_true", help="不用真人负样本（cross-domain 列）")
    args = ap.parse_args()

    candidates = [c.strip() for c in args.candidates.split(",") if c.strip()]
    rates = [int(r) for r in args.rates.split(",") if r.strip()]
    neg_texts = DEFAULT_NEGATIVES

    # 不用 TemporaryDirectory：它按 0700 建目录，沙箱下会拒写，改成普通 mkdir + 尽力清理
    outdir = pathlib.Path(tempfile.gettempdir()) / f"kws_screen_{uuid.uuid4().hex[:8]}"
    outdir.mkdir(parents=True, exist_ok=True)
    try:
        plan = [(c, r) for c in candidates for r in rates]
        print(f"合成候选：{len(candidates)} 词 × {len(rates)} 语速 = {len(plan)} 条；负样本 {len(neg_texts)} 条")
        cand_paths = synth(plan, outdir)
        neg_plan = [(t, 0) for t in neg_texts]
        print(f"合成负样本：{len(neg_plan)} 条")
        neg_paths = synth(neg_plan, outdir / "neg")

        # 每条候选的 wav 对应 plan 的顺序
        groups = [cand_paths[i * len(rates):(i + 1) * len(rates)] for i in range(len(candidates))]
        neg_tts = load_feats(neg_paths)
        neg_real = [] if args.no_real_negatives else kws.load_templates(PCV / "negatives")
        print(f"可用：候选组 {sum(1 for g in groups if g)}，TTS 负样本特征 {len(neg_tts)}，真人负样本 {len(neg_real)}")

        rows = []
        for word, group in zip(candidates, groups):
            feats = load_feats(group)
            if len(feats) < 3:
                print(f"  ⚠ {word}: 只合成出 {len(feats)} 条可用，跳过")
                continue
            m = evaluate(feats, neg_tts, neg_real)
            dur = float(np.mean([f.shape[0] * 0.01 for f in feats]))
            rows.append((word, dur, len(feats), m))
    finally:
        shutil.rmtree(outdir, ignore_errors=True)

    rows.sort(key=lambda r: r[3]["margin_tts"], reverse=True)
    print("\n{:<10}{:>5}{:>4}{:>8}{:>8}{:>8}{:>9}{:>8}{:>9}".format(
        "候选", "时长", "条", "pos均值", "pos最大", "negTTS", "marginTTS", "neg真人", "margin真人"))
    for word, dur, n, m in rows:
        print("{:<10}{:>5.2f}{:>4}{:>8.3f}{:>8.3f}{:>8.3f}{:>+9.3f}{:>8.3f}{:>+9.3f}".format(
            word, dur, n, m["pos_mean"], m["pos_max"], m["neg_tts"], m["margin_tts"],
            m["neg_real"] if neg_real else 0.0, m["margin_real"] if neg_real else 0.0))

    print("\n注意：TTS 同声源 → pos 偏小、margin 偏乐观，只用于相对排序。")
    print("真值校准：小黑小黑/皮卡皮卡 真人实测现场距离 0.472 / 0.468（打平），两者排名不该拉开。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
