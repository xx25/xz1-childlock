# Updating Olympus XZ-1 firmware from Linux

The official updater for the XZ-1 (Olympus Digital Camera Updater, later OM Workspace) only runs on Windows
and macOS. Without it, the camera can update itself from the SD card, and the firmware file can be downloaded
from the manufacturer's server with a small script. **This is not an official method:** the manufacturer only
supports updating through its own software. The SD-card route is known from related PEN models
([pen-ep-mods](https://github.com/Ilia/pen-ep-mods)), and the server address is undocumented and may stop
working.

Tested on one XZ-1, updated from firmware 1.4 to 1.5 (the last release, 10 May 2012). Other Olympus compacts and
PEN models of the same era probably work the same way, but nobody has checked them here.

## 1. Download the firmware

```sh
tools/get-firmware.sh E071 ~/xz1-firmware
```

`E071` is the XZ-1's model code in the update system. The script sends the official updater's request to the
manufacturer's server. It then shows the manufacturer's licence agreement, which you must accept exactly as in
the official tool, and downloads the file. It writes:

- `~/xz1-firmware/OLY_E_071_1502_0000_0000.BIN`: the firmware as published
- `~/xz1-firmware/sdcard/DCOLYMP/E0719999.BIN`: the same file under the name the camera looks for

Check the download. Firmware 1.5 is 55,509,056 bytes, with this SHA-256:

```
7fff51c3f192de48c9ff7790037e2af2638cd836a4ca9a09f164dad95d7c4278
```

`python3 -I tools/oe.py info FILE` also verifies every block's checksum.

Before you start, check which version the camera has (step 4). Firmware 1.5 is the last release; if the camera
already has it, there is nothing to update.

## 2. Prepare the SD card

1. Back up your photos.
2. Use a card formatted by the camera (FAT32).
3. Copy the `DCOLYMP` folder to the top level of the card, so the file is `DCOLYMP/E0719999.BIN`.
4. Unmount the card properly (`sync`, then eject) before you take it out.

## 3. Install

1. Charge the battery fully. A power cut during the update can brick the camera.
2. With the camera off, insert the card.
3. **Hold OK, switch the camera on, then release OK.** The camera starts the update instead of starting up
   normally.
4. Wait until it has clearly finished. Do not switch off, or open the battery or card door, while it is
   writing. Then switch off.
5. If the camera just starts up normally, it did not accept the file. Check the folder and file name.

## 4. Check the version

Look for **Firmware** in the setup (wrench) menu. Or take a photo: every JPEG records the version, and this
works on Linux:

```sh
strings -n 4 P*.JPG | grep -m1 '^Version'      # e.g. "Version 1.5"
```

Delete the `DCOLYMP` folder from the card afterwards, so the camera does not offer the update again.
