# PromiscUwU operator and lab guide

> **Read before transmitting.** Physical testing used a 40 dB attenuator on each radio, a short BMC coax cable between them, and an underground, shielded basement setting. These are the operator-reported bench conditions; the archive does not claim a measured shielding effectiveness. Do not use this firmware unless you have the proper licensing, or equivalent conducted/shielded mitigations that ensure you are not making illegal emissions. The supplied automated clients permit only the two authorized bench frequencies, 144.125 and 145.525 MHz. QEMU requires no RF transmission.

The DM32 boots through **Notice me Senpai!!!**, starts a promiscuous receive scan, and keeps a list of the radios it hears. Pick a station, review the settings learned from its transmission, and send five UwU voice clips, the moan UI-freeze demonstration, the version-specific Groan red/green LED payload, or the repository QR artwork. The voice/data combinations put an UwU before and after the data. CPS UwU provides a separate serial execution marker, alone or combined with Moan or Groan. This firmware is DMR-only: analog FM records are excluded from scanning and channel selection, and FM is disabled in the build. The default Senpai screen theme matches the pink, white, black, and rose boot artwork.

The release baseline is **standard `DM32.01.01.049`**, stock SHA-256 `03107b6f600e7fa95105af8324cff349c0f17fe30db249c14d11e79baa8da97a`. The supplied sender, exact-build address passwords, ten menu payloads, and release captures are tied to that image. The QR results explicitly distinguish a complete transmit capture from a completed receiver draw. The completed broader Moan/Groan matrix and other stock profiles remain available for research; they do not imply that every regional firmware is compatible with your hardware or that every QR/CPS profile has completed a physical test.

![Boot splash](images/notice-me-senpai-qemu.png)

## Install or update the sender

The [browser installer](Installer/index.html) accepts the supplied DM32 vendor-update `.bin` through Web Serial in Chrome or Edge. Its offline protocol test checks the same handshake, wrapper, CRCs, and block framing as the serial loader. The serial loader below is the physically tested bench path.

The archive includes the ready-to-flash vendor image, codec-bearing application, application ZIP, serial loader, and Python loader package. Identify the sender's serial port first; USB names can change. On this bench the sender is `/dev/cu.usbserial-1120`.

```sh
python3 -m pip install -r build/release/serial-flasher/requirements.txt
python3 build/release/serial-flasher/serial_loader.py \
  build/release/baofeng-promiscuwu-moan-dm32-049.bin \
  --port /dev/cu.usbserial-1120
```

Enter vendor update mode by holding PTT and SK1 while switching on; leave the green LED steady. When the update completes, power on normally if the screen stays dark. The receiver stays on its matching digital channel. A vulnerable stock receiver's expected moan result is an unresponsive UI; power-cycle it to recover.

For an already-running PromiscUwU sender, the RAM-stub updater can replace the application without the bootloader buttons:

```sh
python3 tools/flash_running.py --source build/upstream-fixed \
  --port /dev/cu.usbserial-1120 \
  --image build/release/baofeng-promiscuwu-moan-codec.bin
```

The stub checks the board, writes changed sectors, verifies their CRCs, and resets. The Python client and updater open Digirig RTS/DTR low because RTS is wired to PTT.

For packet decoding, waveform reconstruction, and PDF generation, create the pinned release-tool environment once. Activate it before running those helpers:

```sh
python3 -m venv build/release-docs-venv
. build/release-docs-venv/bin/activate
python -m pip install -r tools/requirements-release.txt
```

## The physical controls

The top-row keys handle ordinary operation. The numeric keypad is required for the two address-password gates.

| Physical key | Normal use | Editing a number |
| --- | --- | --- |
| Left OK/menu key | Open Sender menu; press again at its root to return to listening | Return to Sender menu without saving |
| P1 | Back one screen; hold to return to listening | Move to the previous digit |
| Up / Down | Move the highlight | Increase / decrease the selected digit |
| P2 | More actions; on the listening screen, toggle scanning | Move to the next digit |
| Right green Home | Select, open, or confirm | Save the number |

The bottom of the display follows that physical left-to-right order. Its second line tells you what each key does now. **Home is the confirm key.** The left key marked OK opens the menu. When a selected row is too long, its full label and value scroll gently from side to side. The motion pauses at both ends and restarts when the selection changes; other rows stay still. [Animated emulator preview](images/sender-marquee.gif).

![Heard screen from the release emulator](images/sender-heard-screen.png)

## Scan, choose, and send

1. After startup, let the scan run. To stop or restart it, press the left OK key, highlight **Stop scan** or **Start scan**, and press Home. P2 on the listening screen is a shortcut.
2. Up/Down on the listening screen highlights a heard station. Press **Home** to select it. Scanning stops and the payload chooser opens immediately. The Sender menu also offers **Selected ID** and a stable **Heard radios** list.
3. Choose the payload with Up/Down and Home. The resulting **Send settings** screen contains the frequency, color code, timeslot, station ID, and group talkgroup captured from that reception. **Send now** is already highlighted.
4. Review or edit the fields, then press Home on **Send now**. Choosing a payload alone does not transmit.
5. For another station, open the Sender menu and restart scanning.

The shuffle visits every readable conventional DMR channel once per pass, including entries marked scan-skip, then draws a new order. FM entries are not eligible. With the built-in codeplug this excludes channels 10–16; channels 2 and 6 remain eligible. **Radio settings** opens the ordinary radio settings directly. Up/Down, Home, P1 and P2 operate its lists, confirmations, and additional actions. The default theme is Senpai; Display also offers Light and High contrast.

![Payload choices](images/sender-payload-choice.png)

## Manual settings without the number keypad

Choose **Manual send**. Select a numeric field with Home. The selected digit appears in brackets. P1/P2 move the brackets; Up/Down change that digit; Home saves. Frequency is displayed in MHz, but its editor contains nine digits in Hz: `145525000` means 145.525 MHz. IDs use eight decimal digits, including leading zeroes while editing. Invalid values stay in the editor with an explanation. **My source ID** saves the ID into the codeplug.

![Send settings](images/sender-send-settings.png)

| Field | Meaning |
| --- | --- |
| Freq MHz | Exact transmit frequency; the radio's supported TX bands are checked |
| Color code | DMR color code, 0 through 15 |
| Timeslot | DMR timeslot 1 or 2 |
| Target ID | Individual receiving station, 1 through 16777215 |
| Voice talkgroup | Group destination for UwU audio |
| My source ID | Sender's own codeplug DMR ID |
| Payload | UwU, UwU + moan, Moan only, Groan LED, UwU + groan, CPS UwU, CPS UwU + moan, CPS UwU + groan, QR Code, or UwU + QR Code |
| Groan firmware | Exact stock version on the receiving radio; defaults to DM32.01.01.049 |
| Send now | Apply the reviewed settings and queue transmission |

UwU sends **five group-voice clips** on the selected talkgroup. UwU + moan sends one group-voice clip, waits six quiet seconds after TX releases, sends the data knock, waits for the queue to finish and two more quiet seconds, then plays another group-voice clip. UwU + groan uses the same sequence with the LED packet. The final sound is an audible check: a receiver that still plays it has not frozen. The three CPS choices carry data only; they do not play these voice cues. Moan only sends data once the channel and modem are ready. The data destination is the station ID, even when the station was heard on a group talkgroup. If the configured source ID equals the destination, the data batch uses a different nonzero 24-bit source ID.

## Auto moan on scan

The Sender menu's **Auto moan on scan** row toggles ON/OFF with Home. It starts **OFF and locked after each reboot**. Enter the moan function address when prompted, turn it on, then start scanning. A newly heard station on either bench frequency, **144.125 or 145.525 MHz**, supplies its station ID, color code, timeslot and receive frequency. The sender waits for the call to clear and for six quiet seconds, stops scanning, queues the data-only knock, then resumes scanning when the data transaction finishes. Consecutive receptions of the same station on the same frequency do not repeatedly queue the knock; toggling the setting off/on clears that suppression. Stop scan prevents new automatic work. A batch already on air finishes normally.

Automatic sending on other codeplug frequencies is excluded from this packaged bench build. Manual selection still presents the normal radio parameters. The emulator uses decoded modem records and never keys a physical transmitter.

## Address passwords and target firmware selection

The gates are a deliberate reverse-engineering exercise. Type the **decimal** address using the numeric keypad and press Home. P1 cancels the unlock; P2 erases one digit. Unlocks last until reboot. These values belong to the supplied sender binary; rebuilding can move the functions.

| Gate | Sender symbol | Hex address | Decimal keypad password |
| --- | --- | --- | --- |
| Auto moan on scan | `radio_moan_request` | `0x3010094` | **`50397332`** |
| Groan LED, UwU + groan, CPS UwU + groan, QR Code, and UwU + QR Code | `radio_groan_request` | `0x30100c0` | **`50397376`** |

![First-use unlock with Cancel](images/sender-unlock-prompt.png)

![Numeric address unlock](images/sender-address-unlock.png)

To derive them manually from the exact ELF shipped beside the image:

```sh
build/toolchain/bin/csky-elf-nm -n build/release/baofeng-promiscuwu.elf | \
  rg ' (radio_moan_request|radio_groan_request)$'
python3 tools/payload_passwords.py --elf build/release/baofeng-promiscuwu.elf
```

`nm` prints hexadecimal addresses; convert each with `python3 -c 'print(int("HEX_FROM_NM",16))'`. The helper performs that conversion directly from the ELF symbol table.  Do not use an address from a different build.

For a manual check against the raw application `.bin`, subtract its load address `0x0300c000` from the symbol address. In this release the two entry offsets are `0x4094` and `0x40c0`. A vendor-update `.bin` has an additional `0x100`-byte wrapper. Disassemble the named ELF routine, then compare its first instruction bytes with the bytes at that file offset:

