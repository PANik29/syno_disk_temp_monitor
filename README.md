# DiskTempMonitor — Docker Compose

Deploy directly in Synology Container Manager as a Compose project. No SPK is required.

## Deploy

1. Download [compose.yaml](https://raw.githubusercontent.com/PANik29/syno_disk_temp_monitor/docker-project/compose.yaml).
2. In DSM Container Manager, create a Project and select this Compose file.
3. Ensure the USB-UART adapter is connected and appears as `/dev/ttyUSB0` on the NAS.
4. Start the project.
5. Open `http://NAS-IP:8788/` and select `/dev/ttyUSB0` in settings.

The web UI discovers both `/dev/ttyUSB*` and `/dev/ttyACM*`; no device path is hardcoded in Compose.

## Runtime defaults

- Serial speed: fixed at **115200 baud**.
- Temperature scan and serial transmission: fixed at **5 seconds**.
- The web UI only configures the serial device.

## Compose configuration

- Container runs as root **inside the container** to access the host's root-owned serial device.
- The host `/dev` directory is mounted so the web UI can discover all `/dev/ttyUSB*` and `/dev/ttyACM*` ports. Container runs as root internally; `privileged` mode is not enabled.
- Disk temperatures are read from DSM at `/run/synostorage/disks` (read-only).
- Settings persist in the named volume `disktempmonitor-data`.
- Web UI: port 8788 on the NAS.
- Image: `ghcr.io/panik29/syno-disk-temp-monitor:0.2.1-0003`.

## Update

Pull the latest image and recreate/redeploy the project in Container Manager. The named volume preserves settings.

## Build

GitHub Actions validates Python and publishes the image to GHCR. This branch does not build a Docker SPK.
