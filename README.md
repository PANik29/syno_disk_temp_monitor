# Synology Disk Temperature Monitor

**Version:** 0.2.0  
**Target:** Synology DSM 7.2+ (initial development target: SA6400 / DSM 7.4)

A DSM package that reads disk temperatures using DSM's published temperature files (`/run/synostorage/disks/sataN/temperature`), shows them in a small web UI, and optionally sends them over USB serial as JSON:

```json
{"disks":[{"id":"disk1","temp":34},{"id":"disk2","temp":36}]}
```

Disk IDs are assigned as `disk1`, `disk2`, ... in stable device order; Linux device names are not sent to the ESP.

## Build

Pushes to `main` and version tags trigger GitHub Actions. The workflow creates an SPK artifact. Download it from the workflow run's **Artifacts** section.

The outer SPK is an uncompressed TAR containing `INFO`, `package.tgz`, `scripts/`, and `conf/`. The inner `package.tgz` is gzip-compressed.

## Runtime

- Web UI: `http://NAS-IP:8787/`
- The service reads disk temperatures from DSM every **5 seconds**.
- The web interface refreshes the displayed readings automatically every **3 seconds**.
- The configurable interval in the UI controls how often temperature data is sent over USB serial; it does not change the DSM polling or web-interface refresh intervals.
- Serial output is one JSON object followed by CRLF.
- Supported USB serial device patterns: `/dev/ttyUSB*` and `/dev/ttyACM*`. System serial ports (`/dev/ttyS*`) are not shown.
- Disk temperatures are read directly from DSM files under `/run/synostorage/disks/sataN/temperature`.
- Disk IDs follow the DSM bay number (`sata1` → `disk1`), so IDs remain stable when a bay is empty.

## Important limitations

This is an initial 0.2.0 build, not yet validated on a physical SA6400. DSM package privilege rules and permissions for USB serial access must still be verified on the target NAS. Disk temperature reads do not require SMART or root privileges. The package does not install drivers or alter disk settings.

The HTTP interface currently has no authentication. Keep port 8787 on a trusted LAN and restrict it with the DSM firewall if needed.

## Manual checks on NAS

After installation, check the package log and verify that the package service identity can read `/run/synostorage/disks/sata1/temperature`. Then select the serial port in the UI and confirm JSON reception on the ESP-side serial monitor.
