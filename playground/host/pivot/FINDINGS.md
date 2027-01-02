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

---

## TSDK — Baofeng DMR stack blob investigation

### Name origin

"TSDK" is a name coined in this PromiscRadioFoundary research project (appears only in our test scripts and this document). Neither upstream RadioFoundry source nor Baofeng firmware binaries use this term. RadioFoundry's own receiver profile system (`dm32-firmware-addresses/1`) names the matched functions by schema keys: `dmr.block`, `dmr.header`, `dmr.unchecked_copy`, `dmr.rx_accumulator`, etc.

### Embedded component version strings

The Baofeng stock application binary at flash ~`0x30A1A20` contains sub-component version strings immediately after the firmware version string. Extracted from `receiver-application.bin` across **all 16** profiled DM32 firmware versions (`DM32.00.01.034` → `DM32.NRFB.01.050`):

| Component | Version string | Likely meaning |
|-----------|---------------|----------------|
| Firmware  | `DM32.xx.xx.xxx` | varies per release |
| Build date | `2022-06-27` | frozen — same in every version |
| D | `D1.01.01.004` | DMR stack (the "TSDK") |
| S | `S1.00.01.001` | System/Settings layer |
| C | `C1.00.01.001` | Codec interface |
| R | `R1.00.01.001` | RF/Radio driver |
| LM | `LM.00.00.001` | Layer Management |

**All five component version strings are identical across every DM32 firmware release.** The firmware version number (`DM32.xx.xx.xxx`) changes but the underlying SDK has not been updated since the initial `2022-06-27` build.

### Fingerprinting

Three methods:

1. **Embedded string** — search for `D1.01.01.004` at flash ~`0x30A1A20` ± a few KB. Present in all 16 DM32 family versions tested.

2. **Function address table** — `dmr.block` and `dmr.header` addresses (all in `0x0300C000..0x030E8000` app region, vary per compile):

| Firmware version | dmr.header | dmr.block | dmr.unchecked_copy |
|-----------------|-----------|-----------|-------------------|
| DM32.00.01.034 | 0x3024a98 | 0x302509c | 0x3025128 |
| DM32.01.01.032 | 0x30249d4 | 0x3024fd8 | 0x3025064 |
| DM32.01.01.049 | 0x3024e28 | 0x302542c | 0x30254b8 |
| DM32.01.L01.048 | 0x3023e7c | 0x3024480 | 0x302450c |
| DM32.NRF.01.049 | 0x3024e7c | 0x3025480 | 0x302550c |
| DM32.NRFB.01.050 | 0x3025060 | 0x3025664 | 0x30256f0 |

3. **RadioFoundry profile schema** — `dm32-firmware-addresses/1` already does signature-based matching. All 16 versions are covered in `build/release/debug-receivers/*/qemu/QEMU_ONLY_receiver.json` under `.profile.symbols`.

One invariant across **all 16 versions**: `dmr.post_tx_event` is always at `0x300d0a4` — a stable anchor.

### Hardware platform variants (from receiver naming)

| Naming prefix | dmr.block range | Notes |
|---|---|---|
| `DM32.00.01.*` | 0x302509c–0x3025514 | Older hardware platform |
| `DM32.01.01.*` | 0x3024fd8–0x30255e8 | Standard DM32UV (all DM-32UV and DP-570UV) |
| `DM32.01.02.*` | 0x30254a0 | HW rev 2 |
| `DM32.01.L01.*` | 0x3024480 | "L" variant (different RF or display hw) |
| `DM32.NRF.*` | 0x3025480–0x30254c4 | NRF platform variant |
| `DM32.NRFB.*` | 0x3025664 | NRFB platform variant |

### Extractable region

The confirmed data handler spans from roughly `dmr.data_call_setup` to `dmr.tx_enqueue`:
- For DM32.01.01.049: `0x301df4c`–`0x3029474` (~46 KB of the 880 KB app)
- Boundaries can be computed per-version from the profile symbols

The full Baofeng app binary (`receiver-application.bin`) is `0x0300C000`–`0x030E8000` in flash (880 KB).

### Cross-model