```sh
build/toolchain/bin/csky-elf-objdump -d \
  --disassemble=radio_moan_request build/release/baofeng-promiscuwu.elf
build/toolchain/bin/csky-elf-objdump -d \
  --disassemble=radio_groan_request build/release/baofeng-promiscuwu.elf
python3 -c 'from pathlib import Path; b=Path("build/release/baofeng-promiscuwu-moan-application.bin").read_bytes(); print("moan", b[0x4094:0x40a4].hex()); print("groan", b[0x40c0:0x40d0].hex())'
```


Open **Sender → Payload settings → Groan firmware**, then select the receiving radio's exact version. The same selector is available at the bottom of Send settings. It changes the reassembly-buffer, counter, staging, idle-hook, tick, memcpy, receive-state, CPS callback, and UI drawing addresses embedded in the selected payload. The version list is backed by hash-identified stock profiles, rather than one guessed offset for an entire product family. Selection is saved by its exact firmware version name and survives a reboot. Groan only sends the LED data; UwU + groan adds the two voice cues. Reboot the receiving radio to remove the RAM-only LED loop.

Locked send actions open the numeric address prompt on first selection or first send. **P1 cancels**, P2 erases a digit, and Home submits. Cancelling leaves the optional feature disabled and sends nothing. A correct password resumes a pending send once; selecting a payload merely unlocks its selection. The unlock lasts until the sender reboots.

## Address calculation: stock and DBG2

A DBG2 image is not a globally shifted firmware. The builder preserves the original startup copy/zero table and replaces selected calls with branches into an appended monitor. For all sixteen supplied stock/DBG2 pairs, the verified runtime equation is **`A_dbg = A_stock`**. Use the exact stock SHA-256 to choose the profile; a different firmware release requires its own scan. The monitor's new functions have addresses from its own manifest and ELF.

```text
Runtime address A                 Flash address F
XIP code                          F = A
copied IRAM code/data             F = iram_flash + (A - iram_start)
copied SRAM data                  F = sram_flash + (A - sram_start)

File offset = F - image_base + wrapper_size
raw 1 MiB program flash: image_base=0x03000000, wrapper_size=0
raw application:         image_base=0x0300c000, wrapper_size=0
vendor-update .bin:      image_base=0x0300c000, wrapper_size=0x100
BSS has runtime addresses but no initialized file bytes.

Reassembler write geometry (all arithmetic modulo 2^32):
B = buffer address       C = adjacent counter       T = target hook
counter byte offset = C-B       counter block DBSN = (C-B)/10
crafted counter V = T-B-10      next destination = B+(V+10) = T
.049: V = 0x426c4-0x3c2b6-10 = 0x6404
```

The `-10` is the stock append routine's increment after overwriting its own counter. It is not a DBG2 correction. File wrappers, copied RAM code, and actual firmware-version changes are three different issues. Verify them independently:

```sh
python3 tools/firmware_offsets.py \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --profile build/release/standalone/profiles/DM32.01.01.049-03107b6f600e.json \
  --derived build/release/debug-receivers/DM32.01.01.049-03107b6f600e \
  --address 0x1024e
```

The compact [verified address table](firmware/verified-payload-addresses.json) lists all sixteen stock hashes and the independently verified zero DBG2 runtime delta. The checker verifies both image hashes, the unchanged startup layout, and every manifest splice's original/replacement bytes. It refuses an unmatched image. `tools/scan_stock_firmware.py` resolves the separate stock profiles.

## Packet and corruption

The physical `.049` [Moan fault receipt](proofs/moan-stock-049-result.json) proves the stopped scheduler and redirected stock memcpy. The matching [Groan result](proofs/groan-stock-049-result.json) requires the installed idle hook at `0x56000`, an advancing scheduler and resident counter, and both LED GPIO states. Sender setup and password entry happen before the target reset; each clean trial begins from known receive state. The receiver debugger only observes the delivered code and its effects.

The [CPS UwU receipt](proofs/cps-uwu-stock-049-result.json) binds RF installation to the ordinary `PSEARCH` response `06 55 77 55 21 55 77 55`. The [CPS UwU + Groan receipt](proofs/cps-groan-049-current-result.json) additionally requires that response after checking the LED resident. A stale OEM CPS information session can consume a repeated query: the supplied client first sends `ff ff ff ff 0c`, then `PSEARCH`. That exits the session without resetting the RAM payload.

The ordinary 180-record Groan first pass has an independent [HackRF decode](proofs/groan-rf-049-result.json): its addressed header and all 83 confirmed blocks decode exactly. The joined 830 bytes hash to `6c4d28fb8d2a2f456cd665c39b7ecd9bceb01faf024fd2173be873f4dc91a16b`. The shipped sender preserves that pass and adds the documented 207-record repair. Its complete native capture and current receiver result are checked separately. The [physical dispatch-ring decode](proofs/groan-stock-049-rx.txt) and [machine-readable trace](proofs/groan-stock-049-rx.json) illustrate the individual stock callbacks; enable that heavier recorder for diagnosis, and use the light recoverable monitor for decisive delivery checks.

![Independent HackRF Groan capture](images/groan-rf-049.png)

The standalone archive carries the finite signed-I/Q recording, discriminator WAV, full decoder log, and comparison under `build/release/hardware-proof/groan-rf-049/`. It also carries pinned DSD-FME, mbelib, and HackRF host source archives. Docker and the system compiler/library dependencies are still required to build those tools. Reproduce the independent decode:

```sh
python3 tools/prepare_rf_decoder.py
python3 tools/decode_groan_rf.py build/release/hardware-proof/groan-rf-049 \
  --start 0 --end 11.5 \
  --plan payloads/groan/DM32.01.01.049-03107b6f600e/plan.json \
  --source-id 1234567 --destination-id 123 --out build/my-rf-decode
```

For a new recording, start `python3 tools/capture_rf.py --frequency 145525000 --seconds 30 --out build/my-rf-capture` in one terminal, then send one finite menu payload. Select the actual transmission interval when decoding. The capture helper is receive-only; the transmitted waveform remains the sender firmware's native modem output.

The exact [Moan and Groan modem fixtures](payloads/packet-contract/manifest.json) are source-controlled. `python3 tools/test_packet_contract.py` validates their framing and deliberately rejects known bad mutations. Run `tools/verify_packet_contract.py` against a newly captured sender stream before accepting any packet-format change.

The ordinary Moan pass consists of two 120-record messages, about 7.20 seconds each at one selected-slot burst every 60 ms. A bounded 207-record selective-retry repair follows, making 447 records in the finite data batch. The confirmed header follows the addressed preambles immediately; headerless rate-half warmup blocks are not part of this format. The four guard blocks matter: a physical capture missed DBSN 0, leaving the original 83-block packet with a corrupted counter but no following copy. Replaying that exact loss in QEMU reproduces counter `0x77555581` and a running scheduler. With 87 blocks, the same loss reaches the stock fault handler. This is a UI-freeze proof, with no executable payload embedded in the message. The addressed CSBK preamble is part of normal DMR data-call setup. On the physical receiver it changes the trace from headerless warmup receptions to an accepted confirmed-data header and the full corruption path.

```text
32 × CSBK                         addressed data-call preamble
 1 × DATA_HEADER                 12 bytes including masked CRC-16
87 × DATA_RATE_12                 confirmed blocks, 12 bytes each

DATA_HEADER:
  43 30 | destination[3] | source[3] | d7 00 | CRC16[2]
  ^^ ^^                                ^^          
  |  SAP 3                             first try, 87 blocks
  individual, response requested, confirmed data (DPF 3)

Confirmed block:
  [DBSN:7 | CRC9 bit8:1] [CRC9 bits7:0] [10 data bytes]
  DBSN = 0..86; CRC9 uses the rate-1/2 mask.
  Joined data = 866 bytes of repeated "UwU" + CRC32 little-endian.

Stock DM32.01.01.049:
  RF deframe interrupt
       -> DATA_HEADER initializes confirmed reassembly
       -> each valid block appends 10 bytes
       -> buffer 0x0003c2b6 + unchecked accumulated length
       -> adjacent counter at 0x0003c5e0 is overwritten
       -> corrupted counter is used for the next destination
       -> stock fault handler 0x0300c080; scheduler stops
```

The ordinary Groan pass uses 32 addressed CSBK preambles, 64 warmup records, one confirmed header and 83 confirmed blocks: 180 records. One 207-record DBSN-addressed repair follows, for 387 records total. The repair resets and re-stages the safe prefix before committing the redirected write. DBSN/CRC9 and the final message CRC remain valid. At the version-specific adjacent counter, the packet changes the next copy destination so that subsequent bytes write the staged installer and the idle callback. The installer copies its executable routine to RAM `0x00056000`, clears a counter at `0x00056100`, then installs the routine as the OS idle hook. The routine uses the stock tick and LED GPIO registers to alternate red/green while the scheduler continues. Each stock version has its own `payloads/groan/<version-and-hash>/plan.json`, exact records, joined data, installer, and resident machine code.

```text
RF -> confirmed reassembler -> unchecked append
                  |                 |
                  |                 +-> adjacent count overwritten
                  +-> redirected copy -> staged C-SKY installer
                                         -> stock idle callback
                                         -> RAM LED loop at 0x56000
```

Regenerate every hash-bound LED packet and the sender's embedded table with `python3 tools/build_groan_profiles.py`. The generator rejects unrecognized profile/image pairs. `tools/dmr_packet_builder.py` contains the packet planner, CRCs, and corruption mapping.

The capture format used by the emulator is **DMR2**, a decoded modem boundary, not raw RF IQ: `"DMR2" | frequency BE32 | CC u8 | chip slot u8 | data type u8 | length u8 | payload[24]`. Header/data payload bytes are the actual sender output. BPTC, dibit modulation, and the analog RF path remain the physical modem's job.

<!-- promiscuwu-details:start -->
## What actually crosses the boundary

The useful distinction is ordinary DMR voice versus malformed-but-checksummed DMR data. UwU is a group voice call. Moan and Groan are individual confirmed-data calls to the selected station ID. The receiving station's source ID, group talkgroup, color code, timeslot, and frequency are separate fields; substituting the talkgroup for the data destination is a common way to produce a convincing-looking transmission that does nothing.

