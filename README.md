# DiskTempMonitor — Docker Project SPK

Package ID: `DiskTempMonitorDocker`  
Version: `0.2.1-0001`  
DSM target: 7.2.1+ with Container Manager / Docker Project Resource Worker.

This package uses the DSM `docker-project` Resource Worker, following the integration pattern in [RF77/comfobox-mqtt](https://github.com/RF77/comfobox-mqtt). The package itself runs as the unprivileged DSM package account; DSM manages the Compose project.

## Runtime

- UI: `http://NAS-IP:8788/`
- Container image: `ghcr.io/panik29/syno-disk-temp-monitor:0.2.1-0001`
- Persistent settings: named Docker volume `disktempmonitor-data`
- DSM disk temperatures: read-only bind mount `/run/synostorage/disks`
- USB serial: `/dev` bind mount and device-cgroup rules for major 188 (ttyUSB) and 166 (ttyACM).
- The same Python app, web UI and ESP JSON protocol are used as in the standalone package.

The container currently runs as root inside its isolated container so it can open host USB serial device nodes whose host-side owner is root. It is not the DSM package process and does not grant root privileges to the SPK lifecycle scripts. Container Manager controls its lifecycle through DSM's Resource Worker.

## Build and publish

The workflow builds and publishes the image to GHCR, then builds the SPK. The GitHub repository must allow Actions to publish packages. The image tag is fixed in the Compose file and must match the workflow tag.

## Temperature source

The container reads `/run/synostorage/disks/sataN/temperature` from the NAS. This mount is read-only. Serial output remains compact JSON plus CRLF, e.g. `{"disks":[{"id":"disk1","temp":34}]}`.


Docker Project CI: `.github/workflows/docker-project.yml` builds the image and SPK on every push to this branch.

The GHCR image is published by CI and the workflow attempts to make the package public for direct NAS pulls.
