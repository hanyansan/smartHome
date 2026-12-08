# -*- coding: utf-8 -*-
"""
语音模块串口 -> Home Assistant 桥接程序

数据流:
    SNR991X 语音模块 (UART0, 9600 8N1)
        -> 帧 F4 ... FB（cmd_id 取尾巴前最后一个字节）
        -> config.json 的 mapping[cmd_id].actions
        -> backend = "rest"  : 直接调用 HA REST API
           backend = "mqtt"  : 发布事件到 MQTT topic，由 HA 自动化消费

用法:
    py bridge.py --list-ports          # 列出可用串口
    py bridge.py --selftest 11         # 不接硬件，模拟收到 cmd_id=11
    py bridge.py --probe               # 查询 HA 里所有 light.* 实体
    py bridge.py                       # 正常启动（读 config.json）
    py bridge.py --dry-run             # 只打印将要执行的动作

依赖: pyserial（必需），paho-mqtt（仅 mqtt 后端）
"""

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

BRIDGE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = os.path.join(BRIDGE_DIR, "config.json")

_log_lock = threading.Lock()
_log_file = None


def setup_console():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def log(message):
    line = "[%s] %s" % (datetime.now().strftime("%H:%M:%S"), message)
    with _log_lock:
        print(line, flush=True)
        if _log_file:
            try:
                with open(_log_file, "a", encoding="utf-8") as fp:
                    fp.write(line + "\n")
            except OSError:
                pass


class Config(object):
    """config.json 读取器，支持环境变量覆盖敏感项。"""

    def __init__(self, data):
        self.raw = data
        serial_cfg = data.get("serial", {})
        self.port = serial_cfg.get("port", "COM3")
        self.baudrate = int(serial_cfg.get("baudrate", 9600))
        self.bytesize = int(serial_cfg.get("bytesize", 8))
        self.parity = serial_cfg.get("parity", "N")
        self.stopbits = int(serial_cfg.get("stopbits", 1))
        self.read_timeout = float(serial_cfg.get("read_timeout", 0.2))

        frame_cfg = data.get("frame", {})
        self.head = int(str(frame_cfg.get("head", "F4")), 16)
        self.tail = int(str(frame_cfg.get("tail", "FB")), 16)
        self.max_len = int(frame_cfg.get("max_len", 16))

        runtime = data.get("runtime", {})
        self.backend = os.environ.get("VOICE_BACKEND", runtime.get("backend", "rest"))
        self.dedupe_ms = int(runtime.get("dedupe_ms", 800))
        self.dry_run = bool(runtime.get("dry_run", False))
        self.log_file = runtime.get("log_file", "")

        ha = data.get("ha", {})
        self.ha_base_url = os.environ.get("HA_BASE_URL", ha.get("base_url", "http://localhost:8123")).rstrip("/")
        self.ha_token = os.environ.get("HA_TOKEN", ha.get("token", ""))

        mqtt = data.get("mqtt", {})
        self.mqtt_host = mqtt.get("host", "localhost")
        self.mqtt_port = int(mqtt.get("port", 1883))
        self.mqtt_username = mqtt.get("username", "")
        self.mqtt_password = mqtt.get("password", "")
        self.mqtt_topic = mqtt.get("topic", "smarthome/voice/cmd")

        self.mapping = data.get("mapping", {})

    def entry(self, cmd_id):
        return self.mapping.get(str(cmd_id))

    def mapping_file(self):
        return os.path.join(BRIDGE_DIR, "mapping.json")


def load_config(path):
    with open(path, "r", encoding="utf-8-sig") as fp:
        return Config(json.load(fp))


class FrameParser(object):
    """从串口字节流里切出 <head> ... <tail> 帧。

    兼容两种既有格式:
        F4 F5 <cmd_id> FB   (cn.sna uart_config: header F4 F5, trailer FB)
        F4 06 <cmd_id> FB   (SDK init/system_hook.c 现存生成代码)
    两种都取 tail 之前的最后一个字节作为 cmd_id。
    """

    def __init__(self, head, tail, max_len=16):
        self.head = head
        self.tail = tail
        self.max_len = max_len
        self.reset()

    def reset(self):
        self.in_frame = False
        self.buf = bytearray()

    def feed(self, byte):
        if not self.in_frame:
            if byte == self.head:
                self.in_frame = True
                self.buf = bytearray()
            return None

        self.buf.append(byte)
        if byte == self.tail:
            payload = bytes(self.buf[:-1])
            self.reset()
            if not payload:
                return None
            return payload

        if len(self.buf) > self.max_len:
            log("帧超长丢弃: %s" % self.buf.hex(" ").upper())
            self.reset()
        return None