```text
Selected heard entry
 +-- frequency / CC / slot ----------------------> both paths
 +-- heard talkgroup ----------------------------> UwU GROUP voice
 +-- heard station ID ---------------------------> moan/Groan DATA
 +-- sender's own ID (made distinct if necessary) -> source field

Voice: PCM -> AMBE+2 -> group LC + voice bursts -> speaker
Data : CSBK -> confirmed header -> data blocks -> stock reassembler
                                                  |
                                                  +-> unchecked copy
```

### UwU audio and voice framing

`overlay/core/dmr/ambe/uwu_pcm.h` contains the actual sound: an `int16_t` array of 8,160 signed, mono, 8 kHz samples, or 1.02 seconds. `ambeVoiceTxClip()` feeds 160 samples per 20 ms callback into the normal vocoder encoder in place of microphone audio. The callback waits when the voice queue is full and zero-pads a partial final frame. A `final=true` clip mutes the microphone tail until the call ends. The five-clip mode keeps PTT asserted across its replays. Combined modes use one clip before and one after the data transaction.

```text
const int16_t uwu_pcm[8160]     16,320 bytes in the sender image
             |
             +-> 51 x [160 PCM16 samples]      20 ms each
                         |
                     AMBE+2 encoder
                         |
             [9-byte air frame] x 3           60 ms speech
                         |
             [108 voice bits | 48 middle bits | 108 voice bits]
                         |                     264-bit DMR burst
             six-burst voice superframe A..F
             A: voice sync; B..F: EMB / embedded link control

9-byte full link control before RS parity:
  [PF/FLCO] [FID] [service] [destination BE24] [source BE24]
  FLCO=0 means GROUP voice. FLCO=3 would mean individual voice.
  The radio adds the full-LC parity/coding and normal terminator.
```

The captured five-clip run contains 106 native modem commands, including 102 voice bursts. Its example LC is `00 00 00 00 00 01 72 3e 7b`: group call, talkgroup 1, source ID `0x723e7b`. The first 27-byte voice payload is `aacaa052460040484c aacaa052460040484c aacaa0524601405a4c`. Those three nine-byte fields are encoded speech, not ASCII. All commands, timestamps, LC bytes, and AMBE frames are printed in `build/release/packet-analysis/uwu-decoded.txt`; the original JSONL is beside the passing menu test.

The archive includes `waveforms/uwu-original-clip.wav` (one audible clip), `uwu-speaker-reference.wav` (five audible clips), and `uwu.wav` (the complete reconstructed stereo I/Q transmission). Paths are relative to `build/release/`. To make a different sound, supply an uncompressed PCM16 WAV; the helper downmixes and resamples it to the encoder's 8 kHz format:

```sh
python3 tools/encode_pcm_clip.py replacement.wav \
  --symbol post_data_pcm --out build/post_data_pcm.h
```

The generated header defines `post_data_pcm` and `POST_DATA_PCM_SAMPLES`. The final voice cue is the `ambeVoiceTxClip()` call in `moan_voice_tick()` in `overlay/core/ui/ui_app.c`; using this separate array there changes only the after-data sound. If adding it to the overlay, include the header and update the corresponding file hashes in `sources.lock.json`, then rebuild and derive the new address passwords from that exact ELF. The supplied release still uses UwU for both cues.

### Moan: an out-of-bounds write with a visible fault

For stock `.01.01.049`, the reassembly base is `0x3c25c`, the append buffer is `base+0x5a = 0x3c2b6`, and the 32-bit accumulated length is `base+0x384 = 0x3c5e0`. Their separation is **810 bytes**, or 81 ten-byte confirmed blocks. The first-transmission branch copies sequentially; a selective-retry branch instead derives its position from DBSN. The first branch reloads the accumulated length after `memcpy`, so the value just overwritten becomes the basis of the following destination. CRC9 is checked later in this function.

```c
// Source-free reconstruction of the relevant stock first-try path.
data_len = rate_bytes - 2;             // rate 1/2: 12 - 2 = 10
memcpy(state.buffer + state.used, wire + 2, data_len); // no bound
state.used = state.used + data_len;    // reloads overwritten state.used
check_crc9_and_update_block_tracking(wire);           // too late
```

```text
.049 RAM / joined confirmed DATA (little-endian CPU)

0x0003c2b6  +0      blocks 0..80   810 bytes: 55 77 55 ... ("UwU")
            ...
0x0003c5e0  +810    block 81      55 77 55 55 77 55 55 77 55 55
             ^                   +-----------+
             used u32 <----------| 0x55557755 |  bytes 55 77 55 55
                                 +-----------+
                                  reload + 10 = 0x5555775f

block 82 destination = 0x0003c2b6 + 0x5555775f = 0x55593a15
                       outside valid target RAM
                                   |
                                   v
                         memcpy store fault -> frozen scheduler/UI
```

The real `.049` DBG2 fault record has a valid CRC, exception PC `0x0002b342`, saved return address `0x030254ca`, stack pointer `0x00035284`, and current TCB `0x000341dc`. At the exception PC, stock `memcpy` is executing `str.b r12, (r0, r3 << 0)`. The return address immediately follows the unchecked call at `0x030254c6`. That is the short, defensible backtrace: **reassembly first-try copy → stock memcpy → invalid store**. The saved stack words and candidate return addresses are included; they are not represented as a complete symbolic unwind.

### The bounded repair pass

The sender keeps the ordinary payload above, then sends one 207-record repair. The stock selective-retry branch (`FIRST=0`) computes `buffer + DBSN*10`; therefore repeating a block repairs that exact position rather than shifting the following instructions. Two copies of DBSNs 0..80 stage the original installer. Four copies of DBSN81 overwrite the same counter location. A proprietary `DPF=15, SAP=1` header then reaches another unchecked copy using the retained counter. Its bytes 5..9 supply the five-byte hook write. The ordinary header CRC16 remains valid. No debugger action supplies these writes.

```text
32 addressed CSBK preambles
  -> 4 confirmed headers: FIRST=0, BLOCKS=127
  -> DBSN 0..80                 write buffer + DBSN*10
  -> 4 repeated headers         reset accumulated counter
  -> DBSN 0..80 again            repair the same prefix positions
  -> DBSN 81 four times         overwrite counter with V
  -> proprietary header         [1f 00 00 00 00 | five data bytes | CRC16]
                                    |
                                    +-> memcpy(buffer + (V+10), data, 5)
                                        .049 Groan/CPS: idle hook @ 0x426c4
                                        value 0x0003c2c8 -> staged code
```

The complete finite counts are 447 records for Moan, 387 for Groan and each CPS mode, and 390 per QR logical message. The packet verifier checks both the unchanged first pass and the exact repair bytes. The decoded captures annotate the positioned writes and the proprietary five-byte append separately. `firmware/verified-payload-addresses.json` includes the five-byte copy return address for each stock hash; the archive also contains the actual stock header-handler disassembly under `build/release/packet-analysis/stock-reassembler/`.

### Groan: the same write redirected into an idle callback

Groan gives block 81 a useful counter value, then uses block 82 to replace the version's µC/OS-III idle callback. The payload does not need to guess an arbitrary task stack or saved return address. The idle callback is a concrete writable function pointer resolved separately for each stock image. The task scheduler remains alive while the installed callback alternates the LED bits.

```text
.049 layout                            DATA bytes / effect
0x0003c2b6 + 0     ordinary prefix      protocol fields and padding
0x0003c2c8 +18     staged installer     C-SKY instructions, then resident
0x0003c5ae +760    CRC32 fixup          92 e7 78 1e
0x0003c5e0 +810    block 81             04 64 00 00 00 00 00 00 00 00
                                           used = 0x6404
                                           reload +10 = 0x640e
0x000426c4        redirected block 82  c8 c2 03 00 00 00 00 00 00 00
                   ^ idle callback         points to 0x0003c2c8
                   |
                   +--> installer: clear callback while copying
                         memcpy(0x56000, staged resident, 66)
                         *(u32*)0x56100 = 0
                         idle_callback = 0x56000
                                   |
                                   v
                       ++*(u32*)0x56100
                       phase = (stock_tick >> 7) & 1
                       GPIO[1:0] = phase ? 2 : 1
                       return to µC/OS-III
```

Here `0x6404 = 0x426c4 - 0x3c2b6 - 10`. The last redirected block deliberately writes the four-byte callback and six documented collateral bytes. Its final four zero bytes are also the message CRC32; the generator solves the unconstrained four-byte prefix at offset 760 so that the CRC is genuinely zero. This avoids pretending that a truncated or checksum-invalid packet is a complete message.

The exact `.049` resident includes these instructions:

```text
00056008  9260       ld.w  r3, (r2, 0)       ; counter at 0x56100
0005600a  2300       addi  r3, 1
0005600c  b260       st.w  r3, (r2, 0)
00056016  9260       ld.w  r3, (r2, 0)       ; tick at 0x426d0
00056018  4b27       lsri  r1, r3, 7
0005601a  e4212001   andi  r1, r1, 1
0005601e  ea201410   movih r0, 0x1410        ; GPIO base 0x14100000
00056026  c40c282c   bclri r12, r12, 0
0005602a  c42c282c   bclri r12, r12, 1
00056032  c40c284c   bseti r12, r12, 0       ; one LED
00056038  c42c284c   bseti r12, r12, 1       ; the other LED
0005603c  dd802000   st.w  r12, (r0, 0)
00056040  783c       rts
```

`build/release/packet-analysis/<firmware-and-hash>/installer.asm` and `resident.asm` contain the complete disassemblies, including every address-loading instruction. `decoded.txt` lists every captured CSBK, header, DBSN, CRC9, ten data bytes, ASCII interpretation, and modeled write destination. `payloads/groan/<firmware-and-hash>/plan.json` records the exact ten redirected bytes, collateral tail, CRC fixup, and all payload hashes. These are generated from the release bytes, not hand-entered approximations:

```sh
python3 tools/export_packet_details.py
```

### Why complete reception matters

