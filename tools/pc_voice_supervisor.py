#!/usr/bin/env python3
"""PC 语音卫星守护进程 —— 登录后常驻、崩溃拉起、日志落盘（2026-12-13）。

satellite.py 自己只管听和识别；这个壳负责让它"一直在"：

  * 单实例锁：第二个实例拿不到锁直接退出，不会出现两条麦克风流
  * 崩溃拉起：satellite 退出（异常 / 被杀 / 麦克风掉了）就等几秒再起，
    连续"起来就退"做退避（3s → 6s → 12s → 24s → 30s 封顶），稳定跑过 60s 后重新从 3s 起
  * 日志落盘：satellite 的 stdout/stderr 全进 logs\\pc-voice.log（UTF-8，2 MB 轮转成 .1）
  * 判断状态不靠进程列表（沙箱看不到进程）：只看锁、pid 文件、日志尾

用法：
    pythonw tools\\pc_voice_supervisor.py        # 自启动入口（无窗口，由 HKCU Run / 启动文件夹调用）
    py tools\\pc_voice_supervisor.py             # 前台跑，Ctrl+C 停（也会把 satellite 带走）
    py tools\\pc_voice_supervisor.py --status    # 在跑吗 + 最后几行日志
    py tools\\pc_voice_supervisor.py --stop      # 让守护进程连同 satellite 一起退出

落盘文件（默认 <repo>\\logs\\，可用 --log-dir 改）：
    pc-voice.log    输出日志；pc-voice.pid / pc-voice.lock / pc-voice.stop 是运行态文件
"""

from __future__ import annotations

import argparse
import ctypes
import msvcrt
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SATELLITE = REPO / "services" / "pc-voice" / "satellite.py"
# 卫星要跑在 3.13 venv 里（sherpa-onnx 只有 cp37–cp313 轮子）；自启入口仍可能是 3.14
VENV_PYTHON = REPO / "services" / "pc-voice" / ".venv" / "Scripts" / "python.exe"
LOG_MAX_BYTES = 2 * 1024 * 1024
RESTART_MIN, RESTART_MAX = 3.0, 30.0     # 秒；退避上下限
STABLE_SECONDS = 60.0                    # 跑过这么久算"没崩"，退避归零
CREATE_NO_WINDOW = 0x08000000


def stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Log:
    """按 UTF-8 追加；轮转时关闭重开，子进程的句柄只在两轮之间失效。"""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.stream = open(path, "ab")

    def write(self, line: str) -> None:
        self.stream.write((line.rstrip("\n") + "\n").encode("utf-8"))
        self.stream.flush()

    def note(self, text: str) -> None:
        self.write(f"[{stamp()}] [supervisor] {text}")

    def rotate_if_big(self) -> None:
        try:
            if self.path.stat().st_size <= LOG_MAX_BYTES:
                return
        except OSError:
            return
        self.stream.close()
        backup = self.path.with_suffix(".1.log")
        try:
            backup.unlink(missing_ok=True)
            self.path.rename(backup)
        except OSError:
            pass
        self.stream = open(self.path, "ab")

    def close(self) -> None:
        try:
            self.stream.close()
        except OSError:
            pass


def read_tail(path: Path, lines: int = 12) -> list[str]:
    """只读日志尾巴（不碰写句柄：沙箱里连打开都有权限问题）。"""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ["(还没有日志文件)"]
    except OSError as exc:
        return [f"(读不到日志: {exc})"]
    return raw.splitlines()[-lines:]


def acquire_lock(path: Path):
    """拿单实例锁。拿到返回开着的文件句柄（进程退出系统自动释放），拿不到返回 None。"""
    handle = open(path, "a+b")
    try:
        handle.seek(1)                 # 锁头一个字节，避开空文件边界
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return handle
    except OSError:
        handle.close()
        return None


def pid_alive(pid: int) -> bool | None:
    """True/False 明确；None = 没权限问（沙箱里常见），此时别当证据。"""
    handle = ctypes.windll.kernel32.OpenProcess(0x00100000 | 0x1000, False, pid)  # SYNCHRONIZE|QUERY_LIMITED
    if not handle:
        return None
    try:
        return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def lock_state(lock_path: Path) -> tuple[bool | None, str]:
    """True = 锁被占用（在跑）；False = 空闲；None = 锁文件打不开（权限问题，别当证据）。"""
    try:
        probe = acquire_lock(lock_path)
    except OSError as exc:
        return None, str(exc)
    if probe is None:
        return True, ""
    probe.close()
    return False, ""


def child_env() -> dict:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"   # 否则中文按 GBK 写进日志
    env["PYTHONUNBUFFERED"] = "1"       # 否则 print 攒满 8 KB 才落盘，"常听中"迟迟不见
    return env


def child_python() -> str:
    """有 venv 用 venv 的解释器，没有就用当前解释器（保持旧行为）。"""
    return str(VENV_PYTHON) if VENV_PYTHON.exists() else sys.executable