class HaRestClient(object):
    """最小可用的 Home Assistant REST 客户端（只用标准库）。"""

    def __init__(self, base_url, token, timeout=10):
        self.base_url = base_url
        self.token = token
        self.timeout = timeout

    def _request(self, method, path, payload=None):
        url = self.base_url + path
        data = None
        headers = {
            "Authorization": "Bearer " + self.token,
            "Content-Type": "application/json",
        }
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")

    def call_service(self, domain, service, data):
        status, body = self._request("POST", "/api/services/%s/%s" % (domain, service), data or {})
        log("HA %s.%s -> HTTP %s" % (domain, service, status))
        return status, body

    def states(self, domain=None):
        status, body = self._request("GET", "/api/states")
        items = json.loads(body) if body else []
        if domain:
            items = [i for i in items if i.get("entity_id", "").startswith(domain + ".")]
        return items


class MqttPublisher(object):
    """MQTT 后端：把语音事件发布到 topic，由 HA 自动化/模板消费。"""

    def __init__(self, host, port, username="", password=""):
        import paho.mqtt.client as mqtt  # 延迟导入，rest 后端不要求安装

        self.client = mqtt.Client()
        if username:
            self.client.username_pw_set(username, password)
        self.client.connect(host, port, keepalive=30)
        self.client.loop_start()

    def publish(self, topic, payload):
        text = json.dumps(payload, ensure_ascii=False)
        info = self.client.publish(topic, text, qos=1)
        info.wait_for_publish(timeout=5)
        log("MQTT %s <- %s" % (topic, text))

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()


class Bridge(object):
    def __init__(self, config):
        self.cfg = config
        self.rest = None
        self.mqtt = None
        self.last_cmd = None
        self.last_time = 0.0

        if self.cfg.dry_run:
            log("dry-run 模式：只打印动作，不调用 HA/MQTT")
            return
        if self.cfg.backend == "rest":
            if not self.cfg.ha_token or self.cfg.ha_token.startswith("PUT_"):
                raise SystemExit("缺少 HA 长期令牌：请设置环境变量 HA_TOKEN，或修改 config.json 的 ha.token")
            self.rest = HaRestClient(self.cfg.ha_base_url, self.cfg.ha_token)
        elif self.cfg.backend == "mqtt":
            self.mqtt = MqttPublisher(
                self.cfg.mqtt_host, self.cfg.mqtt_port,
                self.cfg.mqtt_username, self.cfg.mqtt_password,
            )
        else:
            raise SystemExit("未知 backend: %s（可选 rest / mqtt）" % self.cfg.backend)

    def is_duplicate(self, cmd_id):
        now = time.time()
        if self.last_cmd == cmd_id and (now - self.last_time) * 1000 < self.cfg.dedupe_ms:
            self.last_time = now
            return True
        self.last_cmd = cmd_id
        self.last_time = now
        return False

    def handle(self, payload):
        cmd_id = payload[-1]
        hex_frame = "%02X %s %02X" % (self.cfg.head, payload.hex(" ").upper(), self.cfg.tail)
        entry = self.cfg.entry(cmd_id)
        name = entry.get("name", "未定义") if entry else "未定义"

        if self.is_duplicate(cmd_id):
            log("收到 cmd_id=%d (%s) 帧[%s] -> 去重忽略" % (cmd_id, name, hex_frame))
            return
        log("收到 cmd_id=%d (%s) 帧[%s]" % (cmd_id, name, hex_frame))

        if not entry:
            log("  ! config.json 的 mapping 里没有 cmd_id=%d，忽略" % cmd_id)
            return

        actions = entry.get("actions") or []
        if not actions:
            log("  (该命令暂无动作配置)")
            return
        for action in actions:
            self.run_action(
                cmd_id, name,
                action.get("domain", "script"),
                action.get("service", "turn_on"),
                action.get("data", {}) or {},
            )

    def run_action(self, cmd_id, name, domain, service, data):
        if self.cfg.dry_run:
            log("  [dry-run] 将调用 %s.%s %s" % (domain, service, json.dumps(data, ensure_ascii=False)))
            return
        if self.rest:
            try:
                self.rest.call_service(domain, service, data)
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")
                log("  ! HA 返回 %s: %s" % (exc.code, body[:300]))
            except Exception as exc:  # 网络异常不退出，等下一条命令
                log("  ! 调用 HA 失败: %r" % (exc,))
            return
        if self.mqtt:
            self.mqtt.publish(self.cfg.mqtt_topic, {
                "cmd_id": cmd_id,
                "name": name,
                "domain": domain,
                "service": service,
                "data": data,
                "ts": datetime.now().isoformat(timespec="seconds"),
            })