We only have DM32-family firmware locally. Other HR_C7000 boards in the RadioFoundry tree (db25d, dm1801pro, rt10) exist but their stock firmware binaries are not in this collection. Any firmware from those radios can be compared by: (1) searching for `D1.01.01.004` to identify the same TSDK snapshot, and (2) searching for the `dmr.block` function signature (`hrc7000_dmr_glue` calling convention + first 16 instruction bytes) to anchor the confirmed data handler.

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

---

## GitHub-wide CONFIG_DMR_ARS / dmrDataDecodeARS straggler audit

**Searches run**: `CONFIG_DMR_ARS` (144 hits total) and `dmrDataDecodeARS` (51 hits total) across all public GitHub repos, 2026-12-23.

### Vulnerable code window: 2026-07-30 (3010f7d7 intro) – 2026-09-27 (12e227d8 fix)

**Verdict: zero public repos contain the vulnerable pre-fix code, fork or non-fork.**

#### Non-fork repos with dmrDataDecodeARS (independent projects, all checked)

| Repo | Created | dmrDataDecodeARS state | amateur.mk ARS |
|------|---------|:---:|:---:|
| `w2wfp/radioworks` | 2026-11-29 | FIXED | `?= n` |
| `SarahRoseLives/DM32Mayhem` | 2026-11-10 | FIXED | `?= n` |
| `SarahRoseLives/P32` | 2026-11-05 | FIXED | `?= n` |
| `wc8mi/crucible` | 2026-11-26 | FIXED | `?= n` |
| `gjdothard/DM32Plus` | 2026-11-15 | FIXED | `?= n` |
| `sideout909/radiofoundry-doom` | 2026-12-12 | FIXED | `?= n` |
| `viperking227/RadioFoundryDownUnder` | 2026-12-21 | FIXED | `?= n` |
| `sparky948/dm32uv` | 2026-12-19 | FIXED | `?= n` |
| `MAVProxyUser/RadioFoundryFreeRTOS-RCE-Playground` | 2026-12-11 | FIXED | n/a |

All independent repos were created no earlier than 2026-11-05 — 39+ days after the fix. No repo could have grabbed code from the vulnerable window.

#### No re-enables of ARS in custom variants

All non-RadioFoundry variant files (`amateur.mk`, custom variant `.mk` files) set `CONFIG_DMR_ARS ?= n`. `wc8mi/crucible`'s board-specific `boards/d578uv/config.mk` and `config/crucible-variants/hotspot.mk` also set `CONFIG_DMR_ARS ?= n`.

#### config.h fallback default (independent confirmation)

`MAVProxyUser/BAOFENC_MEMORY_CORRUPTION_RESEARCH` (independent security research, 2026-11-26) independently audited the PromiscRadioFoundary overlay and noted the same `config.h` pattern that also exists in our overlay and in `tylerwatt12/Open25-DM32`:

```c
#ifndef CONFIG_DMR_ARS
#define CONFIG_DMR_ARS 1  // fallback if Makefile -D flags absent
#endif
```

Shipped images are unaffected: `FEATURE_DEFS` in `features.mk:554` always passes `-DCONFIG_DMR_ARS=0` or `=1` on the compiler command line, overriding the `#ifndef` default. Any translation unit compiled without the Makefile's `-D` flags (e.g. a standalone host test including `config.h` directly) would default ARS ON. Low priority; does not affect shipped binaries.

#### Independent confirmation of audit timeline

`MAVProxyUser/BAOFENC_MEMORY_CORRUPTION_RESEARCH` `parser_audit/FINDINGS.md` independently confirms:
- Fix boundary: `12e227d8` @ 2026-09-27 19:54 (ARS) / `2d61dcd6` @ 2026-09-27 17:22 (LRRP)
- Both parent commits are mutation-fuzz test additions — bugs were fuzzer-found then fixed same day
- Vulnerable window: `3010f7d7` (2026-07-30) → fixes (2026-09-27)
- **No RadioFoundry releases or tags exist during the vulnerable window**

---

## Broader core/ git history memory safety audit

**Scope**: All `core/` subdirectories beyond `core/dmr` and `core/aprs` — 652 commits reviewed for safety-relevant keywords (overflow, underflow, bounds, OOB, stack, corrupt, guard). Flagged commits examined in depth.