def cmd_status(log_dir: Path) -> int:
    # 日志里可能出现 GBK 编不了的字符（识别文本/符号）；打印时替换而不是崩掉
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    lock_path = log_dir / "pc-voice.lock"
    pid_path = log_dir / "pc-voice.pid"
    log_path = log_dir / "pc-voice.log"

    running, why = lock_state(lock_path)
    if running is True:
        print("状态: 在跑（单实例锁被占用）")
    elif running is False:
        print("状态: 没在跑（单实例锁空闲）")
    else:
        print(f"状态: 查不到（锁文件打不开：{why}）")

    if pid_path.exists():
        try:
            pid = int(pid_path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            pid = -1
        if pid > 0:
            alive = pid_alive(pid)
            verdict = {True: "活着", False: "已不在", None: "查不到（权限）"}[alive]
            print(f"pid : {pid} → {verdict}")
    print(f"日志: {log_path}")
    for line in read_tail(log_path, 12):
        print("  " + line)
    return {True: 0, False: 1, None: 2}[running]


def cmd_stop(log_dir: Path) -> int:
    lock_path = log_dir / "pc-voice.lock"
    stop_path = log_dir / "pc-voice.stop"
    running, why = lock_state(lock_path)
    if running is False:
        stop_path.unlink(missing_ok=True)
        print("没在跑，无需停止")
        return 0
    if running is None:
        print(f"查不到状态（锁文件打不开：{why}），换个不沙箱的终端再试")
        return 2
    try:
        stop_path.write_text(stamp(), encoding="utf-8")
    except OSError as exc:
        print(f"发不出停止信号（写不进 {stop_path}：{exc}），换个不沙箱的终端再试")
        return 2
    print("已发停止信号，等它收尾…")
    for _ in range(40):
        if lock_state(lock_path)[0] is False:
            stop_path.unlink(missing_ok=True)
            print("已退出")
            return 0
        time.sleep(0.2)
    print("4 秒内没退（可能卡在录音），稍后再 --status 看看")
    return 1


def run_forever(log_dir: Path, restart_delay: float = RESTART_MIN, max_restarts: int = 0) -> int:
    lock_path, pid_path, stop_path = log_dir / "pc-voice.lock", log_dir / "pc-voice.pid", log_dir / "pc-voice.stop"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        stop_path.unlink(missing_ok=True)      # 上一轮留下的停止信号不该影响这次启动
        log = Log(log_dir / "pc-voice.log")
    except OSError as exc:
        print(f"日志目录不可写（{log_dir}）：{exc}")
        return 2

    lock = acquire_lock(lock_path)
    if lock is None:
        print("已有实例在跑（单实例锁被占用），本进程退出")
        log.close()
        return 0

    if not SATELLITE.exists():
        log.note(f"找不到 {SATELLITE}，退出")
        log.close()
        lock.close()
        return 1

    log.note(f"守护启动 pid={os.getpid()} satellite={SATELLITE}")
    python = child_python()
    if python == sys.executable:
        log.note(f"python={python}")
    else:
        log.note(f"python={python}（venv；守护自己是 {sys.executable}）")

    pid_path.write_text(str(os.getpid()), encoding="utf-8")
    fails = 0
    restarts = 0
    try:
        while True:
            log.rotate_if_big()
            log.note("启动 satellite…")
            started = time.time()
            proc = subprocess.Popen(
                [python, str(SATELLITE)],
                cwd=str(SATELLITE.parent),          # satellite 用相对路径 import kws_sherpa
                stdin=subprocess.DEVNULL,
                stdout=log.stream,
                stderr=subprocess.STDOUT,
                env=child_env(),
                creationflags=CREATE_NO_WINDOW,
            )
            log.note(f"satellite pid={proc.pid}")

            while proc.poll() is None:
                if stop_path.exists():
                    log.note("收到停止信号 → 结束 satellite")
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                    break
                time.sleep(1)

            code = proc.poll()
            uptime = time.time() - started
            if stop_path.exists():
                log.note(f"satellite 退出（code={code}，运行 {uptime:.0f}s）→ 守护进程按停止信号结束")
                break

            restarts += 1
            if max_restarts and restarts >= max_restarts:
                log.note(f"satellite 退出（code={code}）→ 已到 --max-restarts={max_restarts}，守护进程退出")
                break

            fails = 0 if uptime >= STABLE_SECONDS else fails + 1
            delay = min(RESTART_MAX, RESTART_MIN * (2 ** (fails - 1))) if fails else RESTART_MIN
            delay = max(delay, restart_delay)
            log.note(f"satellite 退出（code={code}，运行 {uptime:.0f}s）→ {delay:.0f}s 后拉起")
            deadline = time.time() + delay
            while time.time() < deadline and not stop_path.exists():
                time.sleep(0.2)
    except KeyboardInterrupt:
        log.note("Ctrl+C → 守护进程退出")
    finally:
        pid_path.unlink(missing_ok=True)
        stop_path.unlink(missing_ok=True)
        log.note("守护进程已退出")
        log.close()
        lock.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="PC 语音卫星守护（登录常驻 / 崩溃拉起 / 日志落盘）")
    parser.add_argument("--log-dir", default=str(REPO / "logs"), help="日志与运行态文件放哪（默认 <repo>\\logs）")
    parser.add_argument("--restart-delay", type=float, default=RESTART_MIN, help="最小重启间隔秒数")
    parser.add_argument("--max-restarts", type=int, default=0, help="最多拉起几次后放弃（0=无限，默认）")
    parser.add_argument("--status", action="store_true", help="看状态 + 日志尾")
    parser.add_argument("--stop", action="store_true", help="停止守护进程（连同 satellite）")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    if args.status:
        return cmd_status(log_dir)
    if args.stop:
        return cmd_stop(log_dir)
    return run_forever(log_dir, restart_delay=args.restart_delay, max_restarts=args.max_restarts)


if __name__ == "__main__":
    sys.exit(main())
