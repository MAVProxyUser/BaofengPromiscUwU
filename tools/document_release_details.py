#!/usr/bin/env python3
"""Refresh the source-derived packet, audio, and per-version address appendix."""
import json,re
from pathlib import Path
R=Path(__file__).resolve().parents[1]
A='<!-- promiscuwu-details:start -->';B='<!-- promiscuwu-details:end -->'
text=r'''## What actually crosses the boundary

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

The captured five-clip run contains @VOICE_COMMANDS@ native modem commands, including @VOICE_BURSTS@ voice bursts. Its example LC is `@VOICE_LC@`: group call, talkgroup @VOICE_DEST@, source ID `@VOICE_SOURCE@`. The first 27-byte voice payload is `@VOICE_PAYLOAD@`. Those three nine-byte fields are encoded speech, not ASCII. All commands, timestamps, LC bytes, and AMBE frames are printed in `build/release/packet-analysis/uwu-decoded.txt`; the original JSONL is beside the passing menu test.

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

The sender queue, modem dispatcher, accepted DATA_HEADER, block-handler callback, counter change, and executed payload are different observations. The physical `.049` Groan ring records every original-format block and the resulting idle-hook installation. The packaged sender is `@RELEASE_VERSION@`; its application SHA-256 is `@APPLICATION_SHA256@`. Each physical receipt identifies the exact sender used for that observation.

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

'''
profiles=[json.loads(p.read_text()) for p in sorted((R/'build/release/standalone/profiles').glob('*.json'))]
def table(title,columns):
 global text
 text+=title+'\n\n| Firmware | '+' | '.join(label for label,_ in columns)+' |\n| --- | '+' | '.join('---' for _ in columns)+' |\n'
 for p in profiles:text+='| `'+p['version']+'` | '+' | '.join('`%08x`'%p['symbols'][key]['address'] for _,key in columns)+' |\n'
 text+='\n'
table('Reassembly addresses (hex):',[('Buffer','dmr.buffer'),('Counter','dmr.counter'),('Block handler','dmr.block'),('Unchecked copy','dmr.unchecked_copy')])
table('Execution-hook addresses (hex):',[('Stage','dmr.stage'),('Idle callback','os.idle_hook'),('OS tick','os.tick'),('memcpy','os.memcpy')])
text+='Every full SHA-256, startup mapping, matching rationale, and additional symbol is in `build/release/standalone/profiles/`. The tables above are a reading aid; the generator consumes the full profile and checks the original stock-file hash.\n'
capture=[json.loads(line) for line in (R/'build/release/qemu-proof/menu-modes/uwu/sender-bursts.jsonl').read_text().splitlines() if line.strip()]
voices=[row for row in capture if row['send_type']&8];first=voices[0];lc=bytes.fromhex(first['lc']);payload=bytes.fromhex(first['payload'])
for key,value in {'VOICE_COMMANDS':len(capture),'VOICE_BURSTS':len(voices),'VOICE_LC':lc.hex(' '),'VOICE_DEST':int.from_bytes(lc[3:6],'big'),'VOICE_SOURCE':hex(int.from_bytes(lc[6:9],'big')),'VOICE_PAYLOAD':' '.join(payload[i:i+9].hex() for i in range(0,27,9))}.items():text=text.replace('@'+key+'@',str(value))
release=json.loads((R/'build/release/manifest.json').read_text())
text=text.replace('@RELEASE_VERSION@',release['version']).replace('@APPLICATION_SHA256@',release['application_sha256'])
section=A+'\n'+text+'\n'+B
p=R/'MOAN.md';s=p.read_text()
if A in s:
 head,tail=s.split(A,1);_,tail=tail.split(B,1);s=head+section+tail
else:s=s.replace('## Serial control',section+'\n\n## Serial control')
passwords=json.loads((R/'build/release/payload-passwords.json').read_text())
for symbol in ('radio_moan_request','radio_groan_request'):
 value=passwords[symbol]
 pattern=r'(\| `'+symbol+r'` \| )`0x[0-9a-fA-F]+` \| \*\*`[0-9]+`\*\*'
 s,count=re.subn(pattern,lambda m:m.group(1)+'`'+value['hex']+'` | **`'+str(value['decimal'])+'`**',s)
 assert count==1,(symbol,count)
moan=passwords['radio_moan_request']['decimal']-0x0300c000
groan=passwords['radio_groan_request']['decimal']-0x0300c000
s,count=re.subn(r'In this release the two entry offsets are `0x[0-9a-f]+` and `0x[0-9a-f]+`',f'In this release the two entry offsets are `{moan:#x}` and `{groan:#x}`',s)
assert count==1
s,count=re.subn(r'print\("moan", b\[0x[0-9a-f]+:0x[0-9a-f]+\]\.hex\(\)\); print\("groan", b\[0x[0-9a-f]+:0x[0-9a-f]+\]\.hex\(\)\)',f'print("moan", b[{moan:#x}:{moan+16:#x}].hex()); print("groan", b[{groan:#x}:{groan+16:#x}].hex())',s)
assert count==1
p.write_text(s)
print('Published source-derived release details and exact-build passwords')
