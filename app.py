#!/usr/bin/env python3
"""Disk temperature monitor for Synology DSM."""
import glob
import json
import os
import re
import subprocess
import threading
import time
import termios
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

CONFIG_PATH = Path(os.environ.get("DISKTEMP_CONFIG", "/var/packages/DiskTempMonitor/var/config.json"))
SMARTCTL = os.environ.get("DISKTEMP_SMARTCTL", "/usr/sbin/smartctl")
DEFAULTS = {"interval": 30, "serial_port": "", "baudrate": 115200}
state_lock = threading.Lock()
state = {"disks": [], "updated": None, "error": None}
stop_event = threading.Event()


def load_config():
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        cfg = DEFAULTS.copy()
        cfg.update(data if isinstance(data, dict) else {})
    except Exception:
        cfg = DEFAULTS.copy()
    cfg["interval"] = max(5, min(3600, int(cfg.get("interval", 30))))
    cfg["baudrate"] = int(cfg.get("baudrate", 115200))
    if cfg["baudrate"] not in (9600, 19200, 38400, 57600, 115200):
        cfg["baudrate"] = 115200
    if not isinstance(cfg.get("serial_port"), str):
        cfg["serial_port"] = ""
    return cfg


def save_config(cfg):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(CONFIG_PATH))


def list_disks():
    found = []
    patterns = ("/dev/sata[0-9]*", "/dev/nvme[0-9]*n[0-9]*", "/dev/sd[a-z]")
    for pattern in patterns:
        for path in glob.glob(pattern):
            if not os.path.exists(path):
                continue
            if pattern.startswith("/dev/sata") and not re.fullmatch(r"/dev/sata[0-9]+", path):
                continue
            if pattern.startswith("/dev/nvme") and not re.fullmatch(r"/dev/nvme[0-9]+n[0-9]+", path):
                continue
            if path not in found:
                found.append(path)
    def key(path):
        m = re.search(r"([0-9]+)$", path)
        if "/dev/sata" in path:
            return (0, int(m.group(1)) if m else 0, path)
        if "/dev/nvme" in path:
            nums = re.findall(r"[0-9]+", path)
            return (1, tuple(int(x) for x in nums), path)
        return (2, path)
    return sorted(found, key=key)


def extract_temperature(doc):
    candidates = [
        doc.get("temperature", {}).get("current") if isinstance(doc.get("temperature"), dict) else None,
        doc.get("nvme_smart_health_information_log", {}).get("temperature") if isinstance(doc.get("nvme_smart_health_information_log"), dict) else None,
        doc.get("scsi_temperature"),
    ]
    for item in candidates:
        if isinstance(item, (int, float)) and -20 <= item <= 150:
            return int(round(item))
    table = doc.get("ata_smart_attributes", {}).get("table", [])
    for attr in table:
        if attr.get("id") in (190, 194):
            raw = attr.get("raw", {})
            value = raw.get("value") if isinstance(raw, dict) else None
            if isinstance(value, (int, float)) and 0 <= value <= 150:
                return int(value)
            text_value = raw.get("string") if isinstance(raw, dict) else ""
            match = re.match(r"\s*(\d+)", str(text_value))
            if match and 0 <= int(match.group(1)) <= 150:
                return int(match.group(1))
    return None


def read_disk(path):
    """Read the temperature published by DSM for the matching SATA bay."""
    match = re.fullmatch(r"/dev/sata([0-9]+)", path)
    if not match:
        return None, "DSM temperature is unavailable for this device"
    temperature_path = Path("/run/synostorage/disks") / ("sata" + match.group(1)) / "temperature"
    try:
        raw = temperature_path.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"-?\d+", raw):
            return None, "invalid DSM temperature value"
        temp = int(raw)
        if not -20 <= temp <= 150:
            return None, "DSM temperature out of range"
        return temp, None
    except OSError as exc:
        return None, str(exc)


def scan_once():
    rows = []
    for index, path in enumerate(list_disks(), 1):
        temp, error = read_disk(path)
        row = {"id": "disk%d" % index, "temp": temp}
        if error:
            row["error"] = error
        rows.append(row)
    with state_lock:
        state["disks"] = rows
        state["updated"] = int(time.time())
        state["error"] = None if rows else "No supported disk devices found"