The sender queue, modem dispatcher, accepted DATA_HEADER, block-handler callback, counter change, and executed payload are different observations. The physical `.049` Groan ring records every original-format block and the resulting idle-hook installation. The packaged sender is `open25-classic-promiscuwu-moan-6373a41ac014`; its application SHA-256 is `3f88a08ca684a1d1d4fe6d7283f77c807f38b6379b525406a17da27064dcb0fb`. Each physical receipt identifies the exact sender used for that observation.

The ordinary Moan pass uses 87 confirmed blocks twice; its extra blocks retain a following copy when reception shifts the overwrite. The ordinary Groan pass uses 83 blocks. A skipped first-try block moves later sequential writes ten bytes earlier. The appended selective-retry pass repairs that weakness by placing each prefix block at its DBSN-derived destination before overwriting the counter and committing the five-byte hook. Its headers reset the accumulated counter before re-staging. Reset the receiving radio before a clean independent trial.

The physical `.040` receive-ring trace identifies the important variation: DBSN 0 and 1 are absent from the dispatcher trace, the subsequent first-try blocks append sequentially, and DBSN 84 faults with counter `0x5577555f`. The exception PC is `0x0002b342`, the saved return address is `0x0302568e`, and the attempted ten-byte destination is `0x557b1829 = 0x0003c2ca + 0x5577555f`. The scheduler is stopped and the fault record has a valid CRC. An exact-counter oracle would incorrectly reject this execution. The hardware harness instead verifies the current-boot fault, frozen scheduler, stock `memcpy` exception, reassembler return address, copy length, and computed destination. The trace proves which blocks reached the dispatcher; it does not by itself identify the RF or modem cause of the missing blocks. The stock first-try copy precedes CRC9 validation. `tools/build_stock_debug_receiver.py --rx-ring` adds a bounded read-only dispatch recorder; `tools/read_rx_trace.py` exports its raw bytes, decoded headers/DBSNs, callback admission, before/after counters, and non-returning copy. The `.040` trace and monitor identity are preserved in `build/release/hardware-proof/040-receive-ring/`.

```sh
python3 tools/read_rx_trace.py --port /dev/cu.usbserial-2120 \
  --derived build/release/hardware-proof/040-receive-ring \
  --out build/040-observation/rx-trace.json
```

`build/release/hardware-proof/delivery-diagnostics/` preserves those bounded incomplete observations, the headerless comparison, and the successful fault records. The main physical matrix contains only success conditions actually met. Run `tools/export_hardware_diagnostics.py --matrix <campaign-directory>` to regenerate the comparison and bounded backtraces. The trace's `copies` field counts block callbacks that change the counter; it is a progress proxy, not a breakpoint on every `memcpy` instruction.

For a future stock image, resolve the code and data addresses first, then build its own monitor. `build_stock_debug_receiver.py` finds and verifies the real dispatcher, header, block, unchecked-copy, OS tick, and loader sites before patching any calls. Its manifest records original/replacement instruction bytes and hashes. The monitor keeps a type/status histogram, last raw header and record, before/after counters, full registers, and CRC-protected fault/stack records. DBG2 owns the UART while inspecting; use its paced transport after an idle-hook payload. The software reset and loader commands are tested before any derived image is flashed. An unmatched firmware scan is a stop condition, not permission to borrow `.049` offsets.

```sh
python3 tools/scan_stock_firmware.py candidate.bin --out build/candidate-profile
python3 tools/build_stock_debug_receiver.py \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --out build/candidate-debug
python3 tools/test_stock_debug_receiver.py \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --derived build/candidate-debug
python3 tools/test_debug_receiver_crash.py --derived build/candidate-debug \
  --records build/release/qemu-proof/menu-modes/moan/sender-records.bin
python3 tools/test_debug_receiver_groan.py --derived build/candidate-debug \
  --records build/release/qemu-proof/menu-modes/groan/sender-records.bin
```

### Stock address reference

These values come from the hash-bound profiles distributed with the passing stock-image tests. The buffer-to-counter distance is `0x32a` in every listed image. Moan's overflowing contents are common across versions; Groan embeds the selected stage, idle hook, tick, and memcpy addresses. The resident allocation remains `0x56000`, with its observation counter at `0x56100`. The scanner checks the image's BSS end and RAM limit before accepting that placement.

Reassembly addresses (hex):

| Firmware | Buffer | Counter | Block handler | Unchecked copy |
| --- | --- | --- | --- | --- |
| `DM32.00.01.034` | `00041496` | `000417c0` | `0302509c` | `03025128` |
| `DM32.00.01.037` | `000416b6` | `000419e0` | `030252a0` | `0302532c` |
| `DM32.00.01.046` | `000416a6` | `000419d0` | `030254a8` | `03025534` |
| `DM32.00.01.048` | `0003c2b6` | `0003c5e0` | `03025514` | `030255a0` |
| `DM32.01.01.032` | `0003c02e` | `0003c358` | `03024fd8` | `03025064` |
| `DM32.01.01.037` | `0003c2ca` | `0003c5f4` | `030252a0` | `0302532c` |
| `DM32.01.01.039` | `0003c2ca` | `0003c5f4` | `030255e8` | `03025674` |
| `DM32.01.01.040` | `0003c2ca` | `0003c5f4` | `030255f0` | `0302567c` |
| `DM32.01.01.046` | `0003c2ba` | `0003c5e4` | `030254c0` | `0302554c` |
| `DM32.01.01.047` | `0003c2b6` | `0003c5e0` | `030254f8` | `03025584` |
| `DM32.01.01.049` | `0003c2b6` | `0003c5e0` | `0302542c` | `030254b8` |
| `DM32.01.02.046` | `0003c2ba` | `0003c5e4` | `030254a0` | `0302552c` |
| `DM32.01.L01.048` | `0003c2b2` | `0003c5dc` | `03024480` | `0302450c` |
| `DM32.NRF.01.049` | `0003c2d2` | `0003c5fc` | `03025480` | `0302550c` |
| `DM32.NRF.02.049` | `0003c2d2` | `0003c5fc` | `030254c4` | `03025550` |
| `DM32.NRFB.01.050` | `0003c306` | `0003c630` | `03025664` | `030256f0` |

Execution-hook addresses (hex):

| Firmware | Stage | Idle callback | OS tick | memcpy |
| --- | --- | --- | --- | --- |
| `DM32.00.01.034` | `000414a8` | `00047864` | `00047870` | `0002f970` |
| `DM32.00.01.037` | `000416c8` | `00047ab8` | `00047ac4` | `0002f970` |
| `DM32.00.01.046` | `000416b8` | `00047aac` | `00047ab8` | `0002f970` |
| `DM32.00.01.048` | `0003c2c8` | `000426c4` | `000426d0` | `0002b338` |
| `DM32.01.01.032` | `0003c040` | `000423fc` | `00042408` | `0002b338` |
| `DM32.01.01.037` | `0003c2dc` | `000426cc` | `000426d8` | `0002b338` |
| `DM32.01.01.039` | `0003c2dc` | `000426cc` | `000426d8` | `0002b338` |
| `DM32.01.01.040` | `0003c2dc` | `000426cc` | `000426d8` | `0002b338` |
| `DM32.01.01.046` | `0003c2cc` | `000426c0` | `000426cc` | `0002b338` |
| `DM32.01.01.047` | `0003c2c8` | `000426c4` | `000426d0` | `0002b338` |
| `DM32.01.01.049` | `0003c2c8` | `000426c4` | `000426d0` | `0002b338` |
| `DM32.01.02.046` | `0003c2cc` | `000426c0` | `000426cc` | `0002b338` |
| `DM32.01.L01.048` | `0003c2c4` | `000426c0` | `000426cc` | `0002b338` |
| `DM32.NRF.01.049` | `0003c2e4` | `000426e8` | `000426f4` | `0002b338` |
| `DM32.NRF.02.049` | `0003c2e4` | `000426e8` | `000426f4` | `0002b338` |
| `DM32.NRFB.01.050` | `0003c318` | `000426e4` | `000426f0` | `0002b338` |

Every full SHA-256, startup mapping, matching rationale, and additional symbol is in `build/release/standalone/profiles/`. The tables above are a reading aid; the generator consumes the full profile and checks the original stock-file hash.

<!-- promiscuwu-details:end -->

## Serial control

```sh
python3 tools/promisc_client.py --port /dev/cu.usbserial-1120 info
python3 tools/promisc_client.py --port /dev/cu.usbserial-1120 status
python3 tools/promisc_client.py --port /dev/cu.usbserial-1120 send moan \
  --station 123 --talkgroup 9 --frequency 145525000 \
  --cc 1 --timeslot 1 --allow-rf
python3 tools/promisc_client.py --port /dev/cu.usbserial-1120 log
python3 tools/promisc_client.py --port /dev/cu.usbserial-1120 reboot
```

Use `send uwu` for five group clips or `send uwu-moan` for the combined sequence. All eight modes use the same queued actions as the front panel. Unlock Groan on the front panel before requesting its serial send. The bench client permits only 144.125 and 145.525 MHz and applies the firmware's native TX-frequency limit.

## Rebuild from the included sources

No separate research checkout or project-source download is required. `build/release/standalone/` holds pinned RadioFoundry and FreeRTOS Git bundles, the complete DM32 QEMU source archive, GCC/binutils/newlib source archives, stock `.049` firmware fixtures, and SHA-256 hashes. Host prerequisites are a C/C++ build environment, Git, Make, Python 3, pkg-config, Meson/Ninja, GLib, Pixman, and the compiler build libraries GMP/MPFR/MPC/ISL. Python tests use pyserial and Pillow; waveform rendering uses NumPy, SciPy and Matplotlib; packet generation uses bitarray; PDF generation uses ReportLab and markdown-it-py.

Prepare the firmware source from the included bundles:

```sh
python3 tools/prepare_upstream.py --out build/upstream-fixed
```

With an existing C-SKY GCC 14.2 toolchain, build directly. Otherwise the pinned upstream builder can consume the included GNU source archives without downloading them:

```sh
mkdir -p build/toolchain-src
cp build/release/standalone/binutils-2.43.1.tar.xz build/toolchain-src/
cp build/release/standalone/gcc-14.2.0.tar.xz build/toolchain-src/
cp build/release/standalone/newlib-4.5.0.20241231.tar.gz build/toolchain-src/
PREFIX="$PWD/build/toolchain" SRC="$PWD/build/toolchain-src" GV=14.2.0 \
  bash build/upstream-fixed/tools/build-csky-toolchain.sh
python3 tools/build_promisc.py --source build/upstream-fixed \
  --cross "$PWD/build/toolchain/bin/csky-elf-" \
  --out build/rebuilt --stack-check --verify-rebuild
```

The build verifies `sources.lock.json`, packages license notices, records the compiler and source/image hashes, and optionally verifies a forced rebuild is byte-identical. To create a vendor-loader image from the rebuilt application:

```sh
python3 build/upstream-fixed/tools/hrc7000_codec.py --board dm32 \
  --stock build/release/standalone/fixtures/DM32.01.01.049.bin \
  --image build/rebuilt/baofeng-promiscuwu-moan-application.bin \
  --output build/rebuilt/promiscuwu-codec.bin
python3 build/upstream-fixed/tools/serial_loader.py --model dm32 \
  build/rebuilt/promiscuwu-codec.bin --wrap build/rebuilt/promiscuwu-vendor.bin
```

## Build and run the two-radio emulator

`tools/qemu-dm32-complete.patch` is the standalone DM32/C-SKY patch against the base QEMU commit recorded in `standalone/SHA256.json`. `tools/qemu-promiscuwu.patch` contains the sender-specific corrections for EPSR exception restoration and modem slot-clock startup. `tools/qemu-promiscuwu-voice.patch` models the HRC7000-generated Reed-Solomon parity on stock voice link control and keeps voice indices out of the decoded data-frame stream. `tools/qemu-promiscuwu-audio.patch` adds the microphone sample clock, voice-TX completion, and JSONL capture of actual native modem commands. `tools/qemu-promiscuwu-voice-link.patch` carries native voice and actual link control between two guests; `tools/qemu-promiscuwu-flash-id.patch` models the SPI NOR unique-ID command needed by normal serial control. `tools/qemu-promiscuwu-dmo-sync.patch` carries the transmitted sync family and models direct-mode reacquisition: an MS-sync call has no absolute timeslot number. The included QEMU source archive already contains these changes; do not apply the patches twice. The setup script verifies the archived files and configures the bundled source with downloads disabled.

```sh
python3 tools/prepare_standalone.py --build-qemu
python3 tools/make_qemu_sender.py --source build/upstream-fixed \
  --stock build/release/standalone/fixtures/DM32.01.01.049.bin \
  --emulator-stock build/release/standalone/fixtures/QEMU_ONLY_stock-049.bin \
  --application build/release/baofeng-promiscuwu-moan-application.bin \
  --out build/QEMU_ONLY_promiscuwu.bin
python3 tools/test_moan_header_first_pair.py --source build/upstream-fixed \
  --sender build/QEMU_ONLY_promiscuwu.bin --out build/heard-proof
python3 tools/test_moan_header_first_pair.py --source build/upstream-fixed \
  --sender build/QEMU_ONLY_promiscuwu.bin --manual --out build/manual-proof
python3 tools/test_moan_header_first_pair.py --source build/upstream-fixed \
  --sender build/QEMU_ONLY_promiscuwu.bin --auto --out build/auto-proof
```

For a stock `.bin` and a PromiscUwU `.bin`, the single-run launcher prepares both images and drives the stock receiver's actual GPIO PTT. The sender then learns the station from that call and sends moan through its normal heard-radio menu. `--uwu` accepts the application, codec-bearing application, vendor-loader file, or full emulator image. These four forms produce the same emulator sender for this release.

```sh
python3 tools/run_radio_pair.py --source build/upstream-fixed \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --uwu build/release/baofeng-promiscuwu-moan-dm32-049.bin \
  --out build/stock-049-ptt-proof
python3 tools/test_stock_matrix.py --source build/upstream-fixed \
  --sender build/QEMU_ONLY_promiscuwu.bin \
  --out build/stock-matrix
```

The matrix uses every bundled stock image and its SHA-256-bound address profile. An unfamiliar stock image is scanned against the included instruction signatures; an ambiguous match is an error. The emulator models a normal battery ADC level, DMR slot timing, the receive interrupt, and the modem-generated voice link-control parity. The stock wrapper records the narrowly matched ALPU authentication compatibility change needed to start each image without that physical chip. The stock frame reassembler and corruption path remain unchanged. Each run saves the emitted stock PTT records, actual sender records, complete read-only CPU-register snapshots, image hashes, and compatibility-byte receipt.

Files beginning `QEMU_ONLY_` are full emulator images or simulated external flash. They are never vendor update images. The tests boot two CPUs, use the sender's real menu and modem queue, bridge decoded DMR2 records over local UDP, and let unchanged stock `.049` execute its own receive handler. The debugger stops, resumes, and reads the receiver; it does not install the payload or write reassembly memory. The harness holds the receiver at its normal boot screen until delivery starts because this decoded-burst model does not emulate RF wake-up from long-idle power saving.

Each successful result contains the actual sender records, their hash, the receiver counter, PC, and two scheduler-tick readings. The complete Moan batch contains 447 records. On an intact first-pass `.049` reception, its stock fault path produces counter `0x5555775f`, PC `0x0300c080`, and an unchanged tick. The receiver fault, copy destination, and scheduler observations determine success when block admission differs. `--direct` exercises the serial command instead of menu selection. The matrix uses data-only moan. With `DM32_PCM_CLOCK=1`, the modeled microphone DMA clocks the sender's real stored PCM through the native codec. `--mode uwu`, `uwu-moan`, `groan`, and `uwu-groan` exercise the other menu choices. The combined tests require voice bursts both before and after the data. Groan requires the selected stock idle hook to point at `0x56000`, an advancing resident counter and scheduler tick, and observations of both LED GPIO states.

The focused host regression checks all 87 block sequence numbers and CRC9 values, the complete CRC32, destination/source selection, voice-to-data transition, and repeat ownership:

```sh
make -C build/upstream-fixed/tests/host radioCoreTest
MOAN_TEST_ONLY=1 MOAN_DST=123 \
  MOAN_CAPTURE="$PWD/build/moan-modem-records.bin" \
  build/upstream-fixed/tests/host/radioCoreTest
MOAN_TEST_ONLY=1 MOAN_DST=9996543 \
  build/upstream-fixed/tests/host/radioCoreTest
python3 tools/test_moan_stock.py --records build/moan-modem-records.bin \
  --drop-dbsn 0 --out build/lost-first-block-proof
```

Physical `.049` tests confirm that data-only and combined radio-to-radio moan freeze the UI. Read-only receiver traces record the overwritten counter, stopped scheduler, and fault; the operator confirmed the frozen UI. `build/release/hardware-proof/` holds those hardware results, and `build/release/qemu-proof/` holds successful emulator captures. QEMU proves the decoded-modem path; hardware establishes RF reception.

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

<!-- promiscuwu-waveforms:start -->
<!-- promiscuwu-qr:start -->
## QR Code: put the repository artwork on the receiver

Select **QR Code** or **UwU + QR Code**, choose the receiver's exact stock firmware, and unlock with the Groan address password. The payload renders the repository's actual [RepoQRCode.png](RepoQRCode.png), including its pink/purple modules and center character. It does not substitute a newly generated black-and-white QR. The source and resized artifact both independently decode to the repository URL; [the decoder receipt](proofs/qr-art-source.json) binds their hashes. The source image is scaled to 216 by 216 LCD pixels and quantized to eight colors represented by an RGB565 palette. QR Code sends eight data-loading messages, one gated CPS-marker installation, and one activation message. UwU + QR Code adds the normal group-voice cue before and after the whole batch. Each complete message has an ordinary pass and a selective-retry repair. Allow roughly five minutes for a clean transmission. Reboot removes the RAM-only payload.

![QR send settings on the release sender](images/sender-qr-send-settings.png)

![Actual repository artwork rendered by stock .049 UI routines in QEMU](images/receiver-qr-stock-049.png)

The palette and pixels occupy 23,360 bytes. A deterministic LZSS stream reduces this to 4,963 bytes. The four header copies all precede the first data block. This re-arms the stock receiver between consecutive data calls without appending any duplicate data. Each 390-record pair carries at most 640 compressed bytes through the same reassembler overflow; its returning installer clears the receive counter and two packet-active bytes for the next message. The CPS marker keeps the ordinary stock response until a complete draw and its decoded hash match. The final 730-byte stage installs a 584-byte resident. It verifies the compressed data, streams decompression through a 4 KiB window at `0x57000`, verifies the resulting image hash, and draws runs through the stock `fill_rect` routine. This layout leaves the supplied DBG2 monitor's state intact. Its native UI callback refreshes periodically without a generated QR or a framebuffer supplied by the debugger.

```text
For each of 10 messages:
ordinary: 32 CSBK + 64 warmup + 4 identical headers + 83 blocks
repair:   32 CSBK + 4 F=0 headers + 81 positioned blocks
          + 4 headers + 81 positioned blocks + 4 counter blocks
          + proprietary SAP=1 header (five-byte hook write)
                               send sequence = message index % 8
  ordinary copies -> stage @ 0x0003c2c8
  DBSN 81 -> counter @ 0x0003c5e0 = 0x00006404
  increment by ten -> next destination 0x000426c4
  DBSN 82 -> idle hook = 0x0003c2c8
                         |
       loads 0..7 ------+-> copy <=640 bytes to 0x18005000+offset
                         |   clear hook and RX state; return
       CPS preparation --+-> install gated CPS callback @ 0x56800
                         |   normal response until draw + hash succeed
       activation -------+-> copy resident to 0x00056000
                             install ELF-derived poll entry
                                      |
                           natural idle / stock UI callback
                                      |
                           LZSS -> 4 KiB window @ 0x00057000
                           verify FNV -> stock LCD rectangle runs
```

