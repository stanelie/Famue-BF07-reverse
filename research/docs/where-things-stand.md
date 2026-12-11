# Where things stand

A snapshot for picking this up later, or handing it to someone else.

## In progress (2026-12-10): resume lost after a book switch

**Read this first if you are resuming.** Work moved from a Mac to the Linux
machine mid-task, because macOS cannot put the device into ADFU over USB and no
UART was to hand. Everything below is committed; nothing is on the device yet.

**Done**

- Bug diagnosed and **measured** -- two chained bugs: the reader kept reading the
  *previous* book after a switch, and saved position 0 over the new book's
  bookmark before loading it. One A -> B -> A switch zeroed both books' slots.
  Full write-up: reader-architecture.md, *Resume lost after a book switch*.
- Fix written in `research/reader/src/main.c` (three changes, all commented).
- **Built and statically checked** on the Mac with the pinned compiler
  (Homebrew `llvm@15`, clang 15.0.7) via `build_all.py`: both firmware builds
  compile with no warnings and fit; the May 27 relocation check found 21
  addresses, **0 stale, 0 missing**; each patch accepts only its own firmware.
  The regenerated May 27 sources are committed -- they had also been stale
  since the keypad commits, and now differ from `src/` only in relocated
  addresses.
- **Size, measured with clang-15: 53,090 bytes before the fix, 53,182 after
  (+92). That leaves 66 bytes in the 53,248-byte window -- it is effectively
  full.** The next feature of any size needs `-Os` (~46 KB, but different
  machine code that must be re-validated on hardware) or more flash.
- `research/tools/bmk_decode.py` -- reads `bf07read.pos` off the mounted drive
  and names each slot by its book (FNV-1a of the first 64 bytes, same as the
  reader). This is the measuring instrument for the test below.

**Not done** -- in this order

1. **Rebuild** with `research/tools/build_all.py` (needs `clang-15` on
   `PATH`). It passed on the Mac (above), but the patch files are not
   committed (`*.bin`), so the Linux machine has to produce its own. Confirm it
   reports 53,182 bytes; a different number means a different clang-15 point
   release, so re-check the fit. Do not hand-edit `src-may27/`.
2. **Back up** the dev device: `bf07.py backup` -- that is the restore path.
3. **Install** the rebuilt patch for the dev device's firmware build (`bf07.py`
   detects which build a device runs).
4. **Test on hardware.** The dev device still has the *previous* reader, and both
   bookmark slots read 0 (left by the diagnosis -- expected, it is a dev device).
   - Read book A to a clearly non-zero place; note it. Do the same for book B.
   - Mount the drive; `bmk_decode.py <mountpoint> before`.
   - Open B, then pick A. **A's text must appear**, at A's position. Then B
     again: B's text, B's position.
   - `bmk_decode.py <mountpoint> after` -- both slots must still hold real,
     non-zero positions.
   - Full reboot, open A: it must resume.
5. Only after that: commit it as validated, and cut a release with
   `research/tools/make_release.py` as usual. **The current release still ships
   the previous, validated reader** -- committing source to `main` does not
   change what users download.

**On the Linux machine you need:** `clang-15`, `pyusb`, the udev rule in
flashing.md, the device backups, and the ADFU payload at
`reference/adfus_u_go.bin`. The payload is not tracked in git: copy it out of
the latest release bundle (which includes it), or take `adfus_u.bin` from the
public LARK SDK named in `THIRD_PARTY_NOTICE.md`. No UART: on Linux the
whole loop runs over USB, and a bricked `fw0_sys` is recovered by shorting the
TX/RX pads (dead-ends.md). The UART is still handy for a boot loop and for
`state.py`, but the test above only needs the drive and the screen.

## The reader is finished as a reading experience

It owns every part of the path: the file handle, wrapping and reflow,
pagination as byte extents, glyph widths measured from the renderer's own font,
hyphenation, touch input, drawing, the progress display, a percent seek, and
position persistence across power cycles. The vendor's reader contributes
nothing — its decode is deliberately kept failing, its paginator is off, and its
line counter is ignored.

See [reader-architecture.md](reader-architecture.md) for how each piece works
and, more usefully, for the failures that shaped it.

## Everything works over USB

| task | needs |
|---|---|
| back up / verify / restore | ADFU |
| install the reader | ADFU (`bf07.py install --patch`) |
| dump DECRYPTED firmware | ADFU (`usb_plaindump.py`) |
| build a patch | a decrypted dump — which you can now take over USB |
| install a user font | **nothing** — drop a `.font` on the drive the player already exposes |
| **live logs from a running device** | **still the UART** |

