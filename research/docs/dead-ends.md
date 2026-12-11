# Dead ends

Documented so nobody repeats them. Several of these looked promising for a long time.

## `dbg dumpbuf` silently writes zeros

Reports `done dumping to …` and produces an all-zero file for the XIP region. Cost us a
full extraction cycle before we checked the output. Use `dbg mdw` instead.

## ADFU mode cannot see the real firmware

ADFU runs *before* clock/memory/XIP init, so it's a different address space:

| address | via `dbg mdw` (booted) | via ADFU `read_mem` |
|---|---|---|
| `0x10000000` | real decrypted code | all zeros |
| `0x18010e00` | live RAM | uninitialised fill |

ADFU is **not** a shortcut to dumping firmware.

## ADFU's software `reset` doesn't work

`actions_dump reset` (SCSI opcode `0xb0`) produces no UART output and no re-enumeration.
That opcode is a dead end -- **but leaving ADFU is not**: the running payload can arm the
watchdog in two register writes (`tools/adfu_reset.py`, see flashing.md). The reset
button is still the way out when the payload is wedged, so **keep physical access to the
device whenever you enter ADFU.**

## There is no hardware ADFU *button* — but the TX/RX short works

Every button and combination was tried while applying USB power, across two sessions —
always normal boot (`10d6:b00b`), never `10d6:10d6`. So `CONFIG_GPIO_ADFU` is indeed
not built.

`CONFIG_TXRX_ADFU` **is**, and it works. See *Forcing ADFU by shorting TX and RX*
below. An earlier version of this entry claimed otherwise, on the grounds that the
SDK's `printk("check txrx adfu\n")` never appeared in a boot log. That was absence
of a *string*, not absence of the *feature*: this build emits only a short `txrx`
message, and only when the check succeeds.

## SD-card OTA never runs on this board

The bootloader probes storage device `sd` (MMC_0); the microSD is on `SD1` (MMC_1):

```
!!!ERR: dev sd not found        sdfs cannot found device sd
main I: upgrade not allowed
main I: REBOOT_TYPE_GOTO_SYSTEM
```

The OTA backend looks for `/SD:/ota.bin`, and `/SD:` has no mount (`fs ls` shows only
`SD1:`, `NOR:K`, `SD1:C`). A probe `ota.bin` placed on the card was never even examined —
no "found" *or* "cannot found" line appears. The mount is a Kconfig choice
(`CONFIG_APP_FAT_DISK` in `ota_backend_sdcard.c`).

NVRAM `SD_OTA_FLAG`, `REC_OTA_FLAG`, `OTA_BP` do not exist. `dbg reboot` accepts only
`adfu`/`jtag`.

## Forcing `REBOOT_TYPE_GOTO_OTA` via RTC register — didn't work

`sys_pm_reboot()` is just two register writes, and both registers are reachable and
*verified correct* on LARK:

```
dbg mww 0x4000c03c 0x42520700   # RTC_REMAIN3 = magic 'RB' | REBOOT_TYPE_GOTO_OTA
dbg mww 0x4000c020 0x5f         # WD_CTL — watchdog reset
```

Readback confirmed `0x42520700`, and the watchdog did reset the device — but mbrec still
reported `upgrade not allowed` / `REBOOT_TYPE_GOTO_SYSTEM`, identical to a normal boot.

Reason: `soc_boot_get_reboot_reason()` doesn't read `RTC_REMAIN3` directly — it reads a
`boot_info_t` populated by the **boot ROM**, which consumes the register first. Also our
mbrec is a customised **Aug 2022** build predating the SDK source.

Useful by-product: **`dbg mww` works**, and the leopard register map applies to LARK
(verified by write/readback/restore on `RTC_REMAIN3`).

## `actions_flash` cannot drive LARK

Payload uploads fine, then every command hangs. Full explanation in
[adfu-protocol.md](adfu-protocol.md). Not a wiring or USB problem — the transport works
(`adfu_info` replies from the boot ROM).

## The flash encryption is not a simple XOR

Raw `dbg fread spi_flash` returns ciphertext; XIP returns plaintext. XORing known
plaintext against ciphertext gives no periodic keystream at **any** alignment
(brute-forced over 0x8000 offsets). It's a real cipher.

Fortunately this turned out not to matter: `<enable_encryption>` is a per-partition
**build flag** in the SDK's `firmware.xml`, applied by the PC tools via `encrypt.bin`.
Shipped images can be plaintext — the D53's `sdfs_c.bin` is.

## Sample firmwares from other devices are the wrong platform

Five `.fw` packages (MECHEN D53, 2× Oilsky, XLX D53/M15) all decrypt with `atjboottool`,
but all are the **classic Actions** architecture:

| | those | BF07 |
|---|---|---|
| OS | classic (`.ap`/`.al`/`.drv`, `KER_TEXT.BIN`) | Zephyr + LVGL |
| storage | NAND (or NOR on the speakers) | SPI NOR |
| type | `US215A` / `US212A` | LARK |

Their `ADFUS.BIN` / `fwsc` / `brec` blobs are platform- and storage-specific and are
**not safe to load on a LARK device**.

## `ACTSFWFMT001` is not firmware

The inner `upgrade.fw` in XLX `ACTTEST0` packages has magic `ACTSFWFMT001` and is *not*
a firmware image — it's the **PC production tool** packaged as a FAT32 volume. Cracking
it gains nothing.

Also: an earlier claim that "there is no FAT table" was **wrong** — the FAT32 table is at
`0x4010` (searched for in the wrong region originally). But extracting properly via
cluster chains gives byte-identical results to a naive contiguous read, because the
tool's `.PYD` modules and its `ADFUS.BIN` are **themselves encrypted on disk**
(the tool ships `SdkCrypt.dll`). Only `LAUNCH.PYO` and `UPGRADE.PYD` are in the clear.

That 48,192-byte `ADFUS.BIN` is a *different, encrypted* artefact — the genuine plaintext
one from an FWU SQLite DB is 4,980 bytes, and the official LARK one is 47,608 bytes.

## No external flash chip to clip onto

The 4 MB Puya SPI NOR is **inside the SoC package**. The only two 8-pin parts on the
board are an **AiP4890** audio amplifier (corroborated by NVRAM `PA_OUTPUT_GPIO = 54`)
and an **RDA5807M** FM tuner (corroborated by `device list` showing `FM (READY)` and
NVRAM `APP_RADIO_INFO`).

A CH341A + SOIC-8 clip **cannot help here**. Don't buy one for this device.

## `SdkCrypt.dll` is not the decryptor (and the .PYDs may not be encrypted)

Assumed from its *filename* that `SdkCrypt.dll` decrypts the tool's Python modules. That
was never evidenced, and checking it:

- **No other file in the tool imports it** — no static linkage anywhere.
- Export directory present but pefile resolves **no named symbols** (ordinal-only or malformed).
- **No readable strings at all** — it is packed.
- Imports only MSVCRT/KERNEL32/MSVCP60/ole32 — **no crypto APIs**.

Separately, the premise that the `.PYD` modules are encrypted is also shaky. The FAT32
chains are provably correct:

```
COMMONEX.PYD  clusters 40..69 EOC   (30 clusters = 122880 >= 121856 bytes)  contiguous
UPGRADE.PYD   clusters  4..39 EOC   (36 clusters)
```

So the extraction is right, and the modules really do not begin with `MZ`. But their first
bytes decode as valid x86 — `8b 15 a4 9e 01 10` = `mov edx,[0x10019ea4]`, referencing an
imagebase-`0x10000000` address. They look like **headerless / transformed PE images**, not
ciphertext. Note `UPGRADE.PYD` *does* start with a valid `MZ`, and the `MZ` found at
cluster 35 lies inside `UPGRADE.PYD`'s own chain (an embedded PE), so the layout is
self-consistent.

Reconstructing loadable modules from these would mean rebuilding PE headers — possible in
principle, but a large effort with no guarantee the ADFU call sequence is even in the
module we pick.

## `cmd 0x10` vs `cmd 0x11` — untestable against the boot ROM

Both `CDB[0]=9` (cmd `0x10`) and `CDB[0]=8` (cmd `0x11`), with sector *and* byte addresses,
return CSW **status 2** from the boot ROM. The revised memory-vs-storage reading in
[adfu-protocol.md](adfu-protocol.md) is therefore neither confirmed nor refuted — the ROM
rejects that whole command class until the payload runs.


## Every hand-built ADFU command, because the opcode was in the wrong byte

Superseded by the live capture (2026-08-05). Every probe in this repo's history
placed the opcode in `CDB[0]`. The boot ROM wants a constant `0xCD` there, with
the opcode in `CDB[1]`. Status `2` was the correct answer to a genuinely
malformed command, every single time.

The `CCommUSB` reverse engineering was not wrong about the opcode *values*
(`0x10`, `0x20`, `0x13`…) — it was wrong about where they go. Reading exported
dispatch tables told us what the numbers were but not the wire layout, and
nothing in the DLL made the `0xCD` prefix visible at the level we were reading.

**Lesson:** four sessions of protocol inference lost to a field-offset
assumption that a single capture settled in under a minute. When a protocol has
a reachable implementation, capture before inferring.

## CORRECTION: "SD-card OTA never runs on this board" was wrong

The entry above concluded the bootloader probes the wrong controller. **That was
a misreading.** The BF07 has **two card slots**:

