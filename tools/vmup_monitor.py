# -*- coding: utf-8 -*-
"""
语音模块串口抓帧工具（验证语音模块到底发了什么）

用途：
  1. 确认串口号与波特率是否正确
  2. 记录真实帧格式（F4 F5 xx FB / F4 06 xx FB / 其它），据此校正
     HA 自动化里的帧映射（homeassistant/config/automations.yaml）
  3. 主动发送一条测试帧（原串口桥已删除，这里只用于核对帧格式）

用法：
  py vmup_monitor.py --list-ports
  py vmup_monitor.py --port COM4                      # 9600 8N1，持续监听
  py vmup_monitor.py --port COM4 --raw                # 顺便打印原始字节流
  py vmup_monitor.py --port COM4 --send "F4 F5 0B FB" # 发一帧（不需要桥接程序在跑）
"""

import argparse
import sys
import time
from datetime import datetime

HEAD = 0xF4
TAIL = 0xFB


def setup_console():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def stamp():
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def list_ports():
    from serial.tools import list_ports as lp

    ports = list(lp.comports())
    if not ports:
        print("没有检测到串口设备")
        return 1
    for p in ports:
        print("%-8s %s  [hwid=%s]" % (p.device, p.description, p.hwid))
    return 0


def monitor(port, baud, raw, max_len):
    import serial

    buf = bytearray()
    in_frame = False
    frames = 0

    print("%s 打开 %s @ %d 8N1，Ctrl+C 结束" % (stamp(), port, baud))
    with serial.Serial(port=port, baudrate=baud, bytesize=8, parity="N", stopbits=1, timeout=0.1) as ser:
        while True:
            chunk = ser.read(256)
            if not chunk:
                continue
            if raw:
                print("%s RAW %s" % (stamp(), chunk.hex(" ").upper()), flush=True)
            for byte in chunk:
                if not in_frame:
                    if byte == HEAD:
                        in_frame = True
                        buf = bytearray([byte])
                    continue
                buf.append(byte)
                if byte == TAIL:
                    in_frame = False
                    frames += 1
                    payload = bytes(buf[1:-1])
                    if payload:
                        print("%s 帧 #%d: %s   payload=%s  cmd_id=%d (0x%02X)"
                              % (stamp(), frames, buf.hex(" ").upper(),
                                 payload.hex(" ").upper(), payload[-1], payload[-1]),
                              flush=True)
                    else:
                        print("%s 帧 #%d: %s   无 payload（唤醒/超时等空帧）"
                              % (stamp(), frames, buf.hex(" ").upper()), flush=True)
                    buf = bytearray()
                elif len(buf) > max_len:
                    print("%s 丢弃超长序列: %s" % (stamp(), buf.hex(" ").upper()), flush=True)
                    in_frame = False
                    buf = bytearray()


def send(port, baud, hex_text):
    import serial

    data = bytes(int(x, 16) for x in hex_text.replace(",", " ").split())
    with serial.Serial(port=port, baudrate=baud, bytesize=8, parity="N", stopbits=1, timeout=0.2) as ser:
        ser.write(data)
        ser.flush()
    print("%s 已发送 %s" % (stamp(), data.hex(" ").upper()))
    return 0


def main():
    parser = argparse.ArgumentParser(description="SNR991X 语音模块串口抓帧")
    parser.add_argument("--port", help="串口号，如 COM4")
    parser.add_argument("--baud", type=int, default=9600, help="波特率，默认 9600")
    parser.add_argument("--list-ports", action="store_true", help="列出串口")
    parser.add_argument("--raw", action="store_true", help="打印原始字节")
    parser.add_argument("--max-len", type=int, default=16, help="单帧最大字节数")
    parser.add_argument("--send", help='发送测试帧，如 "F4 F5 0B FB"')
    args = parser.parse_args()

    setup_console()

    if args.list_ports:
        return list_ports()
    if not args.port:
        parser.print_help()
        return 1

    if args.send:
        return send(args.port, args.baud, args.send)

    try:
        monitor(args.port, args.baud, args.raw, args.max_len)
    except KeyboardInterrupt:
        print("\n%s 结束" % stamp())
    except ImportError:
        print("缺少 pyserial：py -m pip install pyserial")
        return 1
    except Exception as exc:
        print("串口异常: %r（COM 号被占用或不存在）" % (exc,))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