def cmd_list_ports():
    from serial.tools import list_ports

    ports = list(list_ports.comports())
    if not ports:
        print("没有检测到串口设备")
        return 1
    for p in ports:
        print("%-8s %s" % (p.device, p.description))
    return 0


def cmd_probe(cfg):
    if not cfg.ha_token or cfg.ha_token.startswith("PUT_"):
        print("请先设置环境变量 HA_TOKEN（HA → 左下角用户 → 长期访问令牌）")
        return 1
    states = HaRestClient(cfg.ha_base_url, cfg.ha_token).states("light")
    if not states:
        print("HA 里没有 light.* 实体（或令牌无效、HA 未运行）")
        return 1
    print("共 %d 个 light 实体：" % len(states))
    for item in sorted(states, key=lambda x: x["entity_id"]):
        attrs = item.get("attributes", {})
        print("  %-55s %-8s %s" % (item["entity_id"], item["state"], attrs.get("friendly_name", "")))
    return 0


def cmd_selftest(cfg, cmd_id):
    """不接硬件，直接注入一条命令，验证 mapping 与 HA 调用是否打通。"""
    Bridge(cfg).handle(bytes([0xF5, cmd_id]))
    return 0


def run_serial(cfg):
    import serial

    parser = FrameParser(cfg.head, cfg.tail, cfg.max_len)
    bridge = Bridge(cfg)

    log("打开串口 %s @ %d 8%s%d" % (cfg.port, cfg.baudrate, cfg.parity, cfg.stopbits))
    with serial.Serial(
        port=cfg.port,
        baudrate=cfg.baudrate,
        bytesize=cfg.bytesize,
        parity=cfg.parity,
        stopbits=cfg.stopbits,
        timeout=cfg.read_timeout,
    ) as ser:
        log("就绪，等待语音命令（Ctrl+C 退出）")
        while True:
            chunk = ser.read(64)
            if not chunk:
                continue
            for byte in chunk:
                payload = parser.feed(byte)
                if payload is not None:
                    bridge.handle(payload)


def main():
    parser = argparse.ArgumentParser(description="语音模块串口 -> Home Assistant 桥接")
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="配置文件路径")
    parser.add_argument("--port", help="覆盖串口号，如 COM5")
    parser.add_argument("--backend", choices=["rest", "mqtt"], help="覆盖 runtime.backend")
    parser.add_argument("--dry-run", action="store_true", help="只打印动作，不实际调用")
    parser.add_argument("--list-ports", action="store_true", help="列出可用串口")
    parser.add_argument("--probe", action="store_true", help="列出 HA 里的 light 实体")
    parser.add_argument("--selftest", type=int, metavar="CMD_ID", help="模拟收到指定 cmd_id")
    args = parser.parse_args()

    setup_console()

    if args.list_ports:
        return cmd_list_ports()

    cfg = load_config(args.config)
    global _log_file
    if cfg.log_file:
        _log_file = cfg.log_file if os.path.isabs(cfg.log_file) else os.path.join(BRIDGE_DIR, cfg.log_file)

    if args.port:
        cfg.port = args.port
    if args.backend:
        cfg.backend = args.backend
    if args.dry_run:
        cfg.dry_run = True

    log("配置: %s | 串口 %s @ %d | backend=%s | dry_run=%s"
        % (args.config, cfg.port, cfg.baudrate, cfg.backend, cfg.dry_run))

    if args.probe:
        return cmd_probe(cfg)
    if args.selftest is not None:
        return cmd_selftest(cfg, args.selftest)

    try:
        run_serial(cfg)
    except KeyboardInterrupt:
        log("已退出")
    except ImportError:
        log("缺少 pyserial，请执行: py -m pip install -r requirements.txt")
        return 1
    except Exception as exc:
        log("串口异常: %r（检查 COM 号是否被占用）" % (exc,))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