| disk | controller | slot |
|---|---|---|
| `/SD:` | `MMC_0` | **user slot** — was empty during all earlier testing |
| `/SD1:` | `MMC_1` | **system card** — the 28.5 GB card holding ebooks, fonts, `*.LIB` |

Both `MMC_0` and `MMC_1` exist in the firmware, as do both disk names. So:

```
!!!ERR: dev sd not found        sdfs cannot found device sd
main I: upgrade not allowed
```

simply means **the user slot was empty**, not that the probe targets the wrong
device. The OTA path `/SD:/ota.bin` points at the *user* slot, which is exactly
where a user would insert an update card.

The earlier probe `ota.bin` was placed on the **system** card (`/SD1:`), which
the OTA backend never looks at — which is why it was "never even examined".

### This also qualifies the XIP conclusion

`status.md` argued OTA cannot replace `fw0_sys` because it is XIP and unmirrored.
That reasoning holds for the **running application** rewriting itself in place —
`ota_partition_erase_part` really does skip XIP partitions.

It does **not** rule out the **bootloader/recovery** path. `fw0_rec`
(`RECOVERY`, `0x4000`, 64 KB) is a separate program whose job is exactly this:
it does not execute from `fw0_sys`, so it can erase and rewrite it. That is what
an OTA is *for* on a single-bank XIP device.

### TESTED, and it does not work: the BOOTLOADER has no MMC driver

A FAT32 card carrying `ota.bin` was put in the **user** slot and the device
rebooted. The boot log is **byte-identical to the empty-slot boot**:

```
I: sd_card_init
!!!ERR: dev MMC_0 not found
E: Cannot find mmc device MMC_0!
...
ota_storage_init I: init storage sd
!!!ERR: dev sd not found
ota_storage_init E: cannot found storage device sd
ota_app_init I: ota app init error
main I: skip ota recovery
```

`dev MMC_0 not found` is `device_get_binding()` returning NULL — a **missing
driver**, not a missing card. No card can create a device binding, and card
formatting is irrelevant: the failure happens long before any filesystem is
consulted.

The distinction the correction above missed is **which binary** the device list
belongs to. Both `MMC_0` and `MMC_1` exist in **`fw0_sys`**, the application —
which is why the running firmware exposes both cards over USB as separate LUNs,
confirmed with a card in the user slot (`sdc` 26.5 GB internal, `sdd` 14.8 GB
user). They do **not** exist in **mbrec / `fw0_rec`**, and the recovery path
runs there, in a different binary with a different device tree.

So the SD-card OTA cannot run on this device at all, whichever slot is used and
whatever is on the card. The path is real in the SDK and the vendor's own
recovery app is present and executing — it simply has no storage backend
compiled in to read from.

That closes the fourth fallback for real, on measurement rather than inference.
Recovery on this board is ADFU or nothing, and the ADFU flag does not survive a
power cycle — see *Recovery* in [flashing.md](flashing.md).


## Forcing ADFU by shorting TX and RX — CONFIRMED ON HARDWARE

**Short the debug UART's TX and RX pads together and press reset.** The device
enters ADFU (`10d6:10d6`) instead of booting. Remove the short afterwards.

This is `check_adfu_connect()` in the bootloader: it drives `0x55aa55aa` out of
one pin and reads it back on the other, and a match means "enter ADFU". The
loopback is exactly what the short provides.

Captured receive-only at 2,000,000 baud while the short was applied and reset
pressed:

```
Ver1.1-mbrec (build Aug 26 2022 11:18:41)
CHG_CTL_SVCC: 0x1c986f
VOUT_CTL0: 0x80589480
dvfs= 0xf
txrx
<silence -- device is in ADFU>
```

**What is absent from that log is the point.** A normal boot continues with
`nor:`, the partition table, `Firmware Version`, `main I: ota recovery main`,
and finally `app offset=0x14000 ,crc=0` / `boot_nor`. On the shorted boot **none
of those appear**. mbrec diverts to ADFU immediately after the check, *before*
it reads the partition table and *before* it jumps into `fw0_sys`.

### This is the recovery path, and it closes the gap

`fw0_sys` is the one thing on this board with no automatic protection: mbrec
boots it without checking (`crc=0`), so a corrupt application simply hangs. But
`check_adfu()` runs **before** that jump. So:

**A device with a destroyed `fw0_sys` can still be recovered — short TX/RX,
press reset, land in ADFU, and `bf07.py restore -b <backup>`.**

It needs only a jumper across two pads and the reset button; no host software
has to reach the device first, no serial adapter is required for the trigger
itself, and it does not depend on `fw0_sys`, the SD card, or the ADFU flag
(which does not survive a power cycle).

Not established: whether this still works if **mbrec itself** is destroyed. The
check lives in mbrec, so probably not — but that case is the one the boot ROM
already catches, because storage boot fails and the ROM falls into its ADFU/UART
launcher loop.