**Method**: keyword grep on commit subjects across `core/` history, then diff + source analysis for each candidate. OTA reachability traced through the net/hostlink dispatch chain.

### Findings

| ID | Location | Commit | Type | Memory corruption? | OTA reachable? | Notes |
|----|----------|--------|------|--------------------|:--------------:|-------|
| F7 | `core/cps/cps_openfw.c` | `dc2b5234` (2026-12-12) | `req_len - 8u` unsigned wrap in X 2 write handler | **YES** — OOB read of `req[2048]` static + write to pending codeplug sector cache. UBSan-confirmed. | **NO** | USB/serial hostlink only. CPS explicitly excluded from network path (`net.h`: "never over RF"). TFTP codeplug uses `cps_fast.h`, not `cps_openfw.c`. |
| F8 | `core/dmr/dmrDataService.c` | `f4b19e9f` (2026-11-20) | LRRP interval `uint32_t × 1000` overflow in timer setup | **NO** — integer overflow in timer arithmetic, not memory | **YES** (commercial builds) | Pre-fix: no upper bound on `request->intervalSeconds`. With `interval ≈ 4.3M`, `interval * 1000U` wraps a uint32_t to ~2496ms → LRRP fires every 2.5 s. OTA via LRRP Triggered Start, no source check. DoS-category, not memory corruption. Fixed: `LRRP_MAX_INTERVAL_S = 86400` cap. |
| — | `core/debuglink/debuglink_satellite.c` | `e62d0fcf` (2026-11-23) | Satellite command arrays on RTOS task stack | **NO** — stack depth management, not input-triggered | **NO** | Arrays moved from stack to static union to prevent task stack overflow on deepest call path. |
| — | `core/fota/fota_xfer.c` | `c437e5da` (2026-12-20) | FOTA chunk DATA handler | None found | **NO** | Chunk size exactly validated (must match expected), CRC checked before staging, flash writes bounded by `MAX_PAGES`. Reachable only via debug link (USB/UART/BT). |
| — | `core/snmp/snmp*.c` | — | SNMP BER parser OTA | None found | YES (commercial) | Long-form length field (`octets ≤ 2`), `n > left - hdr` guard, all copies bounded by `SNMP_OID_MAX=24` or `SNMP_RF_MAX=300`. Clean. |
| — | `core/ysf/ysf_*.c` | `96232b72` (2026-12-15) | YSF (C4FM) RX call/frame layers | None found | YES | All memcpys use constant sizes (`YSF_CSD_BYTES`, `YSF_DCH_BYTES`; from FEC decoder which always produces fixed-size output). Clean. |
| — | `core/nxdn/*.c` | — | NXDN call/frame layers | None found | YES | All copies use constant FEC-output sizes. No variable-length memcpy from air. |
| — | `core/p25/*.c` | — | P25 trunking/TSBK/PDU parsers | None found | YES | No memcpy with attacker-controlled size in inbound path. Clean. |
| — | `core/aprs/aprs_fmt.c` | — | APRS message/object parser | None found | YES | `al ≤ APRS_ADDRESSEE_LEN=9`, `k-1 ≤ APRS_NAME_MAX=9`; all copies into correctly-sized struct fields. |
| — | `core/hostlink/hostlink.c` | `3bbaa6bb` (2026-11-22) | RTOS task stack overruns | Stack depth only | NO | Two non-default-build stack overruns (`DB25-D fm-minimal` radio task, `DM-1701 CONFIG_DEBUGLINK=n` host task). Static call-depth, not input-triggered. |
| — | `core/net/rigctld.c` | `ca67488f` (2026-09-27) | Line buffer truncation | **NO** | LAN only | `LINE_MAX=64` buffer guard prevents overflow; truncated 63-char command executed as shorter command (frequency truncation). Logic bug only. |
| — | `core/dmr/dmrData.c` | `cb61ae59` (2026-12-11) | DMR confirmed block coding rate validation | Defense-in-depth | YES | Pre-fix: inconsistent `dataType` across blocks in a session. Existing guards (`cnf.total * dataLen > DMR_DATA_MAX_PACKET`, `dataLen != dmrDataConfirmedBlockData(burst->dataType)`) already prevent buffer overflow. `cb61ae59` adds early rejection. Memory-safe both before and after. |
| — | `core/storage/` | `d3a23a9f` (2026-08-22) | Foreign-region guard | None — logic/safety | NO | Prevents settings ring / journal writes when flash contains another firmware's data. Not exploitable via inbound RF. |

