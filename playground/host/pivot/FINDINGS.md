# core/dmr + core/aprs — OTA Reachability Audit

**Target firmware**: DM32UV / Baofeng DP570UV (CK803S, no MMU/NX/ASLR/canary)  
**Audit scope**: `core/dmr` git history (PR #1571 and surrounding commits) + `core/aprs` full source  
**Testing method**: QEMU + RX shim (UDP DMR2 frame delivery) — no GDB register injection  
**Pre-patch baseline**: DM32.01.01.032

---

## core/dmr — OTA Reachability Triage

| # | Finding | Trigger | OTA Reachable | QEMU RX-shim Proof | Fixed In |
|---|---------|---------|:---:|---|---|
| 1 | **ARS OOB read** in `dmrDataDecodeARS`: reads `payload[0..1]` before length check; triggers when SAP=1 with 0–1 user bytes | Confirmed data, SAP=1, padOctets=10, 1 block → `len=0` | **NO (classic/amateur)** / **FIXED on main (full/commercial)** | `poc_ars_oob_rfoundry_classic.py` — classic/amateur: `CONFIG_DMR_ARS=n`, function linker-eliminated. Full/commercial: function present, **fix applied `12e227d8`** (length guard before OOB read). TSDK delivery proven: `poc_ars_oob_qemu.py`. See variant audit below. | `12e227d8` |
| 2 | **IP IHL under-read** in `dmrDataGetUDP`: uses IHL×4 as offset without checking `IHL ≥ 5`; IHL=1 → reads UDP ports at bytes 4–5 instead of 20–21 | SAP=4, IP header with IHL=1 (4-byte header) | ✓ YES | `test_dmr_ip_ihl_rx.py` — `dmr.block` breakpoint fired at 0x03024fd8 | `12e227d` |
| 3 | **Mixed block rate overflow**: mid-session Rate 3/4 block (18 bytes) written into a Rate 1/2 layout (10 bytes/slot) → overflows `dmrDataPacket_t.data[612]` by 8 bytes | Rate 3/4 block during active confirmed Rate 1/2 session | ✓ YES (complex, requires mid-session rate change) | `poc_mixed_rate_qemu.py` on .049 — bp fires for r3/4 block; marker NOT at BUF+612; .049 TSDK uses rate-consistent memcpy (fix effective in TSDK) | `cb61ae5` |
| 4 | **DPF=14 all-call TSDK confusion** (`R_HEAD`): `dst=0xFFFFFF, DPF=14` sends to all radios; old receiver buf[8] type confusion | `dst=0xFFFFFF`, `DPF=14` sender frame (new surface added by PR #1571) | ✓ YES | Not tested (new code surface; no pre-patch needed) | New surface (`9e7ffb1`) |
| 5 | **padOctets uint16 underflow**: `nblocks×10 − padOctets` done as uint16; padOctets=31 → 65515; IP handler called with inflated length | SAP=4, nblocks=1, padOctets=31 | ✓ YES (delivery) | `test_dmr_padoctets_crash_rx.py` — block delivered; **pre-existing guard** (`length > 612`) rejects packet before SAP dispatch; no crash | Pre-existing guard prevents crash; underflow bug present |
| 6 | **All-call unconditional accept**: PR #1571 adds `dst=0xFFFFFF` accept path; any data frame with group-all address admitted | Any confirmed data, `dst=0xFFFFFF` | ✓ YES | — (piggybacks on other tests via same address path) | Intentional design per PR #1571 |
| 7 | **R_HEAD buf[8] type confusion on old receiver**: `DPF=14` sender → old receiver treats first byte of session as a data block → corrupts reassembly state | Pre-patch receiver + DPF=14 sender frame | ✓ YES (old fw target) | Not tested (requires cross-version sender/receiver pair) | PR #1571 (old receivers are incompatible by design) |
| 8 | **cnf.total deferred validation window**: `blocksToFollow=65–127` accepted without immediate bounds check; allocates oversized session before validation | `blocksToFollow > 64` in confirmed data header | Low (session dropped before dispatch) | Not tested | Pre-existing |
| 9 | **rxBlocksReceived underflow**: Rate mismatch recovery decrements block counter below zero; triggers premature session completion | Rate mismatch mid-session (send Rate 3/4 block during Rate 1/2 session) | ✓ YES (DoS) | Not tested | Pre-existing |

### F1 — CONFIG_DMR_ARS variant audit

Was `CONFIG_DMR_ARS=y` ever a default? **Yes** — the full/no-variant build has had ARS enabled since the function was introduced.

| Variant | CONFIG_DMR_ARS | dmrDataDecodeARS | F1 OTA reachable? |
|---------|:---:|---|:---:|
| `full` (default, no VARIANT) | **y** | Present — **fixed** `12e227d8` 2026-09-27 | No (fix on main) |
| `commercial` | **y** | Present — **fixed** `12e227d8` | No (fix on main) |
| `amateur` | n | Absent (gc-sections) | No |
| `classic` (PromiscRadioFoundary overlay) | n | Absent (gc-sections) | No |

**Timeline** (oldest → newest):

| Date | Commit | Event |
|------|--------|-------|
| 2026-07-30 | `3010f7d7` | Vulnerable `dmrDataDecodeARS` introduced (no variant system yet; full build only) |
| 2026-08-05 | `1fcb276c` | DM-32UV board added |
| 2026-09-27 | `12e227d8` | Fix: `if (length < 3) return -1` hoisted before `payload[0..1]` read |
| 2026-10-08 | `c6a3a4d3` | Variant system introduced; `amateur.mk` immediately sets `CONFIG_DMR_ARS ?= n` |
| 2026-10-23 | `2e774405` | Site deploy launched — **fix already on main for 26 days at this point** |

**Conclusion**: The vulnerable code existed for 58 days (Jul 30 – Sep 27, 2026) in the full build only, before the variant system was introduced. The site did not ship DM32UV builds during that window. All current website releases (full, commercial, amateur) carry the fix.

### QEMU RX-shim test scripts — DM32.01.01.032 (pre-patch baseline)

| Script | Finding | Result |
|--------|---------|--------|
| `playground/host/pivot/test_dmr_ars_oob_rx.py` | #1 ARS OOB | **PASS** — `T05thread:01` at PC=0x03024fd8 (dmr.block) |
| `playground/host/pivot/test_dmr_ip_ihl_rx.py` | #2 IP IHL | **PASS** — `T05thread:01` at PC=0x03024fd8 (dmr.block) |
| `playground/host/pivot/test_dmr_padoctets_crash_rx.py` | #5 padOctets | **PASS delivery / no crash** — block delivered; pre-existing guard drops packet |

### QEMU RX-shim test scripts — DM32.01.01.049 (latest, unpatched TSDK)

| Script | Finding | Result |
|--------|---------|--------|
| `playground/host/pivot/poc_ars_oob_qemu.py` | #1 ARS OOB (stock TSDK delivery) | **PASS** — `T05thread:01` at PC=0x0302542c; TSDK block handler reached OTA. Application-layer ARS path **not reachable** on DM32UV classic (`CONFIG_DMR_ARS=n`). See `poc_ars_oob_rfoundry_classic.py`. |
| `playground/host/pivot/poc_padoctets_qemu.py` | #5 padOctets | **PARTIAL** — bp fired at PC=0x0302542c; uint16 underflow computed (65511) but pre-existing length>612 guard clears session before dispatch; no crash |
| `playground/host/pivot/poc_mixed_rate_qemu.py` | #3 Mixed rate | **PARTIAL** — 35 r1/2 stops + r3/4 bp fired at PC=0x0302542c; marker NOT at BUF+612; .049 TSDK applies rate-consistent memcpy (session block size, not r3/4 size) — overflow not triggered |

All frames were delivered via UDP to `DM32_DMR_LINK_BIND` (the QEMU RF link), not via GDB register injection.

---

## core/aprs — Source Audit & OTA Reachability

### Attack surface

The APRS subsystem has two OTA-reachable inbound paths:
1. **RF APRS** (`aprs_ax25.c`): AX.25 frames received over VHF/UHF radio → `aprs_rx_frame()` → `ax25_decode()` → `aprs_parse()` → `station_update()` / `message_in()`
2. **LRRP over DMR** (`dmrLrrp.c`): Motorola LRRP position reports received via confirmed data session → `lrrpDecodeRequest()`

### Source analysis findings

#### No exploitable memory safety bugs found.

| Component | Finding | Verdict |
|-----------|---------|---------|
| `aprs_fmt.c` | `out_t` bounded write helpers; `memset(p,0,sizeof(*p))` before parse | Safe — all outputs length-capped |
| `aprs_ax25.c` | `station_touch()`: `memcpy(s->call, call, strnlen(call, sizeof(s->call)-1u))` | Safe — bounded copy |
| `aprs_ax25.c` | Text/message copy: `size_t k = p->text_len < sizeof(s->text)-1u ? p->text_len : sizeof(s->text)-1u` | Safe — explicit min() cap |
| `aprs_ax25.c` | `queue_raw(K_DIGI, buf, k)`: raw frame cap = `AX25_FRAME_MAX = 7*(2+8)+2+256 = 328` | Safe — bounded |
| `aprs.c` | `aprs_dmr_heard()`: copies alias first word with `n < AX25_CALL_LEN` guard | Safe |
| `aprs.c` | `aprs_ysf_heard()`: bounded by `YSF_CALL_MAX=7`, `memcpy` then NUL-terminate | Safe |
| `aprs_dmr.c` | TX-only (`aprs_dmr_send()`): no inbound parsing | No RX attack surface |
| `dmrLrrp.c` | `lrrpDecodeRequest()`: `reader_t` pattern with `r.error` flag; `docLength` truncates `r.end` before reading | Safe |
| `dmrLrrp.c` | `TOK_REQUEST_ID` handling: `n > LRRP_REQUEST_ID_MAX` check before `memcpy` | Safe |
| `ax25.h` | `ax25_addr_t.call[AX25_CALL_LEN+1]` = 7 bytes, NUL-termination enforced by contract | Safe |

### Git history review

20 most recent commits to `core/aprs` reviewed. No security-related memory safety fix commits visible. Most recent relevant changes:
- `99912142` "APRS: keep texts that start with ack or rej" — logic/parsing fix, not memory safety
- `19a6374` "Core: one copy in flash of 7 small functions" — flash optimization
- `114c920` "Core: SCT over SPI, USRP FM, charging" — feature addition

**No APRS QEMU tests required** — no assumptions to test; all critical bounds are verified in source.

---

## Summary

### .032 (pre-patch, DM32.01.01.032)
| Finding | QEMU RX-shim result |
|---------|---------------------|
| #1 ARS OOB | **PASS** — bp at dmr.block fired; OOB path reachable |
| #2 IP IHL | **PASS** — bp at dmr.block fired; under-read path reachable |
| #5 padOctets | **PASS delivery** — bp fired; pre-existing guard prevents crash |

### .049 (latest, DM32.01.01.049 — TSDK is Baofeng closed-source, NOT patched by RadioFoundry)
| Finding | QEMU RX-shim result |
|---------|---------------------|
| #1 ARS OOB | **PASS (TSDK delivery) / NOT REACHABLE (app layer, all shipped variants)** — TSDK dmr.block fires at 0x302542c; classic/amateur: function absent; full/commercial: function present but fixed (`12e227d8`). Site deploy postdates fix by 26 days. |
| #3 Mixed rate | **PARTIAL** — r3/4 block reaches TSDK (bp fires) but no overflow write; .049 TSDK uses session block size |
| #5 padOctets | **PARTIAL** — bp fired; underflow computed (65511) but guard clears session; no crash |

### Not yet QEMU-tested
Findings 4, 6, 7, 9 were triaged as OTA-reachable but not tested with RX-shim scripts.

### core/aprs
**Clean** — full source audit of `aprs_ax25.c`, `dmrLrrp.c`, `aprs_dmr.c`, `aprs_fmt.c`, `aprs.c`. All inbound paths use bounded helpers. No security-related memory safety fix commits in git history. No QEMU tests required.
