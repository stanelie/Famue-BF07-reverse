# Notes for Claude Code

**Resuming work? Read `research/docs/where-things-stand.md`, section
*In progress*, before anything else.** It records what is done, what is not,
and the order to do it in. Update it when that changes.

## Rules this project learned the hard way

- **Build only with `research/tools/build_all.py` and the pinned `clang-15`.**
  The reader fills ~99.5% of a 52 KB flash window; newer compilers overflow it
  (clang 18 by 271 bytes, Apple clang 17 even unmodified). `build_all.py` also
  regenerates and checks the second firmware build.
- **Edit `research/reader/src/` only.** `src-may27/` and `include-may27/` are
  generated from it; hand edits there are overwritten, and an unrelocated
  address in them boot-loops the device.
- **Back up before every write** (`bf07.py backup`). Restore is the safety net.
- **Never release an unvalidated build.** Committing to `main` does not change
  what users download; a release (`research/tools/make_release.py`) does, and
  it ships only after the change has been tested on hardware.
- **Measure on the device before theorising.** Inference has cost wrong flash
  cycles more than once. For the bookmark, `research/tools/bmk_decode.py` reads
  the file straight off the mounted drive.
- **macOS cannot put the device into ADFU over USB**; Linux and Windows can. A
  bricked `fw0_sys` is recovered without a UART by shorting the TX/RX pads.
- **Vendor binaries:** the stock firmware in `research/firmware/` is tracked
  *deliberately* (see its README and `THIRD_PARTY_NOTICE.md`). Nothing else
  matching `*.bin` is committed: the ADFU payload `reference/adfus_u_go.bin`
  ships only inside the release bundle, and ROM dumps stay local.
- Keep local usernames and home paths out of committed files.
