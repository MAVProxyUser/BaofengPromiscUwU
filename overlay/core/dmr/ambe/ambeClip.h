// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Open25-DM32 Authors
/*
 * ambeVoiceTxClip: send a stored PCM clip as DMR voice in place of the mic.
 *
 * A third mic-substitution source alongside ambeVoiceSetTestSignal (a tone) and ambeVoiceTxTone (a beep sequence),
 * but independent of CONFIG_SIG_TONES. The PCM is 8 kHz, 16-bit, mono (AUDIO_BLOCK_SAMPLES per 20 ms block) and is
 * streamed one block at a time into the vocoder's encoder by the audio callback, exactly where mic audio would go.
 * On real hardware the HR_C7000 vocoder encodes it; the existing voice TX path (ambeVoiceSource -> the call stack)
 * carries the frames on air.
 *
 * Usage: start a voice transmission (PTT / the DMR call path) and call ambeVoiceTxClip(pcm, samples, final). The clip
 * plays from the next 20 ms block. With final=true the mic stays muted after the clip until the over ends (a clean
 * tail). Poll ambeVoiceTxClipBusy() to decide when to drop PTT. The caller owns the PCM buffer; it must stay valid
 * until the clip is no longer busy (a const in flash, e.g. uwu_pcm.h, satisfies this trivially).
 *
 * Threading: arm from the radio/call task; the audio callback consumes it. Single request handed over by a sequence
 * counter, like ambeVoiceTxTone.
 */
#ifndef RFOUNDRY_AMBE_CLIP_H
#define RFOUNDRY_AMBE_CLIP_H

#include <stdint.h>
#include <stdbool.h>

// Arm a PCM clip to be sent in place of the mic. pcm: 8 kHz / 16-bit / mono samples; samples: their count (any
// length; a partial final block is zero-padded). final: mute the mic after the clip until the over ends. pcm==NULL
// or samples==0 cancels a pending/running clip. Radio/call task.
void ambeVoiceTxClip(const int16_t *pcm, uint32_t samples, bool final);

// Cancel a pending or running clip (equivalent to ambeVoiceTxClip(NULL, 0, false)).
void ambeVoiceTxClipCancel(void);

// True while a clip is armed, streaming, or still queued to air in the current transmission. Best-effort (atomic
// reads); call from any task to gate PTT release.
bool ambeVoiceTxClipBusy(void);

#endif