The `.049` addresses above are illustrative; every image has its own hash-bound profile. `payloads/qr-code/<stock-version-and-hash>/manifest.json` records the complete ordered transfer and drawing addresses. Each message directory contains its exact plan, machine code, DMR message, and confirmed records. The archive's `build/release/packet-analysis/qr-code/` contains full DMR decodes, write destinations, loader/activation/resident disassembly, and artwork annotations. The common compressed stream and expected LCD image are included beside the profiles.

```sh
python3 tools/build_qr_profiles.py
python3 tools/test_qr_records.py
python3 tools/test_qr_pair.py --source build/upstream-fixed \
  --sender build/release/QEMU_ONLY_promiscuwu.bin \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --ptt --mode qr-code --out build/my-qr-proof
```

For the authorized conducted bench, select the target firmware and unlock the feature on the sender, then use its ordinary serial interface:

```sh
python3 tools/promisc_client.py --source build/upstream-fixed \
  --port /dev/cu.usbserial-1120 send qr-code \
  --station 123 --talkgroup 1 --frequency 145525000 \
  --cc 1 --timeslot 1 --allow-rf
```

The command queues one finite artwork batch. Use `uwu-qr-code` for its voice/data/voice counterpart. If still locked, the sender displays the cancellable address prompt before transmitting.

Use `--mode uwu-qr-code` for the combined choice. `test_qr_matrix.py` runs both choices against all bundled stock images. It verifies every transmitted message, the completion-gated `06 55 77 55 21 55 77 55` CPS response, the decompressed image hash, and all 46,656 artwork pixels in the receiving firmware's actual LCD GRAM. Those matrix rows are simulator results at the modeled modem boundary. The separate [physical `.049` receipt](proofs/qr-art-dm32-049-result.json) records an actual radio-to-radio transfer into the matching recoverable DBG2 derivative: all 4,963 staged bytes match, the decoded image hash matches, the resident completed verified draws, and ordinary CPS returned the completion flag. Receiver observation was read-only. A separate [pristine stock `.049` receipt](proofs/qr-art-pristine-049-result.json) records a normal stock reset, the finite QR batch, and the ordinary CPS completion response. That flag is gated on a completed draw and matching decoded image hash; the exact pixel comparison remains the emulator and DBG2 observation described above. The complete physical receipts are included under `build/release/hardware-proof/qr-art-049/` and `build/release/hardware-proof/qr-art-pristine-049/`. The automated helper `tools/test_qr_hardware.py` reproduces the finite trial and queries CPS last. The conducted test used H power, source ID 7035107, destination 123, CC 1, slot 1, and 145.525 MHz; those are recorded test settings, not universal requirements.

| Receiving stock firmware | QR Code | UwU + QR Code |
|---|---|---|
| `DM32.01.01.049` | PASS | Complete wire capture; screen activation not reproduced |

The current archive-built emulator captured every expected QR record, but did not complete the draw in the rows marked above. These are incomplete simulator screen proofs, not passes. The separate pristine `.049` hardware completion flag and read-only DBG2 artwork proof establish the physical QR-only baseline. Investigating the modeled receive-admission timing and confirming the combined voice/QR screen result remain follow-up work.

The 2 receipts include stock, sender, emulator and harness hashes, transmitted records, CPU state, LCD hashes, and screenshots. The receipts preserve the observed result without treating a complete transmit capture as proof of a completed draw.
<!-- promiscuwu-qr:end -->

## Waveforms and spectrograms

These are reproducible **48 kHz stereo I/Q WAV reconstructions** of the commands captured from the running sender's native modem. Left is I; right is Q. They are not microphone audio or independent over-the-air SDR recordings. The capture includes real native-codec AMBE voice bursts, link control, color code, timeslot, transmit frequency, and timestamps. The renderer supplies the modem's BPTC/Golay/embedded-LC coding and C4FM shaping, and decodes each generated data burst back to its captured twelve bytes as a check. `uwu-speaker-reference.wav` separately contains the five original audible PCM clips.

| Menu payload | Duration | Modem commands | I/Q WAV |
| --- | ---: | ---: | --- |
| uwu | 6.58 s | 106 | `build/release/waveforms/uwu.wav` |
| uwu-moan | 40.23 s | 491 | `build/release/waveforms/uwu-moan.wav` |
| moan | 29.17 s | 447 | `build/release/waveforms/moan.wav` |
| groan | 25.50 s | 387 | `build/release/waveforms/groan.wav` |
| uwu-groan | 37.32 s | 443 | `build/release/waveforms/uwu-groan.wav` |
| cps-uwu | 25.51 s | 387 | `build/release/waveforms/cps-uwu.wav` |
| cps-uwu-moan | 25.51 s | 387 | `build/release/waveforms/cps-uwu-moan.wav` |
| cps-uwu-groan | 25.51 s | 387 | `build/release/waveforms/cps-uwu-groan.wav` |
| qr-code | 273.50 s | 3900 | `build/release/waveforms/qr-code.wav` |
| uwu-qr-code | 284.94 s | 3950 | `build/release/waveforms/uwu-qr-code.wav` |

![uwu modem waveform](images/waveforms/uwu.png)

![uwu-moan modem waveform](images/waveforms/uwu-moan.png)

![moan modem waveform](images/waveforms/moan.png)

![groan modem waveform](images/waveforms/groan.png)

![uwu-groan modem waveform](images/waveforms/uwu-groan.png)

![cps-uwu modem waveform](images/waveforms/cps-uwu.png)

![cps-uwu-moan modem waveform](images/waveforms/cps-uwu-moan.png)

![cps-uwu-groan modem waveform](images/waveforms/cps-uwu-groan.png)

![qr-code modem waveform](images/waveforms/qr-code.png)

![uwu-qr-code modem waveform](images/waveforms/uwu-qr-code.png)

The embedded spectrograms live in the repository-visible `images/waveforms/` directory. Every corresponding WAV, source capture, and decoded packet listing is included in the standalone archive under `build/release/`; these larger generated files are intentionally outside the normal Git source tree. `python3 tools/verify_document_media.py` checks the visual links and the duplicate spectrogram hashes.

The sender preserves the established first pass: Moan uses two 120-record messages; Groan and each CPS choice use one 180-record message. It then sends a bounded 207-record selective-retry repair, making the totals 447 and 387. QR uses ten pairs of 183 ordinary records plus 207 repair records, with a two-second quiet interval. The repair stages bytes by DBSN, repeats the 81 safe prefix blocks, repeats the counter block four times, then commits five redirected bytes through a proprietary SAP=1 header. Compare the complete record count, header placement, CRCs, payload bytes, and receiver result; duration alone is not a pass condition.

The waveform directory also contains a distinct `groan-DM32.<version>.wav` and `.png` for each validated release firmware selection. The CPS UwU profile has matching version-specific WAVs and PNGs. Their framing is fixed; their machine-code addresses, data bytes, and checksums differ. `manifest.json` records source-capture hashes, output hashes, command counts and exact durations. The complete modem JSONL captures are included beside the passing QEMU results.

Regenerate a waveform from any saved capture:

```sh
python3 tools/render_payload_waveforms.py --source build/upstream-fixed \
  --out build/my-waveforms \
  --capture moan=build/release/qemu-proof/menu-modes/moan/sender-bursts.jsonl
```

<!-- promiscuwu-waveforms:end -->

<!-- promiscuwu-stock-provenance:start -->
## Obtain and verify pristine stock firmware

The release pins sixteen distinct stock binaries. `firmware/stock-provenance.json` records their complete MD5, SHA-1 and SHA-256 digests, exact historical download URLs, and any byte-for-byte vendor archive matches. The accompanying `MD5SUMS`, `SHA1SUMS`, and `SHA256SUMS` files are ordinary checksum lists. SHA-256 is the primary integrity check; MD5 and SHA-1 are included for comparison with older distributions.

A fresh audit of Baofeng’s public S3 listing on 2026-12-13 found two DM32 firmware ZIP files. Their extracted `.bin` files match our `.01.01.046` and `.01.L01.048` images exactly. The other fourteen images match pinned historical mirror downloads. That establishes reproducibility against those named sources; it does not turn a mirror into a vendor signature. Archive hashes and extracted-image hashes are recorded separately, and multipart S3 ETags are not treated as MD5 checksums.

```sh
# Fetch every known image, audit the current vendor bucket, and verify all hashes.
python3 tools/fetch_stock_images.py --refresh-vendor --download-all
# Independently download into an empty directory and verify again.
python3 tools/fetch_stock_images.py --download-all \
  --stock-dir build/fresh-stock --report build/fresh-stock-audit.json
# Verify the bundled stock files without downloading anything.
(cd build/release/standalone/stock-images && \
  shasum -a 256 -c ../../../../firmware/SHA256SUMS)
python3 tools/fetch_stock_images.py
```

The audit receipts are `build/release/stock-provenance-audit.json` and `stock-redownload-audit.json`. The truncated `.00.01.048` analysis image is not flashed directly: the runner verifies the matching complete stock dump, checks every shared prefix byte, and extracts its unchanged application range. That full dump and extraction receive their own hash receipt. The fetcher downloads ZIP members into memory, selects an exact known hash, and writes only the matching firmware file. Newly published but unrecognized images are reported; they are never silently assigned another version’s payload offsets.