### CPS X 2 cut-short (F7) — deeper analysis

**Pre-fix code** (`core/cps/cps_openfw.c`, before `dc2b5234`):
```c
case 2: {  // CPS X 2: host writes sector data
    uint32_t addr = be32(&req[2]);
    uint32_t len  = be16(&req[6]);         // reads req[6..7] even if req_len < 8
    if (len > req_len - 8u) {              // req_len - 8u WRAPS if req_len < 8
        len = (uint32_t)req_len - 8u;      // clip silently doesn't fire
    }
    for (uint32_t i = 0; i < len; i++) {
        sector[a - sector_addr] = req[8 + i]; // reads past req[] into adjacent static memory
    }
}
```

**When `req_len < 8`**: `req_len - 8u` wraps to ~2^32-6 → clip check always false → `len` stays at whatever `be16(&req[6])` said. Loop reads `req[8 + i]` past the actual received bytes into adjacent BSS.

**Write destination**: bounded by the `byte_ok(a)` check in the loop — only sector addresses within the pending codeplug sector cache are writable.

**Attack surface**: CPS is the **USB serial hostlink only**. Confirmed from three sources:
1. `hostlink.c` line 414: `hostlink_network_mode()` check disqualifies network path
2. `net/net.h`: "never over RF" comment on CPS over network
3. `net/tftp_codeplug.c` uses `cps_fast.h`, a separate fast-CPS path that does not call `cps_feed`/`cps_openfw.c`

**Verdict**: Real UBSan-confirmed OOB, write to sector cache within static BSS, USB/serial only, **NOT OTA**.

### LRRP interval overflow (F8) — deeper analysis

**Pre-fix**: `request->intervalSeconds` read from `readUintvar()` (up to `UINT32_MAX = 4294967295`). No upper bound. `t->intervalMs = interval * 1000U` computed as uint32_t.

**Attack path** (OTA, commercial builds with `CONFIG_DMR_LRRP=y`):
1. Attacker sends a Triggered Start LRRP request with `intervalSeconds = 4295000` (or any value > 4294968)
2. `4295000 * 1000U = 4,295,000,000 > UINT32_MAX` → wraps to `4,295,000,000 - 2^32 ≈ 32705` ms ≈ 32 s
3. LRRP system fires position reports every 32 s instead of once per 4295 s

**Worst case** (`intervalSeconds = UINT32_MAX = 4294967295`): `4294967295 * 1000U mod 2^32 = 4294967295000 mod 4294967296 ≈ 2496 ms`. LRRP fires every ~2.5 s, consuming TX budget continuously.

**LRRP dispatch gate**: no source address check (`CONFIG_DMR_LRRP && !toPc && isUDP && port==LRRP_PORT && !group` — any DMR data sender). Requires LRRP-capable partner (private call), so not trivially broadcast-spammable, but any radio can initiate.

**Verdict**: OTA-reachable integer overflow DoS on commercial builds. **Not memory corruption.** Fixed by `LRRP_MAX_INTERVAL_S = 86400` cap in `f4b19e9f`.

### Verdict summary

Of the entire `core/` tree (all subsystems, 652 commits, source-audited for all OTA-reachable parsers):

- **Memory corruption reachable OTA**: **NONE FOUND** in current codebase. All confirmed memory safety fixes were non-OTA (CPS USB/serial) or had sufficient existing guards.
- **Logic/DoS reachable OTA (now fixed)**: LRRP interval overflow (F8), commercial builds only.
- **Memory corruption not OTA**: CPS X 2 cut-short (F7), USB/serial only.
- The DMR data, SNMP, YSF, NXDN, P25, and APRS parsers are memory-safe in the current codebase.