def serial_device_details():
    """Return serial ports with human-readable USB/sysfs identification."""
    paths = []
    for pattern in ("/dev/ttyUSB*", "/dev/ttyACM*"):
        paths.extend(glob.glob(pattern))

    devices = []
    for path in sorted(set(p for p in paths if os.path.exists(p))):
        name = os.path.basename(path)
        details = {}
        sysfs = Path("/sys/class/tty") / name / "device"
        try:
            current = sysfs.resolve()
            for parent in [current, *list(current.parents)[:6]]:
                for key in ("manufacturer", "product", "idVendor", "idProduct", "interface", "serial"):
                    if key not in details:
                        try:
                            value = (parent / key).read_text(encoding="utf-8").strip()
                            if value:
                                details[key] = value
                        except OSError:
                            pass
        except OSError:
            pass

        if name.startswith("ttyUSB"):
            kind = "USB-UART"
        elif name.startswith("ttyACM"):
            kind = "USB CDC/ACM"
        else:
            kind = "Последовательный порт NAS"

        description = " ".join(x for x in (details.get("manufacturer"), details.get("product")) if x)
        if not description:
            description = kind + " (описание не предоставлено драйвером)"
        ids = ""
        if details.get("idVendor") and details.get("idProduct"):
            ids = "%s:%s" % (details["idVendor"], details["idProduct"])
        devices.append({
            "path": path,
            "label": "%s — %s" % (path, description),
            "description": description,
            "kind": kind,
            "vid_pid": ids,
            "interface": details.get("interface", ""),
            "serial": details.get("serial", ""),
        })
    return devices


def serial_devices():
    return [device["path"] for device in serial_device_details()]


def send_serial(payload, cfg):
    port = cfg.get("serial_port", "")
    if not port:
        return
    if port not in serial_devices():
        raise ValueError("Selected serial port is not present")
    baud_map = {9600: termios.B9600, 19200: termios.B19200, 38400: termios.B38400,
                57600: termios.B57600, 115200: termios.B115200}
    fd = os.open(port, os.O_WRONLY | os.O_NOCTTY)
    try:
        attrs = termios.tcgetattr(fd)
        attrs[0] = 0
        attrs[1] = 0
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0
        attrs[4] = baud_map[cfg["baudrate"]]
        attrs[5] = baud_map[cfg["baudrate"]]
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = 10
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        os.write(fd, (json.dumps(payload, separators=(",", ":")) + "\r\n").encode("utf-8"))
    finally:
        os.close(fd)


def worker():
    """Refresh DSM temperatures frequently; send serial data on configured interval."""
    last_serial_send = 0.0
    while not stop_event.is_set():
        cfg = load_config()
        scan_once()
        now = time.monotonic()
        if now - last_serial_send >= cfg["interval"]:
            with state_lock:
                payload = {"disks": [{"id": d["id"], "temp": d["temp"]} for d in state["disks"] if d["temp"] is not None]}
            try:
                send_serial(payload, cfg)
            except Exception as exc:
                with state_lock:
                    state["error"] = "Serial: " + str(exc)
            last_serial_send = now
        stop_event.wait(5)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/state":
            with state_lock:
                result = dict(state)
            cfg = load_config()
            result["config"] = cfg
            result["serial_devices"] = serial_devices()
            result["serial_ports"] = serial_device_details()
            self.send_json(result)
        elif path == "/":
            try:
                body = (Path(__file__).parent / "web" / "index.html").read_bytes()
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/settings":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 2 or length > 4096:
                raise ValueError("Invalid request size")
            incoming = json.loads(self.rfile.read(length).decode("utf-8"))
            cfg = load_config()
            if "interval" in incoming:
                cfg["interval"] = max(5, min(3600, int(incoming["interval"])))
            if "serial_port" in incoming:
                port = str(incoming["serial_port"])
                if port and port not in serial_devices():
                    raise ValueError("Unknown serial port")
                cfg["serial_port"] = port
            if "baudrate" in incoming:
                baud = int(incoming["baudrate"])
                if baud not in (9600, 19200, 38400, 57600, 115200):
                    raise ValueError("Unsupported baud rate")
                cfg["baudrate"] = baud
            save_config(cfg)
            self.send_json({"ok": True, "config": cfg})
        except Exception as exc:
            self.send_json({"ok": False, "error": str(exc)}, 400)


def main():
    cfg = load_config()
    threading.Thread(target=worker, daemon=True).start()
    http_port = int(os.environ.get("DISKTEMP_HTTP_PORT", "8787"))
    server = ThreadingHTTPServer(("0.0.0.0", http_port), Handler)
    server.daemon_threads = True
    print("DiskTempMonitor listening on port %s; interval=%s" % (http_port, cfg["interval"]), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        server.server_close()


if __name__ == "__main__":
    main()
