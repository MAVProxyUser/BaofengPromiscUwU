<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Open25-DM32 Contributors -->

<p align="center">
  <img src="images/notice-me-senpai.png" width="240" alt="Notice me Senpai">
</p>

# BaofengPromiscUwU

> **Read before transmitting.** Physical testing used a 40 dB attenuator on each radio, a short BMC coax cable between them, and an underground, shielded basement setting. These are the operator-reported bench conditions; the archive does not claim a measured shielding effectiveness. Do not use this firmware unless you have the proper licensing, or equivalent conducted/shielded mitigations that ensure you are not making illegal emissions. The supplied automated clients permit only the two authorized bench frequencies, 144.125 and 145.525 MHz. QEMU requires no RF transmission.

A DMR-only research fork of Open25-DM32 / RadioFoundry. The upstream license, authors, and source attributions remain included.

**PromiscUwU fork:** see [the moan sender, packet format, build, and stock-QEMU proof](MOAN.md). UwU uses the learned group talkgroup; moan uses the selected station ID. The guarded knock is verified through two complete QEMU images and on the physical `.049` receiver, including a stopped scheduler and operator-confirmed frozen UI. CPS UwU installs a volatile marker that makes the ordinary CPS version response say `UwU!UwU`; its combined choices add Moan or the version-specific LED resident. The firmware also exposes serial-controlled send, status, log, reset, and application-update paths. The DMR-only scan starts at boot. Home on the heard screen selects the highlighted station and opens the payload choices; left OK opens Sender, P1 returns, and the arrows navigate. The voice/data combinations play a second UwU after their data. Auto moan and the version-specific Groan LED payload use binary-address passwords. Selected long menu rows scroll gently so their full text remains readable. The guide covers heard-target selection, manual digit editing, and the standalone emulator; the default Senpai theme matches the boot artwork.

[Browser installer](Installer/index.html) · [Repository QR artwork](RepoQRCode.png) · [Operator guide (PDF)](PromiscUwU-Guide.pdf)

## Release contents and verification

The release baseline is the supplied sender and **standard `DM32.01.01.049` stock firmware**, SHA-256 `03107b6f600e7fa95105af8324cff349c0f17fe30db249c14d11e79baa8da97a`. The ten menu payloads are tied to that image; the QR section distinguishes physical completion, complete transmitted records, and emulator screen completion. The completed sixteen-image Moan/Groan regression, stock provenance catalog, and version-specific address profiles remain supporting research. Wider CPS/QR hardware or emulator coverage is not a release claim.

Start with [the operator and lab guide](MOAN.md) for flashing, the physical key layout, scanning, choosing a heard station, manual send, the numeric address-password gates, and the full packet/corruption walkthrough. The archive includes the generated color [PDF guide](PromiscUwU-Guide.pdf), ready-to-flash sender, exact ELF, recoverable DBG2 receiver images, complete QEMU source and patches, pinned build-source archives, stock fixtures, and the standalone test clients.