The last row is the only device-side gap. Logs need the firmware *running*, so
ADFU cannot serve them; it would take a vendor SCSI command added to our reader
(unused opcodes exist in the dispatcher at `~0x100e3400`).

**macOS cannot send the ADFU switch** — the kernel owns the device's only USB
interface. Linux and Windows can. On macOS a serial cable is still the way *in*,
even though nothing after that needs it. **Developing on Linux removes the last
cable.**

## The distribution model

`install --patch` needs a patch file carrying our reader plus **352 bytes** of
stock vendor context at the hook sites (11 blocks, one per patched site). That
context is firmware-version-specific, not device-specific, and grows only when
a hook is added -- not when the reader itself grows. Everything else comes from the device itself: untouched
blocks are its own ciphertext rewritten verbatim, and our blocks are encrypted
by its own key on write. **Nothing depends on the flash key being shared between
units** — though on the two chips measured so far, it is; see below.

## What is deliberately not in this repo

- vendor firmware images (yours, from your own device)
- the ADFU payload (`adfus_u_go.bin`) — from Actions' public SDK
- boot ROM dumps under `reference/rom/` — silicon code, kept local

`.gitignore` excludes `*.bin`, which covers all three.

## Hard-won facts worth not re-learning

- **A dirty eject can blank the ebook library.** A Mac going to sleep while
  the BF07 was mounted force-ejected it; the device then rebuilt `EBOOK.LIB` at
  a bad moment, listing one book, and the menu said "no file". The books were
  intact (`fsck_msdos` clean). A full reboot rebuilt the index correctly --
  do not try to repair `EBOOK.LIB` by hand.

- **The flash cipher is live in ADFU**, key loaded. Earlier notes claiming
  otherwise were wrong; every "keyless" result was a stale cache line, because
  ADFU is entered by a *warm* reboot and decrypted lines survive it.
- `SPICACHE_CTL` silently ignores writes until `RMU_MRCR0` bit 8 is out of reset.
- The cache mapping address must be **4 KB aligned**; a 2 KB chunk size yields a
  dump that is 49% correct, which looks like corruption but is a rejected mapping.
- **`rm` dereferences the address given.** Reading below `0x1000` faults the CPU
  *and* the USB stack — only a physical reset clears it.
- Re-uploading the ADFU payload while one is running wedges ADFU. Probe first.
- Our `fw_log` output never reaches the UART. Any "listened and heard nothing"
  measurement made with it proves nothing.
- A correction measured on ONE font is not a rule. Forcing `base_line = 0`
  fixed the vendor's original face (it reported -2) and clipped the descenders
  of another whose base line was legitimately positive.
- **The display thread must not touch the filesystem.** The FS layer takes no
  lock anywhere, so a read from there races the ebook thread's book open. A font
  read placed on the display thread is what stopped books resuming after a reset.
- **The first `write_plain` after a run of `write_raw` is ACKed but never
  programmed.** Write encrypted blocks first and verify a block is not still
  `0xff` -- "it differs from stock" passes for a block that was never written.
- UI strings live in a second sdfs container in NOR at flash `0x299000`, mapped
  at `0x12400000` while the firmware runs. Encrypted in flash, plaintext through
  the mapping, so `dbg mdw` reads them and our flasher can rewrite them.
- Verify **content**, not the changed/unchanged pattern. A wrong block passes a
  pattern check, and one did — it bricked the boot until restored.
- **The vendor's font loader is sdfs-only** (`sd_fopen`). Our `fs_open` succeeds
  on the very same path because it is a different filesystem API — which is
  precisely what made redirecting the loader look workable. It is not.
- **`lvgl_bitmap_font_open` frees its own descriptor before returning -1.**
  Closing after a failed open is a second free and reboots the player: a
  "fallback" written as a safety net was itself the crash.
- The player's USB disk mode exposes the FAT partition only — LUN size equals
  partition size, so the sdfs region below it is unreachable from a host.
- **The flash-decryption key is shared across units, confirmed on a second
  physical chip.** `fw0_boot` ciphertext (256 AES blocks, pure stock code) is
  byte-for-byte identical between two different BF07s. See
  [adfu-xip.md](adfu-xip.md#confirmed-on-a-second-unit-the-key-is-not-per-chip).

## Natural next steps

1. **Move development to Linux** — removes the last cable.
2. **A vendor SCSI command in the reader** for live memory reads and log
   streaming over USB. This is the remaining half of a fully USB workflow.
3. Faster page turns, if the e-ink refresh can be driven in partial-update mode.