| Stock version | SHA-256 prefix | Provenance |
| --- | --- | --- |
| `DM32.00.01.034` | `0a5ac843a930` | Pinned historical mirror |
| `DM32.00.01.037` | `c3d8c5b1e26a` | Pinned historical mirror |
| `DM32.00.01.046` | `f8484c13c994` | Pinned historical mirror |
| `DM32.00.01.048` | `c7c46f9f131f` | Pinned historical mirror |
| `DM32.01.01.032` | `5ee2cb549792` | Pinned historical mirror |
| `DM32.01.01.037` | `249bcd25a021` | Pinned historical mirror |
| `DM32.01.01.039` | `101dd348b11b` | Pinned historical mirror |
| `DM32.01.01.040` | `016962d82b92` | Pinned historical mirror |
| `DM32.01.01.046` | `ab21bc8dedb2` | Baofeng S3 exact match |
| `DM32.01.01.047` | `7c045763c5b9` | Pinned historical mirror |
| `DM32.01.01.049` | `03107b6f600e` | Pinned historical mirror |
| `DM32.01.02.046` | `1930cbe7c8ae` | Pinned historical mirror |
| `DM32.01.L01.048` | `fda860febfcf` | Baofeng S3 exact match |
| `DM32.NRF.01.049` | `aff6b4dc09dc` | Pinned historical mirror |
| `DM32.NRF.02.049` | `a8a5fc80e711` | Pinned historical mirror |
| `DM32.NRFB.01.050` | `6e7b9b9379b8` | Pinned historical mirror |

## Guided tests against an unmodified radio

`tools/test_stock_radios.py` checks each stock hash and the matching saved Moan/Groan QEMU receipts before doing anything else. With no action flags it is an offline audit. `--qemu` reruns both two-radio emulator tests. `--hardware` drives the real PromiscUwU sender over Digirig; `--flash` also programs the exact unmodified vendor file into the receiving radio. A stock receiver has no software recovery hook, so the script asks you to enter its physical update mode and to power-cycle between payloads. It records your observation as an **operator observation**, not as a debugger-verified fault.

```sh
# Verify every stock image and its saved emulator proof.
python3 tools/test_stock_radios.py --fetch
# Reproduce the two-radio emulator tests for one version.
python3 tools/test_stock_radios.py --versions DM32.01.01.040 \
  --source build/upstream-fixed --qemu --out build/recheck-040
# Flash pristine stock, then run the prompted physical Moan and Groan tests.
python3 tools/test_stock_radios.py --versions DM32.01.01.040 \
  --source build/upstream-fixed --hardware --flash \
  --sender-port /dev/cu.usbserial-1120 \
  --receiver-port /dev/cu.usbserial-2120 \
  --frequency 145525000 --station 123 --talkgroup 9 --cc 1 --timeslot 1
```

Use `--versions all` to walk the complete catalog, moving to a compatible receiver when the firmware family changes. Before each flash, type the exact version after checking that hardware compatibility. Before each transmission, type `send`. After Moan, press Menu or an arrow and report whether the UI remains frozen. After Groan, report whether red and green alternate continuously. The runner selects the matching Groan address profile automatically, keeps the finite transmission on bench channel 7 or 8, saves the sender identity and command log, and records `yes`, `no`, or `uncertain` in its JSON matrix. A queued transmission alone never counts as success.

<!-- promiscuwu-stock-provenance:end -->

## Physical stock-image regression harness

`build/release/debug-receivers/` contains a hash-bound, recoverable receiver image for each of the sixteen stock versions. Its small DBG2 monitor records registers, faults, the scheduler tick, accepted data headers, block callbacks, and reassembly-copy progress. The original receive handlers remain in place. The monitor exposes observation, reset, and a checked transition to the radio's own update loader; arbitrary memory-write and function-call commands are removed. Each image is gated on QEMU boot, register-read, running-tick, software-reset, loader-entry, post-overflow fault-capture tests, and a live Groan test with both LED states. The dedicated monitor owns UART by default; `QUIET` explicitly hands it back to stock CPS. Its receive counters live in reserved CPU RAM at `0x50c00`. The QEMU reset check accelerates the modeled watchdog clock because the emulator follows the datasheet’s read-only interpretation of the low timeout register.

All sixteen derived monitors pass these checks; the complete receipts are in `build/release/debug-receivers/qemu-payload-matrix.json`. The physical harness identifies the monitor by its build ID before each test, flashes only an image with a passing QEMU receipt, sends the moan and version-selected Groan batches, and saves before/after registers, CRC-checked fault records, and LED GPIO samples. It only permits the two configured bench frequencies. A moan pass requires the expected corrupted counter and a stopped scheduler. A Groan pass requires the installed idle callback, advancing scheduler and LED counters, and both LED states. An incomplete reception is recorded as unproven.

```sh
python3 tools/build_stock_debug_receiver.py \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --out build/my-debug-receiver
python3 tools/test_stock_debug_receiver.py \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --derived build/my-debug-receiver
python3 tools/test_hardware_stock_matrix.py \
  --source build/upstream-fixed \
  --sender-port /dev/cu.usbserial-1120 \
  --receiver-port /dev/cu.usbserial-2120 \
  --frequency 145525000 --allow-rf
```

The receiver must already run one of these monitors, or be flashed into it through the normal vendor update procedure first. The sender must run the packaged PromiscUwU image. Keep the receiver on the chosen digital bench channel. `--only DM32.01.01.049` limits the campaign to that version. The output is under `build/release/hardware-proof/stock-matrix/`; the emulator results remain a separate matrix.

<!-- promiscuwu-cps-uwu:start -->
## CPS UwU: a stock-readable execution marker

Choose **CPS UwU**, **CPS UwU + moan**, or **CPS UwU + groan**. The firmware selector must match the receiving stock image exactly. The combined Groan choice uses the same cancellable address-password gate as Groan LED. CPS UwU is private confirmed DMR data addressed to the selected station; it is not an audio clip. It installs a RAM callback through the real reassembly overflow. A subsequent ordinary CPS `PSEARCH` returns eight bytes: `06 55 77 55 21 55 77 55`, or ACK + `UwU!UwU`. Reboot removes the marker.

```sh
python3 tools/promisc_client.py --source build/upstream-fixed \
  --port /dev/cu.usbserial-1120 send cps-uwu --station 123 --talkgroup 1 \
  --frequency 145525000 --cc 1 --timeslot 1 --allow-rf
# Wait for the finite data call to finish, then query the target.
python3 tools/cps_uwu_client.py query --port /dev/cu.usbserial-2120 --expect uwu
```

Query last: stock CPS can enter programming mode and reboot on session timeout. For a fresh trial, `python3 tools/cps_uwu_client.py reset --port /dev/cu.usbserial-2120` sends the documented info-loop exit `FF FF FF FF 0C`, completes the `PROGRAM` / `02` / `06` handshake, sends the no-write exit, and waits for the radio to restart. The automatic hardware helpers stop before RF transmission if that handshake does not complete. A positive reply proves the RF installer executed and the version-specific callback address was correct. It does not substitute for Groan's independent GPIO observations. CPS UwU + moan installs the marker before freezing the scheduler; that frozen radio may no longer service CPS, so use CPS-only when the serial reply itself is the required observation.

The `.049` path is:

```text
32 addressed CSBK -> 64 warmups -> DATA_HEADER (send sequence 7, 83 blocks)
    DBSN 0..80: 810 bytes copied from RXBUF into 0x3c2b6 onward
                installer staged at 0x3c2c8
    DBSN 81:    04 64 00 00 ... -> count @ 0x3c5e0 = 0x6404
                stock copy adds 10 -> 0x640e
    DBSN 82:    c8 c2 03 00 ... -> 0x3c2b6 + 0x640e = 0x426c4
                idle callback now points to the staged installer
    idle task:  clear temporary hook; copy resident to 0x56800
                replace CPS TX callback @ 0x18000a88 with 0x56800
    PSEARCH:    wrapper matches ACK + DP570UV, substitutes ACK + UwU!UwU
                tail-jumps to stock CPS transmit @ 0x0302b72c
```

The resident occupies `0x56800..0x5690b`, separate from Groan's `0x56000` LED resident. Its reply counter is at `0x56908`. Every other version comes from its hash-verified profile, including the NRF-family CPS slot at `0x18000a90`. The installer also resets the accumulated byte count and the four-byte receive-active state at `dmr.rx_state + 12`. CPS UwU + moan uses its own 180-record first pass plus the 207-record repair: after installing the marker, its executable installer sets the counter to `0x5555775f` and calls the stock `memcpy(buffer + counter, stage, 10)`, producing the documented CPU fault. This is an explicit terminal action by code already executing through the overflow. CPS UwU + groan uses a separate 180-record first pass plus repair whose installer also copies the unchanged LED resident to `0x56000`, clears its counter, and installs the idle hook. Each compound result comes from one genuine reassembly overflow; neither depends on a second receive session. The original standalone Moan and Groan first passes are preserved; their bounded repair is documented below.

Generate all sixteen packet plans, exact machine-code bytes, and the sender table with `python3 tools/build_cps_uwu_profiles.py`. Run `tools/test_cps_uwu_pair.py` for one stock image or `tools/test_cps_uwu_matrix.py` for the complete corpus. The standalone archive includes the captured records, decoded headers/DBSN/CRC9/CRC32 fields, per-version C-SKY disassembly, and reconstructed I/Q WAVs. `tools/test_cps_uwu_hardware.py` performs one finite bench send and accepts only the exact ordinary CPS reply; optional DBG2 observations are read-only.

| Stock firmware | CPS UwU | CPS UwU + moan | CPS UwU + groan |
|---|---|---|---|
| `DM32.01.01.049` | PASS | PASS | PASS |

These are two-radio QEMU results through the unchanged stock reassembler and real stock CPS UART. Physical results are identified separately.
<!-- promiscuwu-cps-uwu:end -->

## Troubleshooting

If a heard station is absent, check frequency, DMR mode, color code, timeslot, receive level, and that scan is running. If voice works but moan does not, check the **station ID**, rather than using the group talkgroup as the data destination. Give the receiving radio a clean boot before comparing runs. Groan needs the complete 83-block message; if reception is incomplete, reset the target before retrying. A held envelope/SENDING indication is not proof of reception; use the receiver UI or read-only trace. If serial opening keys the transmitter, close that client and use the bundled RTS-low client. If a freshly flashed radio stays black, power-cycle it normally and release the update buttons.

To regenerate the boot art or this guide:

```sh
python3 tools/encode_boot_logo.py
python3 tools/render_operator_guide.py MOAN.md PromiscUwU-Guide.pdf
```

<!-- promiscuwu-regression:start -->
## Fresh five-mode stock regression