**QR Code** and **UwU + QR Code** deliver the repository’s pink/purple [RepoQRCode.png](RepoQRCode.png) through a finite ten-message RAM transfer. Each message has an ordinary pass and a bounded selective-retry repair. The [QR walkthrough](MOAN.md#qr-code-put-the-repository-artwork-on-the-receiver) covers the menu, exact-stock selector, packet layout, screen renderer, and reproduction commands. The [pristine `.049` completion receipt](proofs/qr-art-pristine-049-result.json) records the gated ordinary-CPS response; the separate [DBG2 artwork receipt](proofs/qr-art-dm32-049-result.json) checks the staged bytes, decoded image hash, and completed draws. QR-only also passes the current archive-built emulator’s pixel and CPS checks. The combined menu choice emits the correct voice/data/voice sequence, but its complete screen activation remains unconfirmed in that emulator; the guide and release manifest retain the incomplete result.

The evidence is deliberately separable: `build/release/qemu-proof/` contains actual sender-to-stock-emulator captures and register results; `hardware-proof/stock-matrix/` contains completed physical confirmations; `hardware-proof/delivery-diagnostics/` preserves the bounded incomplete receptions and fault-stack analysis. `packet-analysis/` decodes every released modem capture and disassembles each version's Groan machine code. `waveforms/` contains all ten menu-mode I/Q WAVs and spectrograms, the baseline-specific Groan, CPS, and QR sets, and the original audible PCM clip. The I/Q WAVs are checked reconstructions of native modem captures, not independent RF recordings.

```sh
python3 tools/verify_release.py
python3 tools/prepare_upstream.py --out build/upstream-fixed
python3 tools/prepare_standalone.py --build-qemu
python3 tools/run_radio_pair.py --source build/upstream-fixed \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --uwu build/release/baofeng-promiscuwu-moan-dm32-049.bin \
  --mode groan --out build/my-stock-proof
```

The current sender passes **80 fresh QEMU cases**: sixteen stock versions × Moan, Groan, UwU + Moan, UwU + Groan, and Auto moan. [The complete current matrix](MOAN.md#fresh-five-mode-stock-regression) and `build/release/qemu-proof/release-regression/` bind every case to the exact sender, receiver, emulator, packets, and CPU observations. The current build’s physical version-by-version operator walk remains pending.

The address-password values and derivation are in the guide. A different build can move the functions. The physical matrix below is narrower than the complete emulator matrix because real reception must be observed, not inferred from a transmitting icon.

## Final hardware burndown

The current sender has an automated **physical UwU-only pass against ordinary `.049` with a passive DBG2 receiver**. The target's own AMBE decoder produced 7.68 seconds containing all five clips, with no new fault. [Listen to the actual received audio](audio/uwu-received-dm32-049.wav), see the [spectrogram](images/uwu-received-dm32-049.png), or reproduce the [debug-audio check](MOAN.md#automated-uwu-audio-spot-check). This establishes the ordinary `.049` baseline; the stock version-by-version operator walk remains separate.

[The operator-driven burndown](MOAN.md#final-operator-driven-hardware-burndown) asks which firmware family and starting version to use, hides NRF/NRFB by default, requires the displayed firmware version, and runs UwU, Moan, and Groan with a manual yes/no observation for each. The flash prompt also accepts `incompatible`, which records and skips an unsupported variant. It writes every answer immediately to an append-only audit log and resumes without losing completed results. Start with `python3 tools/final_radio_burndown.py --ports` and `--list`, then follow the guide's command. Run it in your Terminal so you can leave a prompt waiting indefinitely.

## Pristine stock downloads and guided verification

[The provenance catalog](firmware/stock-provenance.json) pins all sixteen stock images by MD5, SHA-1, and SHA-256. A fresh download of every image matches those hashes. Baofeng's current S3 archives independently match `.01.01.046` and `.01.L01.048`; the other versions have exact, commit-pinned historical mirror sources. The [operator guide](MOAN.md#obtain-and-verify-pristine-stock-firmware) explains the distinction and the truncated `.00.01.048` corpus image's verified complete stock source.

```sh
python3 tools/fetch_stock_images.py --refresh-vendor --download-all
python3 tools/test_stock_radios.py --fetch
```

Add `--qemu` to rerun the two-radio tests. The guide's `--hardware --flash` command installs the verified, unmodified stock image, selects the matching Groan profile, asks before each finite transmission, and saves your observed freeze/LED result. The `.040` physical proof also includes a per-burst receive ring: a shifted corrupted counter is judged by the actual stock-copy fault, not by a single magic value.

<!-- promiscuwu-stock-matrix:start -->
## PromiscUwU stock firmware test matrix

All **16 published stock images** complete the stock-PTT → heard-radio selection → moan → stopped-scheduler test. The stock corpus is pinned to [BaoFengMemoryCorruption commit d6ace9b](https://github.com/MAVProxyUser/BaoFengMemoryCorruption/tree/d6ace9b07e14249c8543bd95f27941017070292f/firmware/stock-images). Each result records the original image hash, the exact emulator startup compatibility bytes, the emitted DMR2 records, and full before/after CPU registers. The success condition is counter `0x5555775f`, fault PC `0x0300c080`, and an unchanged scheduler tick after another second of execution. The original receive/reassembly code executes in every row.

| Stock firmware | SHA-256 prefix | PTT records | Moan records | Result |
| --- | --- | ---: | ---: | --- |
| `DM32.00.01.034` | `0a5ac843a930` | 4 | 447 | Freeze confirmed |
| `DM32.00.01.037` | `c3d8c5b1e26a` | 4 | 447 | Freeze confirmed |
| `DM32.00.01.046` | `f8484c13c994` | 4 | 447 | Freeze confirmed |
| `DM32.00.01.048` | `c7c46f9f131f` | 4 | 447 | Freeze confirmed |
| `DM32.01.01.032` | `5ee2cb549792` | 4 | 447 | Freeze confirmed |
| `DM32.01.01.037` | `249bcd25a021` | 4 | 447 | Freeze confirmed |
| `DM32.01.01.039` | `101dd348b11b` | 4 | 447 | Freeze confirmed |
| `DM32.01.01.040` | `016962d82b92` | 4 | 447 | Freeze confirmed |
| `DM32.01.01.046` | `ab21bc8dedb2` | 4 | 447 | Freeze confirmed |
| `DM32.01.01.047` | `7c045763c5b9` | 4 | 447 | Freeze confirmed |
| `DM32.01.01.049` | `03107b6f600e` | 4 | 447 | Freeze confirmed |
| `DM32.01.02.046` | `1930cbe7c8ae` | 4 | 447 | Freeze confirmed |
| `DM32.01.L01.048` | `fda860febfcf` | 4 | 447 | Freeze confirmed |
| `DM32.NRF.01.049` | `aff6b4dc09dc` | 4 | 447 | Freeze confirmed |
| `DM32.NRF.02.049` | `a8a5fc80e711` | 4 | 447 | Freeze confirmed |
| `DM32.NRFB.01.050` | `6e7b9b9379b8` | 4 | 447 | Freeze confirmed |

The `.00.01.048` corpus file is a truncated analysis image. Its missing suffix comes from the byte-matching [complete stock dump](https://github.com/awkaplan/dm32uv-re/blob/024a0a9ad269f725d24534d355b0f5c975ddb292/data/firmware/patching/progmem_stock_DP570UV_20260926_FULL.bin), SHA-256 `9b08ce6d8d0b63617d9c1f9548d93ea6008a9ebce5cd36089752f74a62a09716`; the wrapper checks the entire shared prefix. The physical data-only and combined tests are confirmed on stock `.049`. The other rows establish emulator behavior at the decoded modem boundary; RF reception on each corresponding physical radio is not independently claimed. The standalone archive carries every stock file, profile, compatibility receipt, packet capture, and register result under `build/release/standalone/` and `build/release/qemu-proof/stock-matrix/`.
<!-- promiscuwu-stock-matrix:end -->

<!-- promiscuwu-groan-matrix:start -->
## Groan LED stock matrix

Every row boots the identified stock image, drives its ordinary PTT announcement, selects its exact receiver version in the sender menu, enters the binary-derived keypad password, and delivers the sender's actual queued records through the modeled modem. Read-only observations verify the installed idle callback, advancing scheduler and resident counters, and both LED GPIO states. These are emulator results; the existing physical stock LED confirmations are `.032` and `.049`.

| Receiving stock firmware | SHA-256 prefix | Idle callback | Tick address | Result |
| --- | --- | --- | --- | --- |
| `DM32.00.01.034` | `0a5ac843a930` | `0x47864` | `0x47870` | Red/green confirmed |
| `DM32.00.01.037` | `c3d8c5b1e26a` | `0x47ab8` | `0x47ac4` | Red/green confirmed |
| `DM32.00.01.046` | `f8484c13c994` | `0x47aac` | `0x47ab8` | Red/green confirmed |
| `DM32.00.01.048` | `c7c46f9f131f` | `0x426c4` | `0x426d0` | Red/green confirmed |
| `DM32.01.01.032` | `5ee2cb549792` | `0x423fc` | `0x42408` | Red/green confirmed |
| `DM32.01.01.037` | `249bcd25a021` | `0x426cc` | `0x426d8` | Red/green confirmed |
| `DM32.01.01.039` | `101dd348b11b` | `0x426cc` | `0x426d8` | Red/green confirmed |
| `DM32.01.01.040` | `016962d82b92` | `0x426cc` | `0x426d8` | Red/green confirmed |
| `DM32.01.01.046` | `ab21bc8dedb2` | `0x426c0` | `0x426cc` | Red/green confirmed |
| `DM32.01.01.047` | `7c045763c5b9` | `0x426c4` | `0x426d0` | Red/green confirmed |
| `DM32.01.01.049` | `03107b6f600e` | `0x426c4` | `0x426d0` | Red/green confirmed |
| `DM32.01.02.046` | `1930cbe7c8ae` | `0x426c0` | `0x426cc` | Red/green confirmed |
| `DM32.01.L01.048` | `fda860febfcf` | `0x426c0` | `0x426cc` | Red/green confirmed |
| `DM32.NRF.01.049` | `aff6b4dc09dc` | `0x426e8` | `0x426f4` | Red/green confirmed |
| `DM32.NRF.02.049` | `a8a5fc80e711` | `0x426e8` | `0x426f4` | Red/green confirmed |
| `DM32.NRFB.01.050` | `6e7b9b9379b8` | `0x426e4` | `0x426f0` | Red/green confirmed |

Exact plans and machine code are in `payloads/groan/`; complete register results and command captures are in `build/release/qemu-proof/groan-stock-matrix/`.
<!-- promiscuwu-groan-matrix:end -->

<!-- promiscuwu-hardware-matrix:start -->
## Physical receiver results

These runs use the actual PromiscUwU sender and a stock-derived, recoverable DBG2 receiver over the bench RF path. The receiver monitor observes memory and registers; the payload is delivered by radio. Each receiver image first passes its QEMU recovery and payload tests. A blank cell means no completed physical confirmation for that combination. The separate stock-image QEMU matrices above remain the complete sixteen-version comparison.

| Receiver lineage | Stock hash | Moan freeze | Groan red/green |
| --- | --- | --- | --- |
| `DM32.01.01.032` | `5ee2cb549792` | Confirmed | Confirmed |
| `DM32.01.01.037` | `249bcd25a021` | Confirmed | Confirmed |
| `DM32.01.01.039` | `101dd348b11b` | Confirmed | Confirmed |
| `DM32.01.01.040` | `016962d82b92` | Confirmed | Confirmed |
| `DM32.01.01.049` | `03107b6f600e` | Confirmed | Confirmed |

The saved results under `build/release/hardware-proof/stock-matrix/` include the exact monitor and sender identities, accepted-header/copy counters, CPU registers, and fault or LED samples.
<!-- promiscuwu-hardware-matrix:end -->

## Upstream project reference

The following is the inherited Open25/RadioFoundry documentation. Its general feature tables and release instructions describe upstream builds; the packaged PromiscUwU firmware is DMR-only. Use [the PromiscUwU operator guide](MOAN.md) and `build/release/` for this fork.

**Experimental firmware for the Baofeng DM-32UV, with two editions: Classic and Next.**

> [!CAUTION]
>
> ### ⚠️ IMPORTANT — FCC Warning & Disclaimer
>
> **Open25-DM32 is experimental firmware. It is NOT approved for commercial, public safety, emergency, or other critical communications.**
>
> **FCC Certification:** The Baofeng DM-32UV is FCC Part 90 certified for certain DMR and analog FM transmissions. **It is NOT certified for P25.** Installing this firmware does not change that certification or make the radio legal to use for P25 on commercial or public safety radio systems.
>
> **Transmit Restrictions:** To help prevent illegal use, this firmware blocks P25 transmission on certain frequencies commonly used by police, fire, EMS, and other public safety agencies. The radio may still receive signals on these frequencies, but transmitting P25 is blocked.
>
> **These restrictions do not cover every public safety frequency.** Just because the firmware allows you to transmit on a frequency does not mean you are legally allowed to use it. See the frequency table for a full list of allowed P25 transmit ranges.
>
> **Your Responsibility:** You are responsible for following FCC rules and making sure you have permission to transmit. Do not use this firmware to access, interfere with, or transmit on public safety radio systems. Keep in mind that P25 trunked radios may transmit registration and affiliation messages even when you are not pressing PTT.
>
> **Disclaimer:** This firmware is provided **AS IS**, with no warranty. The developers are not responsible for illegal transmissions, interference, FCC fines, damaged radios, lost data, or any other problems caused by using this firmware, to the extent allowed by law.
>
> **DO NOT RELY ON THIS FIRMWARE FOR EMERGENCY COMMUNICATIONS.**

[![Donate via GitHub Sponsors](https://img.shields.io/badge/Donate-GitHub%20Sponsors-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/tylerwatt12?metadata_project=open25-dm32)
[![Donate via Ko-fi](https://img.shields.io/badge/Donate-Ko--fi-FF6433?style=for-the-badge&logo=kofi&logoColor=white)](https://ko-fi.com/kd8zmm)

Open25-DM32 brings P25 to the DM-32, with programming from the radio's front
panel and browser tools for installation, programming, backup and recovery.
Both current builds include analog FM, DMR, conventional P25 and NXDN 4800/9600.
Classic keeps the RadioFoundry interface. Next adds a different interface and
P25 Phase 1 trunking.

**[Open the tools](https://kd8zmm.com/open25-dm32/)** ·
**[Classic CPS](https://kd8zmm.com/open25-dm32/classic-cps/)** ·
**[Next CPS](https://kd8zmm.com/open25-dm32/cps/)** ·
**[Flasher v3](https://kd8zmm.com/open25-dm32/v3/firmware.html)**

Report firmware and P25 problems to **[Open25-DM32 issues](https://github.com/tylerwatt12/Open25-DM32/issues)**.

## Choose your edition

| Open25-DM32 Classic | Open25-DM32 Next |
| :---: | :---: |
| ![Classic r14 Home screen in the light theme](images/classic-home.png) | ![Next Home screen in the light theme with the new glyphs and no product banner](images/next-home.png) |
| RadioFoundry interface with an Open25 / CLASSIC Home band | New interface with clock and a banner-free Home screen |
| ![Classic r14 P25 channel editor with NAC and TX contact](images/classic-settings.png) | ![Next P25 system editor in the light theme with the new glyphs, WACN and System ID](images/next-settings.png) |
| Conventional P25: NAC, contact target and radio ID | Trunked P25: systems, sites, WACN and System ID |
| **[0.1.0-rc1-r14 release candidate available](https://github.com/tylerwatt12/Open25-DM32/releases/tag/classic-0.1.0-rc1-r14)** | **Private development build · not publicly released** |

These screen examples use synthetic programming and the current native
renderers. Next is shown in light mode with its new glyphs. Both editions have
the Open25 signal-ring boot emblem. Classic keeps
its Home identity band; Next's Home banner has been removed. Both have light
and dark themes.

| Feature | Classic r14 | Next development build |
| --- | --- | --- |
| Analog FM | ✅ | ✅ |
| Conventional DMR | ✅ | ✅ |
| Conventional P25 Phase 1 | ✅ | ✅ |
| NXDN 4800 / 9600 | ✅ | ✅ |
| Trunked P25 Phase 1 | ❌ | ✅ |
| P25 encryption | ❌ | ✅ AES-256, DES-OFB, ADP/RC4 |
| Programming | Front panel · matched Classic CPS | Front panel · matching Next CPS development tools |
| Extended RX included by default | ✅ | ✅ |
| Source in this repository | ✅ | ❌ Private |


### Unreleased source update

Current `main` includes a P25 transmit guard adapted from
[RadioFoundry PR #745](https://github.com/RadioFoundry/RadioFoundry/pull/745).
Either WACN `BEE00`–`BEEFF` or System ID `00A` blocks P25 transmission when
that system identity is known. Trunking-enabled builds also refuse registration
and affiliation and wait for verified serving-system identity before access.
Reception remains available, and the guard has no override.

Ordinary conventional P25 uses NAC, unit and talkgroup IDs. The conventional
receive path applies this guard only if validated system-status link control
reveals a blocked trunked identity; it never treats a NAC as a System ID.
Observed carrier blocks last until reboot. This source does not add trunking
to the default Classic feature set.

This is source-only development version `open25-classic-0.1.0-rc1-r15-dev`.
Host regressions and firmware build/stack/reproducibility checks pass; new RF
qualification is pending. The downloadable release remains r14. To reproduce
released r14, use the `classic-0.1.0-rc1-r14` tag.

## Get started

**Classic r14 is available now.** Next is still in development and has no public
firmware download. See the [release notes](https://github.com/tylerwatt12/Open25-DM32/releases)
for earlier versions.

1. Open [Flasher v3](https://kd8zmm.com/open25-dm32/v3/firmware.html) in desktop Chrome or Edge.
2. Connect your DM-32UV and choose **Classic → Standard · DM-32UV**.
3. Save a full-radio backup and keep it somewhere safe. A CPS settings file is not a full backup. Only restore a backup to the radio it came from.
4. Follow the flasher's steps to install the firmware. If it asks you to save a recovery ZIP, keep that too.
5. Open [Classic CPS](https://kd8zmm.com/open25-dm32/classic-cps/) and choose **Read from Radio** before making changes.

### Upgrading from r13

The flasher can convert settings from the published r13 build to r14. It checks
the radio first and requires a saved recovery ZIP before making changes.

**Do not write an old r13 settings file or saved draft to r14.** P25 settings
now use contacts to choose who you call. Use the r14 profile in Classic CPS.
Switching CPS profiles does not convert an old file.

Other firmware versions do not have a supported direct upgrade to r14.
The [older r13 package](https://kd8zmm.com/open25-dm32/releases/classic/standard/Open25-DM32-Classic-0.1.0-rc1-r13-p25-tx-cleanup-application.zip)
can be used as an extra step for compatible installations through the flasher's
local-file option. Check compatibility first; older settings may need to be
entered again. A recovery ZIP does not replace your full-radio backup.

## Programming

Both editions can be programmed from the radio's buttons. For browser programming,
use **[Classic CPS](https://kd8zmm.com/open25-dm32/classic-cps/)** for Classic and
**[Next CPS](https://kd8zmm.com/open25-dm32/cps/)** for a matching Next build.
Their settings files are not interchangeable.

Classic r14 supports P25 group, private and all-call contacts, with separate
receive and transmit NACs. The CPS also supports FM, DMR and NXDN.

## Frequency table

Applies to both builds. All ranges are in MHz.

| Frequency range (MHz) | TX | RX |
| --- | --- | --- |
| 16–65 | ❌ | FM, DMR, P25, NXDN |
| 136–144 | FM, DMR, NXDN | FM, DMR, P25, NXDN |
| 144–148 (US 2M HAM) | FM, DMR, P25, NXDN | FM, DMR, P25, NXDN |
| 148–151.820 | FM, DMR, NXDN | FM, DMR, P25, NXDN |
| 151.820–151.940 (MURS) | FM, DMR, P25, NXDN | FM, DMR, P25, NXDN |
| 151.940–154.570 | FM, DMR, NXDN | FM, DMR, P25, NXDN |
| 154.570–154.600 (MURS) | FM, DMR, P25, NXDN | FM, DMR, P25, NXDN |
| 154.600–174 | FM, DMR, NXDN | FM, DMR, P25, NXDN |
| 174–400 | ❌ | FM, DMR, P25, NXDN |
| 400–420 | FM, DMR, NXDN | FM, DMR, P25, NXDN |
| 420–450 (US 70CM HAM) | FM, DMR, P25, NXDN | FM, DMR, P25, NXDN |
| 450–462.550 | FM, DMR, NXDN | FM, DMR, P25, NXDN |
| 462.550–462.725 (FRS/GMRS) | FM, DMR, P25, NXDN | FM, DMR, P25, NXDN |
| 462.725–467.550 | FM, DMR, NXDN | FM, DMR, P25, NXDN |
| 467.550–467.725 (FRS/GMRS) | FM, DMR, P25, NXDN | FM, DMR, P25, NXDN |
| 467.725–480 | FM, DMR, NXDN | FM, DMR, P25, NXDN |
| 480–700 | ❌ | FM, DMR, P25, NXDN |
| 700–740 (Experimental with significantly reduced sensitivity) | ❌ | FM, DMR, P25, NXDN |
| 764–776 (Experimental with significantly reduced sensitivity) | ❌ | FM, DMR, P25, NXDN |
| 794–824 (Experimental with significantly reduced sensitivity) | ❌ | FM, DMR, P25, NXDN |
| 851–870 (Experimental with significantly reduced sensitivity) | ❌ | FM, DMR, P25, NXDN |

## Known limits

- P25 Phase 2 and LSM are not supported.
- Extended 700/800 MHz reception has not been fully tested on the hardware.
- Classic P25 transmit audio can be quieter than Next.
- Startup and programming-cable problems, NXDN recovery after damaged signals, and behavior during long periods of traffic are still being checked.
- CTCSS tones may drop while sending DTMF keypad tones.

Testing is ongoing. Support for a feature does not guarantee it will work with
every radio or system.

## Source and credits

Classic builds on [RadioFoundry](https://github.com/RadioFoundry/RadioFoundry).
See [LICENSE](LICENSE), [LICENSES](LICENSES), [notices](notices) and
[FORKING.md](FORKING.md) for licenses and credits, including the ISC mbelib notice.

This repository contains **Classic source only**. Next source is private.
Firmware downloads are hosted on kd8zmm.com.
**[BUILD.md](BUILD.md)** has the source and build instructions.

## Support the project

Donations help pay for development and testing:
[GitHub Sponsors](https://github.com/sponsors/tylerwatt12?metadata_project=open25-dm32) ·
[Ko-fi](https://ko-fi.com/kd8zmm).

Report bugs through [GitHub Issues](https://github.com/tylerwatt12/Open25-DM32/issues).
Include your edition, version, radio model and steps to repeat the problem.
Keep backups, keys and private radio data out of public reports.
