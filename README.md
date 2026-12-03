# Synology Disk Temperature Monitor

**Version:** 0.2.0  
**Target:** Synology DSM 7.2+ (initial development target: SA6400 / DSM 7.4)

A DSM package that reads disk temperatures using `smartctl`, shows them in a small web UI, and optionally sends them over USB serial as JSON:

```json
{"disks":[{"id":"disk1","temp":34},{"id":"disk2","temp":36}]}
```

Disk IDs are assigned as `disk1`, `disk2`, ... in stable device order; Linux device names are not sent to the ESP.

## Build

Pushes to `main` and version tags trigger GitHub Actions. The workflow creates an SPK artifact. Download it from the workflow run's **Artifacts** section.

The outer SPK is an uncompressed TAR containing `INFO`, `package.tgz`, `scripts/`, and `conf/`. The inner `package.tgz` is gzip-compressed.

## Runtime

- Web UI: `http://NAS-IP:8787/`
- Refresh interval is configurable in the UI.
- Serial output is one JSON object followed by CRLF.
- Supported serial device patterns: `/dev/ttyUSB*`, `/dev/ttyACM*`, and `/dev/ttyS*`.
- SMART devices are discovered from Synology bay aliases (`/dev/sataN`) first, then NVMe and `/dev/sdX`.

## Important limitations

This is an initial 0.2.0 build, not yet validated on a physical SA6400. DSM package privilege rules, availability and path of `smartctl`, bay-to-device mapping, and permissions for SMART and serial access must be verified on the target NAS. The package does not install drivers or alter disk settings.

The HTTP interface currently has no authentication. Keep port 8787 on a trusted LAN and restrict it with the DSM firewall if needed.

## Manual checks on NAS

After installation, check the package log and verify that `smartctl -j -a /dev/sata1` (or the relevant device path) works under the package service identity. Then select the serial port in the UI and confirm JSON reception on the ESP-side serial monitor.
