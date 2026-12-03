#!/usr/bin/env python3
"""Disk temperature monitor for Synology DSM."""
import glob
import json
import os
import re
import threading
import time
import termios
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

CONFIG_PATH = Path(os.environ.get("DISKTEMP_CONFIG", "/var/packages/DiskTempMonitor/var/config.json"))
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
    """Return DSM disk temperature files in stable bay order."""
    found = []
    for path in glob.glob("/run/synostorage/disks/sata[0-9]*/temperature"):
        match = re.fullmatch(r"/run/synostorage/disks/sata([0-9]+)/temperature", path)
        if match and os.path.isfile(path):
            found.append((int(match.group(1)), path))
    return sorted(found, key=lambda item: item[0])


def read_disk(path):
    """Read the temperature value published by DSM; no SMART access required."""
    try:
        raw = Path(path).read_text(encoding="ascii").strip()
        if not re.fullmatch(r"-?\\d+", raw):
            return None, "invalid temperature value"
        temp = int(raw)
        if not -20 <= temp <= 150:
            return None, "temperature out of range"
        return temp, None
    except OSError as exc:
        return None, str(exc)


def scan_once():
    rows = []
    for bay, path in list_disks():
        temp, error = read_disk(path)
        row = {"id": "disk%d" % bay, "temp": temp}
        if error:
            row["error"] = error
        rows.append(row)
    with state_lock:
        state["disks"] = rows
        state["updated"] = int(time.time())
        state["error"] = None if rows else "No DSM disk temperature files found"


def serial_devices():
    paths = []
    for pattern in ("/dev/ttyUSB*", "/dev/ttyACM*", "/dev/ttyS*"):
        paths.extend(glob.glob(pattern))
    return sorted(set(p for p in paths if os.path.exists(p)))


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
    while not stop_event.is_set():
        cfg = load_config()
        scan_once()
        with state_lock:
            payload = {"disks": [{"id": d["id"], "temp": d["temp"]} for d in state["disks"] if d["temp"] is not None]}
        try:
            send_serial(payload, cfg)
        except Exception as exc:
            with state_lock:
                state["error"] = "Serial: " + str(exc)
        stop_event.wait(cfg["interval"])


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
    server = ThreadingHTTPServer(("0.0.0.0", 8787), Handler)
    server.daemon_threads = True
    print("DiskTempMonitor listening on port 8787; interval=%s" % cfg["interval"], flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        server.server_close()


if __name__ == "__main__":
    main()
