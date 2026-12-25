# A 68k host for programs that make OPL2 writes themselves

`tools/opl/m68k/opldec.s` and `tools/opl/m68k/oplhost.s` let an assembly
program - a game's own AdLib music driver - play through the practical DSP
kernel without the C++ MIDI pipeline. First user: the F030Comanche port
(`OPL2=1` 68060 build), whose MS3 driver hands its OPL2 register writes to
`opl_host_write`.

## The pieces

- **`opldec.s`** is `OplPractical::Decoder` (`opl-practical.h`) for an OPL2:
  nine channels, eighteen operators, register bank 0. Same register image,
  same dirty marks, same derived words in the same order, same shadow
  suppression; `opl_dec_begin` is `OplMidi::Pipeline::begin`'s fresh-machine
  reset and `opl_dec_take` is `takePeriod`. The increment's 64-bit product is
  done in two 32-bit halves with the same floor, since the 68060 has no 64-bit
  multiply.
- **`oplhost.s`** boots the kernel (`oplrt_image.i`), uploads an image made by
  `tools/opl/opl-upload-image` (the blocks `OplMidi::uploadTables` sends: the
  upload half of `OPLDATA.BIN`), routes the DSP to the DAC at 49.17 kHz, and
  serves the stream's refills from a periodic interrupt as a state machine -
  REFILL, READY, payload, acknowledgement, one step a call, never waiting on
  the DSP. Each payload carries the decoder's events of the next period and,
  through `opl_host_pcm_hook`, 192 host samples (signed 8-bit, sent as
  `sample << 14`), which the kernel expands and adds to the FM mix.
- Writes are stamped in the period the next refill carries, at its start plus
  the time `opl_host_clock` has counted since the last refill (5 ms steps at
  a 200 Hz Timer C), never past its last frame and never into a period
  already sent.

## Verification

`tools/opl/opldec-gate.py` runs register streams through `opldec-ref.cpp`
(the C++ Decoder as the Pipeline drives it) and through `opldec.s` in a TOS
program under Hatari, and compares every period's wire words and the overflow
flag byte for byte. Development run, 2026-10-15, F030Arcade's Hatari 2.6.1-devel
(2026-09-22 build), EmuTOS: 10 generated streams (every OPL2 register class,
rhythm section included, up to 20,000 writes) and 22 register streams of a
game's music (F030Comanche's captures, not in this repository) - **32 of 32
identical on the 68030 and on the 68060.**

`oplhost.s` was run inside the game on Hatari's emulated DSP: kernel booted
and uploaded, 2,041 periods served in 40 s of attract, no protocol error, no
late period (the kernel's own counter), and a recording of the output plays
the music and the mixed PCM. Not audited against the kernel's checksum for
these payloads, not auditioned by the author, not run on a Falcon.

**Kernel load on a fast CPU, 2026-12-25.** `opl_host_boot` sent the stage-two
image with `Dsp_BlkUnpacked`, which tests the port before its first word only.
On F030Arcade's Hatari 2.6.1-devel (2026-12-23 build, DSP at 32 MHz whatever the
CPU clock) the load lost words on the 68060: at 32 MHz the DSP ran into illegal
instructions, at 16 MHz the loader still waited for 463 words and the game hung,
at 8 MHz the load went through. Builds before F030Arcade's 2026-12-17 Hatari pin
ran the DSP at twice its speed at a 32 MHz CPU clock and hid it.
`opl_host_boot` now tests the port before every word. F030Comanche's 68060
image then reaches its attract flight at 8, 16 and 32 MHz, at 32 MHz with the
same two compared pictures as on the 2026-11-09 build; its hardware-test build
(32 MHz) reports 589 periods, no protocol error, no late period. Not run above
32 MHz, not run on a Falcon or a CT60.

**Port to the v0.2.3 kernel, 2026-12-25.** v0.2.3 reordered the operator
record, renumbered the envelope states and gave the envelope words 14 fraction
bits; `opldec.s` now writes that layout. `oplhost.s` needed no change: the
stream protocol is the same and the upload image carries its own block count.
The layout constants in `opldec.s` have to match `opl-practical.h` of the same
checkout, and so do `oplrt_image.i` and the upload image: a decoder and a kernel
from different versions do not play together. `opldec-gate.py` finds a decoder
that is out of step - before the port its first stream failed on both CPUs.

Run on F030Arcade's Hatari 2.6.1-devel (2026-12-23 build), EmuTOS: 14 generated
streams of up to 20,000 writes and one stream recorded from F030Comanche's
attract mode (4,609 writes, 82.6 s, not in this repository) are identical to the
C++ decoder on the 68030 and on the 68060. F030Comanche's 68060 image at 32 MHz
shows the same two compared attract pictures as with the previous kernel; its
hardware-test build reports 589 periods, no protocol error, no late period.
45 s of recorded output against the previous kernel: the same RMS level
(-20.2 dBFS), band levels correlated at 0.98. Not auditioned, not run on a
Falcon or a CT60.

## Limits

- OPL2 only (bank 0, nine channels); `opl_dec_write` ignores bank 1.
- The PCM level (`sample << 14`, half the kernel's PCM range) is a choice, not
  a measured balance against the FM.
- The refill runs with interrupts masked for its payload (as `oplplay.s`
  does); a dense period's payload is a few hundred host-port words.