Every row starts two fresh emulator processes. The stock image performs a normal GPIO PTT voice call. The sender learns its actual modem traffic, then the heard-list menu sends the selected payload. Auto moan is unlocked before PTT and must respond without a host-injected announcement. The receiver runs its unchanged reassembler; debugger access only observes the result.

| Stock firmware | Moan | Groan | UwU + Moan | UwU + Groan | Auto moan |
|---|---|---|---|---|---|
| DM32.00.01.034 | PASS | PASS | PASS | PASS | PASS |
| DM32.00.01.037 | PASS | PASS | PASS | PASS | PASS |
| DM32.00.01.046 | PASS | PASS | PASS | PASS | PASS |
| DM32.00.01.048 | PASS | PASS | PASS | PASS | PASS |
| DM32.01.01.032 | PASS | PASS | PASS | PASS | PASS |
| DM32.01.01.037 | PASS | PASS | PASS | PASS | PASS |
| DM32.01.01.039 | PASS | PASS | PASS | PASS | PASS |
| DM32.01.01.040 | PASS | PASS | PASS | PASS | PASS |
| DM32.01.01.046 | PASS | PASS | PASS | PASS | PASS |
| DM32.01.01.047 | PASS | PASS | PASS | PASS | PASS |
| DM32.01.01.049 | PASS | PASS | PASS | PASS | PASS |
| DM32.01.02.046 | PASS | PASS | PASS | PASS | PASS |
| DM32.01.L01.048 | PASS | PASS | PASS | PASS | PASS |
| DM32.NRF.01.049 | PASS | PASS | PASS | PASS | PASS |
| DM32.NRF.02.049 | PASS | PASS | PASS | PASS | PASS |
| DM32.NRFB.01.050 | PASS | PASS | PASS | PASS | PASS |

The 80 receipts bind the stock SHA-256, sender SHA-256, emulator SHA-256, packet records, register snapshots, and result. The sender image is `8b2000f4c9d3de144702066dd81e940b11a85d181981064fc4b931ae44aaa1d7`; QEMU is `d270e6f8d16b017f99e51c6abca8ecae6e741bb361f8ea00dc26b44e4fbbcbdb`; the pair harness is `828f79f37ace968b538291b36b5deaf334c4a2ed2d7d0fba3bbf04faa3dbbec5`. These are simulator results. Physical observations remain separately identified by firmware and image hash.

The Groan firmware selector is stored by its full version name in PromiscUwU codeplug key `0x7f01`; a reboot retains it. Auto moan remains locked and OFF after reboot. The bench-control regression also exercises the normal source-ID editor, both gates, the `.040` selector, and firmware-requested reboot.

A heard call carries its own frequency, color code, and slot. A frequency-only retune ends the old call even when the next channel has the same DMR settings. This prevents the scan UI from attaching the next channel's frequency to an older station ID. The call-engine regression explicitly checks a 145.525 → 144.125 MHz retune and preservation of the earlier call's metadata.
<!-- promiscuwu-regression:end -->


## Reproduce the current release matrix

After preparing the bundled source and building QEMU with the commands above, audit the shipped receipts or run a fresh five-mode matrix. The full-flash sender below is emulator-only; flash the separately named vendor image to hardware.

```sh
python3 tools/verify_qemu_regression.py build/release/qemu-proof/release-regression/matrix.json
python3 tools/test_release_regression.py --source build/upstream-fixed \
  --sender build/release/QEMU_ONLY_promiscuwu.bin \
  --out build/my-release-regression --jobs 4
python3 tools/verify_qemu_regression.py build/my-release-regression/matrix.json
```

## Final operator-driven hardware burndown

### Automated UwU audio spot-check

The release sender is physically confirmed to deliver **five UwU clips** to an ordinary `DM32.01.01.049` receiver derived from stock SHA-256 `03107b6f600e7fa95105af8324cff349c0f17fe30db249c14d11e79baa8da97a`. The bench run uses 145.525 MHz, CC 1, slot 1, TG 1, and a source ID different from the target. Its passive DBG2 trace observes the stock AMBE decoder after the genuine RF receive path. It captures 7.68 seconds from 768 decoder calls; the target remains in the same boot, its scheduler advances, and its fault counter does not change. The automated source-audio comparison finds five matches above 0.86 correlation. The exact sender, stock, and derived-receiver hashes, received link control, register observations, WAV hash, and individual checks are in `build/release/hardware-proof/uwu-audio-049/result.json`.

[Actual received audio](audio/uwu-received-dm32-049.wav)

![Five UwU clips decoded by the physical .049 target](images/uwu-received-dm32-049.png)

The receiver image adds a bounded observation after the three normal `.049` decoder call sites. It averages each four PCM samples and stores 2 kHz µ-law in `0x54000..0x57e7f`, then returns the original decoder result. The eight-second buffer fits the real RAM limit at `0x58000`. DBG2 reads it only after the call; it never writes an RX result or executes the payload. This recording proves the target decoded the sound. An operator's loudspeaker observation remains part of the pristine-stock burndown. The QEMU receive model delivers voice records but does not yet drive this stock decoder path, so its packet-level pass is not presented as an audio recording.

The archive contains the ready-built, recoverable receiver under `build/release/hardware-proof/uwu-audio-049/receiver/`. Rebuild and validate it with:

```sh
python3 tools/build_stock_debug_receiver.py \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --out build/my-audio-receiver --voice-pcm
python3 tools/test_stock_debug_receiver.py \
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \
  --derived build/my-audio-receiver
```

After flashing that receiver with the included serial loader and putting it on the stated channel, the following command resets both radios, identifies their builds, disables transmission outside the bench frequency, sends one ordinary group UwU request, and reads the target's recorded audio. Replace the two port values with the devices printed by `tools/final_radio_burndown.py --ports`.

```sh
python3 tools/test_uwu_audio_hardware.py \
  --sender-port "$BURNDOWN_SENDER" --receiver-port "$BURNDOWN_TARGET" \
  --source build/upstream-fixed --derived build/my-audio-receiver \
  --direct --talkgroup 1 --out build/my-uwu-audio --allow-rf
python3 tools/analyze_uwu_audio.py build/my-uwu-audio
```

The analysis uses NumPy and Pillow. It checks the five source matches, group destination, source ID, frequency, sender status, unchanged target boot/fault counters, running scheduler, and capture bounds. The normal serial send action supplies the observed target settings directly; this particular spot-check does not claim to validate physical PTT acquisition or the heard-list workflow.

### Walking pristine stock versions

Run this campaign in your own Terminal; prompts wait indefinitely. Before opening either radio, it asks which firmware family to use and where the backward walk should begin. **Standard** hides NRF/NRFB and defaults to ordinary `DM32.01.01.049`; **mainline** keeps only `DM32.01.01.*`; **all** includes every branch. `--family` and `--start-at` supply those choices explicitly. `--hide-nrf` is an alias for `--family standard`; `--include-nrf` selects all variants. `--list` prints the selected order, while `--versions` restricts it to exact names. Names and SHA-256 hashes remain distinct across branches; an emulator result does not establish that a different regional image is compatible with a particular physical radio.

At each flash prompt, `no` means not ready yet; `incompatible` records an exclusion and advances without flashing or claiming a pass. Exclusions remain in force on `--resume`; add `--retry-incompatible` to reconsider them. To re-establish a physical baseline on ordinary `.049` while preserving an existing audit, use `--resume --family mainline --start-at DM32.01.01.049`.

```sh
python3 tools/final_radio_burndown.py --list
python3 tools/final_radio_burndown.py --ports
read -r -p "Sender Digirig device: " BURNDOWN_SENDER
read -r -p "Target Digirig device: " BURNDOWN_TARGET
python3 tools/final_radio_burndown.py \
  --sender-port "$BURNDOWN_SENDER" \
  --receiver-port "$BURNDOWN_TARGET" \
  --frequency 145525000 --station 123 --cc 1 --timeslot 1 --allow-rf
```

The script prepares the included source bundle, verifies all selected stock hashes and their five-mode QEMU receipts, identifies the sender, and offers a gated sender update if its build differs from the release. It then asks you to put the target into vendor update mode, flashes the exact verified stock bytes, and requires the version shown on the target's About screen. Enter the full name, such as `DM32.01.01.049`, or the displayed suffix `01.01.049`.

Each version runs **UwU → Moan → Groan**. Before the UwU send, the script records whether you are listening through the Digirig USB audio input or the built-in speaker. The radio-side Digirig plug can divert the built-in speaker; remove that plug for a speaker check, then reconnect it when the next case asks for CPS/PTT access. Before every case, the script resets the sender, tries the target's PROGRAM recovery request, and asks you to confirm a responsive target on the stated channel. It keys the target for eight seconds, verifies the learned frequency/ID/color/slot, selects the exact Groan firmware profile when needed, displays the learned voice talkgroup, and waits for your approval to send one finite batch. Confirm the target accepts that group and its speaker volume is audible before the UwU test. Answer **yes** or **no** after hearing five UwU clips, checking that Moan freezes the menus, or watching Groan alternate red and green continuously. A failed answer is recorded immediately. You must explicitly choose `retry` or `continue` before the campaign can proceed. PROGRAM after Moan is a potentially resetting liveness probe; the operator's observation is recorded first.

`build/final-radio-burndown/audit.jsonl` is an append-only, fsynced event log. `matrix.json` in the same directory is atomically refreshed after every event, including each raw answer. Per-version folders hold flash logs, screenshots, sender timelines, and individual results. Completed passes and explicitly accepted failures survive restart. `stop`, Ctrl-C, or a closed terminal pauses the campaign; rerun the same command with **`--resume`**. A changed USB device name requires a new role confirmation. Do not delete the audit directory to retry a failed case.

```sh
python3 tools/final_radio_burndown.py --status
tail -f build/final-radio-burndown/audit.jsonl
```

The older `walk_stock_radios.py` remains available for the five-mode campaign including both combined payloads and Auto moan. The final three-mode burndown above is the operator-facing release checklist. Physical results are kept separate from simulator receipts and are never inferred from a sender's transmitting icon.
