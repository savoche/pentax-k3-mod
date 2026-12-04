# Reading camera memory over USB (tools/k3usb.py)

The K-3 understands Pentax's vendor SCSI commands when it is connected in USB mode **MSC**. One of them
(group 6, the "download" pkTriggerCord uses) returns any block of memory. `tools/k3usb.py` uses it,
**read only**, to check what is really in the camera after flashing and, later, to fetch diagnostic logs
from RAM.

Firmware 1.43 handles group 6 in its USB layer (0x029416CC → 0x029415C8): command 0 stores an address
and a length, command 2 sends those bytes to the PC. The same handler has a raw memory **write**
(command 3); the tool has no code path that can send it, and a test checks that.

## Setup (Windows)

1. Camera: Setup menu → USB connection → **MSC**. Insert an SD card. Switch on, then plug in the cable.
2. Python 3.8 or newer, nothing else to install.
3. Open a command prompt **as administrator** (Windows needs it for SCSI pass-through) in the repository.

While the cable is in, the camera works as a card reader only: unplug to shoot, plug in again to read.

## Commands

    python tools\k3usb.py list                         find the camera's drive
    python tools\k3usb.py selftest                     read a known firmware signature
    python tools\k3usb.py read 0x02941BF0 0x40         hex dump
    python tools\k3usb.py read 0x02000000 0x100000 -o rom.bin
    python tools\k3usb.py compare --fw build\fwdc220b.bin

`compare` decrypts the file you flashed and compares the camera's memory with it: every patch site this
build contains (taken from the browser builder's manifest) plus 15 samples of 4 KiB spread over the image.
The first 0x1000 bytes of the image read as zeros at run time (the vector area), so they are skipped.

Addresses are limited to the firmware image (0x02000000–0x0300F000) and main RAM (0x40000000–0x48000000).
The camera does not check the address itself, and reading unmapped space could hang it (take the battery
out to recover). `--any-address` lifts the limit; use it only for areas known to be mapped.

## Metering log (test builds 19 and later)

Test build 19 records every full Live View metering in a ring of 8192 entries at 0x02B20000 (free padding in the
firmware image; plain RAM, cleared at power off). Shoot without the cable, then plug in and run:

    python tools\k3usb.py log                      one line per shot: the last metering before the shutter count changed
    python tools\k3usb.py log --csv log.csv        every entry to a CSV file as well
    python tools\k3usb.py log --all                every entry on screen

Columns: seq, GUI tick (~11 Hz while the LV line is drawn), shutter count, metering mode, m (AE input), lc
(highlight-metering offset, EV), comp (z − 2271, EV), p (P98 of the metering grid), max, p − m, e and B
(metering object +0x14 / +0x19DC). Reading the whole log takes about 530 USB blocks.

`--device E:` picks the drive if the search doesn't find the camera.

## Protocol (as pkTriggerCord's `ipslr_download`)

| Step | CDB | Data |
|---|---|---|
| Write args | `F0 4F 00 00 08 00 00 00` | out: address, length (32-bit little-endian) |
| Store | `F0 24 06 00 08 00 00 00` | – |
| Status | `F0 26 00 00 00 00 00 00` | in: 8 bytes; byte 7 = 1 busy, 0 ok, other = error |
| Read | `F0 24 06 02 00 00 00 00` | in: `length` bytes |
| Status | `F0 26 …` | |

Blocks are at most 0x1F0 bytes: on the K-3 any read of 0x200 bytes (one USB packet) or more comes back
as all zeros, while smaller reads are correct. Reading 1 MiB therefore takes a while (about 2100 blocks).
