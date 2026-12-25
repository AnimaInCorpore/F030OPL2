# Speed and quality

Whole-stream frame costs include SSI interrupts, output writes, diagnostics
and bursts of register events. Quality checks must account for aliasing when
considering a lower sample rate.

Contents, in the order the work was done, with where it stands:

- the output loop and rhythm-noise optimizations, and the noise stage's operand
  ring (done, bit exact);
- where the remaining cost is, with a ranked list of further work (items 1 and 3 done; 2, 4 and 5 open);
- the render-ahead ring, which banks the idle time quiet periods leave (done,
  off by default, on when F030MID plays a file);
- the removal of the reset-event burst at start (done).
- the serial carrier stage at eight cycles a frame (done, bit exact).
- the carrier loaders, the render cursors and the channel boundary's constants (done, bit exact).
- the 68030 building a file's periods ahead, and its decoder's per-write cost (done, output identical).
- fast decays at their level, with a shorter boundary pass (done, changes the sound; in v0.2.3).

The figures below are retained historical F030OPL2 measurements from the
initial validation and 2026-10-05 optimization work, not fresh runs of the current checkout.
They use the calibrated Hatari model, not hardware. DSP bench cases compare
individual frames against the practical host reference; stream and MIDI runs
compare aggregate checksums and counters.

## Implemented output-loop optimization

The nine-channel output loop previously wrote the same limited accumulator to
the stereo ring twice, copied it to X1, then separately added X1 twice to the
checksum. It now captures the limited sample in X1 once and pairs each checksum
add with its ring write using DSP parallel moves. Both PCM and silent-PCM paths
save two instructions per frame (about 98,340 instruction dispatches per second).
No oscillator, gain, envelope or sample values change. The DSP program shrank
from 2,078 to 2,069 words after both optimizations.

Under the calibrated Hatari, the one-second nine-channel stress stream's
minimum slack rose from 0.112 ms to 0.214 ms; the emitted checksum was unchanged
at 16,639,700. This is one measured workload, not a general speedup percentage.
The margin remains thin and needs physical-hardware validation.

## Quality features preserved and verified

The kernel retains these quality features:
sample-stamped parameter events split the fixed control blocks; the rhythm
noise advances by the chip's 36 slot clocks using lookup jumps, including exact
catch-up after silent spans. Unit checks cover noise state, every render split,
waveform-select enable, pitch, attack, feedback routing and reset behavior.

Keep the 49.17 kHz codec rate and 32-frame envelope/LFO cadence. This avoids the
extra aliasing of 32.78 kHz while retaining the established real-time kernel.
Saw/pulse polyBLEP corrects discontinuous saw/pulse edges; OPL's modulated sine
path requires its own quality analysis, so it is not transplanted here.

Further quality work should compare the practical kernel against the exact
OPL reference before and after changing envelope cadence, native-rate rendering
or resampling. These are future improvements, not claims about this implementation.

## Rhythm loop optimization

The 36-clock noise jump now pairs a table read with an XOR and runs inline in
the hardware loop. Removing the single-use JSR/RTS and loop-tail NOP follows
the practice of keeping common work straight-line in internal program RAM.
On the one-second rhythm stress stream, late periods dropped from two to one,
with the same checksum (11,209,448).

## Noise stage operand ring

Constants can load in the parallel-move slot of an ALU instruction instead
of spending an instruction (two cycles for a long immediate) on them.
`stage_drum_noise` still spent twelve of its 33 cycles per frame on six
`move #>constant` loads. Its five operands (>> 6, the two-bit mask, the drum
table address, >> 8, >> 16) now sit in a modulo-5 ring in Y internal at `$0070`,
written once at start; `y:(r3)+,y0` rides on the ALU instructions and y1 holds
the byte mask. The row store rides on an `AND`. The loop is 20 cycles per frame.
The dead operand set-up in `mode_drums` went too.

Measured under the calibrated Hatari (frame cycles are the bench gate's, one
second windows; the stream results are `make rhythm-gate` and `stream-gate`):

| case | before | after |
| --- | ---: | ---: |
| bench rhythm, cycles/frame | 263.87 | 254.41 |
| bench phase, cycles/frame | 265.46 | 258.51 |
| bench stress, timing, paths | 286.87, 295.46, 231.64 | unchanged |
| rhythm period 51 (all drums, bass FM, six FM channels), cycles/frame | 317.2 | 306.3 |
| rhythm stream, late periods (64) | 1 | 0 |
| stress stream, late periods / min slack | 0 / 0.214 ms | 0 / 0.214 ms |

Every bench case stays word exact against the practical host reference, and the
stream checksums were unchanged (historical stress window: 10,510,080).
Checksums from different fixtures or stream durations are not comparable. The layered 18-channel
bench is exact and its stream still counts 93 late periods; that
configuration remains experimental. The rhythm worst case is still at 94% of
the 326-cycle budget, so its margin is thin, and nothing has run on hardware.

The cause of the old rhythm miss was found with the new profiling aids, not
guessed: `rt-stream-gate.py --profile` profiles a whole stream including the SSI
interrupts and tracking, and `profile-labels.py` charges the profile to every
label. A period-by-period profile showed the late period was a steady
97% load once the bass drum and tom joined six feedback channels and the other
drums, not an event burst.

## Where the remaining cost is

Per frame, with nine feedback-FM channels (stress, 287 cycles): the two
per-frame stages 184 (the modulator loop is 11 cycles, the serial carrier 9; an
indexed sine read costs two), the block boundary pass about 42, the channel
render loop and operator loaders about 30, SSI and transport about 15. The
boundary pass costs about 74 cycles per operator, dominated by the three-cycle
conditional bit tests. Candidates, not yet done: precomputed per-channel
descriptors to replace the five pointer counters of `render_channels`, carrier
pointers by address arithmetic in `load_carrier*`, and skipping steady
operators in music without tremolo or vibrato.

## Further optimization work (2026-10-05)

(Items 1 and 3 of the ranking below have since been implemented; their
sections follow the list.)

Real music exposed a limit the synthetic gates did not: Falcon 3's `C.MID`
played with one late period and `F.MID` with four, though the aggregate output
checksums matched the reference. A period-by-period profile (a one-shot Hatari DSP
profile of period N, taken with `:<count>` breakpoints on `rp_go` and
`rp_counted`) showed the cause. The late period, 1535 of 2304, cost 336
cycles per frame against its neighbours' 285-300 and the 326-cycle budget.
Only about 7 of the extra 51 cycles were synthesis; about 36 were
`track_halves` and `wait_rx`, the DSP standing in the host-port receive of the
next period's 59-140 events, word by word at the 68030's pace, in the middle
of the render. Receiving the parked refill in the boundary wait avoids this
cost during rendering; the kernel previously received it between every block.

**Applied.** `render_period` no longer calls `early_receive` between blocks;
the refill is taken in the waits after the render, where the DSP has nothing
else to do. Measured under the calibrated Hatari, DSP checksums unchanged:

| song | late periods before | after | tightest slack after |
| --- | ---: | ---: | ---: |
| Falcon 3 `C.MID`, 34 s | 1 | 0 | 20 frames |
| Falcon 3 `F.MID`, 56 s | 4 | 0 | 10 frames |
| stress and rhythm streams, bench, `song.mid`, live input | 0 | 0 | unchanged |

The margin in the densest periods is still a fraction of a millisecond.
`--starve` reports 61 late periods against an expected 62.7 with this change
and without it, so that check's tolerance, not the change, is the issue.

**Ranked work (completed items marked).**

1. *Render-ahead ring at block granularity*: **done, see
   below.**
2. *Cycle-stamped events with a horizon, pushed continuously*. Removes the per-period READY handshake and cuts live-MIDI
   latency from about two periods (31 ms) to a few blocks, since an event no
   longer waits for its period to be assembled.
3. *No reset burst at start*: **done, see the end of this file.**
4. *Steady-state envelope handlers*.
   An operator in sustain without tremolo or vibrato need not rerun the
   boundary pass: it would cut the pass's 42 cycles per frame in music, not in
   the stress case.
5. *Parallel-move constants in the remaining hot code*, as done for the noise
   stage: the five stride counters of `render_channels` and the carrier
   pointers of `load_carrier*`, about 5-6 cycles per frame.
6. *Not worth it here:* a Timer-A producer queue (this host does a few
   hundred cycles of work per period) and saw/pulse polyBLEP (AGENTS.md).

## Render-ahead ring

The stream rendered a half of the SSI ring only once the transmitter had left
it, so a period had exactly one period of time and idle time could not be
banked: a period that cost more was late however quiet the ones before it were.
The render-ahead mode renders whenever the ring has room. With a host-set flag
(`X:$0096`, `OplPractical::SC_RENDER_AHEAD`) it waits at block granularity: before each 32-frame block `slot_wait` returns once the
transmitter has played that block's 64 ring words (immediately in the half the
transmitter is not in, once it is past the slot in the half it is in), and until
then the DSP does the host's work and watches the transmitter. The period is
still the unit of the events and the lateness count; a half is judged late by
a `caught_a`/`caught_b` flag the transmitter-tracking code sets when the
transmitter enters it stale (with render-ahead the transmitter may sit in the
half all along, so its being there says nothing). The slack the kernel reports
is now the ring words before the transmitter reaches the half just rendered,
without the old clamp, so it runs up to two periods.

The render-ahead change produced a 2,148-word DSP program (2,069 after the
initial output-loop work); the internal-program
limit and the check that keeps the kernel clear of the OPL3 Y tables still hold.

Off by default for the stream gates and for live MIDI, on by default when
F030MID plays a file (`-a`, `-n`, `AHEAD.FLG`, `NOAHEAD.FLG`). It costs
latency: the host runs further ahead of the audio (up to about three periods,
47 ms, instead of two), which a file does not mind and a keyboard does.

Measured under the calibrated Hatari, with every DSP checksum equal to the host
reference's and no late period:

| song | tightest slack, off | tightest slack, render-ahead |
| --- | ---: | ---: |
| Falcon 3 `C.MID`, 34 s | 24 frames (0.5 ms) | 428 frames (8.7 ms) |
| Falcon 3 `F.MID`, 56 s | 35 frames (0.7 ms) | 261 frames (5.3 ms) |
| `song.mid`, Falcon 3 `A`, `B`, `D`, `E`, Ultima 4 `Castles`, `Combat` | | 191-538 frames (3.9-10.9 ms) |

The opening of `song.mid`, whose reset burst was its tightest period (58
frames), now leaves 191. The stress and rhythm streams pass with the flag
(`rt-stream-gate.py --render-ahead`; their minimum slack is set by the opening
and does not show the benefit). The stall check, whose expectation drops by one
period in this mode (the transmitter plays the extra banked period before any
replay), counts 59 of 60.7 against 61 of 62.7 without it: the same 1.7-period
shortfall as before this change, which remains unexplained.

## No reset burst at start

The uploaded tables already hold the chip's reset state, yet the decoder's
reset sent 397 events in a song's first period, which was its tightest. For a
freshly loaded DSP (`Pipeline::begin`'s default) only the nine channel output
routing words are sent: the upload leaves them at zero, where the reset state
is "the mix", and zero would mute the channel. Everything else the reset sends
equals what the upload holds. A440's first period now carries 52 events, not
397, `song.mid`'s busiest period 177, not 497, and the host reference's
checksums are unchanged (16,233,456 and 6,797,716). On the DSP every checksum
still equals the host's (`a440`, `song`, Falcon 3 `C`, `F`, Ultima 4
`Combat`, live input), and with render-ahead the tightest slack rose by about
35 frames on each song: `C.MID` 428 to 463, `F.MID` 261 to 296, `song.mid`
191 to 225, `Combat` 538 to 573.

## Serial carrier stage (2026-10-11)

A dense song showed the limit again. Smoke on the Water (24 tracks) keeps all
nine voices in feedback FM for long stretches, and the new voice stealing,
which lets more of its notes sound at once, raised its late periods with
render-ahead from 11 to 20 of 21,365 (344 to 531 without). A whole-song DSP
profile (`midi-gate.py --profile`, read with `profile-labels.py`) charged
`stage_mod_fb` 78.5 and `stage_serial_mix` 63.0 cycles a frame on average, the
boundary pass about 56; most of the tracking and slot-wait labels are idle time
that render-ahead spends waiting.

`stage_serial_mix`, the carrier of every FM channel, was eight instructions and
nine cycles a frame. The index now rides to `n0` as a parallel move of the
phase advance; loading the mix word fills the one instruction `n0` needs before
it can address; and the product accumulates onto that word with `mac` instead
of a multiply and an add, which leaves the same 56-bit sum (the word in A1, A0
clear, plus the whole product). Seven instructions, eight cycles. The feedback
modulator's loop has no register free for the same move.

Measured under the calibrated Hatari, every bench case word exact against the
host reference and every stream and MIDI checksum unchanged:

| case | before | after |
| --- | ---: | ---: |
| bench stress, timing, paths, cycles/frame | 286.87, 295.46, 231.64 | 277.87, 286.46, 224.87 |
| bench phase, rhythm, cycles/frame | 258.51, 254.41 | 257.21, 249.23 |
| stress stream, late periods / min slack | 0 / 10 frames | 0 / 32 frames |
| rhythm stream, late periods | 0 | 0 |
| `song.mid` min slack, render-ahead / off; live input | 225 / 58; 226 | 240 / 79; 243 |
| Smoke on the Water late periods, render-ahead / off | 20 / 531 | 9 / 368 |

The "before" Smoke figures are with the new voice stealing; v0.2.1 had 11 and
344. Smoke is still late in both modes, so this is headroom, not a fix. The DSP
program shrank from 2,148 to 2,147 words. Nothing has run on hardware.

## Render bookkeeping (2026-10-11)

Three smaller savings outside the per-frame loops, measured the same way:

- **Carrier loaders.** After a modulator's loader and stage, `r1` already
  points at the carrier's render words and `r7` at the modulator's record, one
  stride before the carrier's. `load_next_carrier` and `load_next_carrier_x0`
  use them instead of computing both addresses again, in the four modes that
  run a modulator first. No stage moves `r1` or `r7`; `n7` is `op_boundary`'s,
  which loads it before each use.
- **Render cursors.** `render_channels` spent three `nop`s on address-register
  hazards and five load-add-store sequences on its cursors. The mode address
  now goes to `r2` so the loads fill the hazards; the channel and render
  cursors share one stride constant with parallel loads and stores; the
  history and gain cursors step by address-register increments.
- **Channel boundary.** Short immediates for the three address-register
  constants of `cb_store`/`cb_store_pair`, and the `n4` load moved ahead to
  retire a hazard `nop`.

| case | before | after |
| --- | ---: | ---: |
| bench stress, timing, paths, cycles/frame | 277.87, 286.46, 224.87 | 271.39, 279.03, 219.37 |
| bench phase, rhythm, cycles/frame | 257.21, 249.23 | 251.47, 243.76 |
| stress stream min slack; rhythm stream min slack | 32; 0 frames | 47; 7 frames |
| `song.mid` min slack, render-ahead / off; live input | 240 / 79; 243 | 253 / 95; 257 |
| Smoke on the Water late periods, render-ahead / off | 9 / 368 | 8 / 257 |

Every bench case word exact, every stream and MIDI checksum unchanged, no late
period in the stream, `midi-gate` and `midi-live-gate` runs. The DSP program
is 2,149 words. Without render-ahead Smoke now has fewer late periods than
v0.2.1 (344) with more notes sounding; with it, 6.5 cycles a frame removed one
of nine, so the rest do not look like steady load. Not run on hardware.

## The 68030 builds ahead (2026-10-12)

The late periods that DSP savings did not reach were the 68030's. With a
temporary DSP log of the period each late one was counted in, and the 200 Hz
clock around each period's assembly in F030MID, Smoke on the Water's late
periods were full-band hits: about 300 parameter events in one period (22
note-ons, nine voices re-patched at one frame) after quiet ones, which took
the 68030 up to 45 ms to build. A period plays 15.6 ms, and render-ahead
banks about two. A whole-song 68030 profile under Hatari showed the same
processor idle three quarters of the time, waiting in `submitSuper` for READY:
it built period p+1 only after handing over period p.

**Building ahead.** For a file under plain TOS, F030MID now sends the refill request at once,
builds further periods (up to 32, half a second, in a 16,384-event pool) while
it looks for READY between them, and waits only when the queue is full. The
kernel already allows the gap: after READY it polls for the payload's first
word between blocks and renders on. Every word sent is what it was, in the
same order; a stop is taken only between a payload and the next request, so
no request is left for the closing status command to answer. Live input is
unchanged, and so is FreeMiNT (below).

**The decoder's per-write cost.** `Decoder::slotIndex` searched the channel
table on every operator register write (about 4.5 iterations an average
call); it is a 36-entry table now. The dirty masks are built from 32-bit
shifts, `flush` walks two 32-bit halves only as far as their highest marked
bit, `takePeriod` filters and packs events in 32-bit arithmetic, the voice
allocator ranks by a class and a 32-bit key, and the engine keeps the next
tick's frame instead of recomputing it per message. The host output is
identical on every song measured (events and checksums), and
`practical-unit-test` checks the table and masks against their definitions.
These cut `Decoder::write` from about 890 to 720 cycles a call; most of the
gain is the queue.

Measured under the calibrated Hatari, every DSP checksum equal to the host's,
no event overflow; late periods, render-ahead on / off:

| song | after the new voice stealing | DSP savings above | now |
| --- | ---: | ---: | ---: |
| Smoke on the Water, 21,365 periods | 20 / 531 | 8 / 257 | 3 / 104 |
| Conga, 17,359 | 0 / 120 | | 0 / 0 |
| Smooth, 17,211 | 0 / 7 | | 0 / 0 |
| Chariots of Fire, 13,208 | 0 / 43 | | 0 / 1 |

v0.2.1 had 11 / 344, 6 / 203, 0 / 16 and 0 / 55. `song.mid` (253 / 95
frames least slack), live input (257) and the bench and stream gates are
unchanged. Smoke's three remaining late periods with render-ahead fall two
periods after a 189-event hit inside a stretch of all nine channels in
feedback FM: the DSP's limit, taking the payload at the 68030's pace while at
full load. Not run on hardware.

**Answering at once (found in release validation).** The queue as first
built made the vibrato worst case (nine held notes, wheel at 127) late three
times at its start, where it had none before. A kernel out of events answers
a waiting request with READY and then waits for the payload, and the 68030
looked for READY only between whole periods, most of whose work in that song
is the engine's 250 Hz ticks inside `takePeriod`. Now a request goes out only
with a period built to answer it, followed by a look of about a millisecond
for READY; READY is looked for again between MIDI messages and between the
engine's ticks, which a build runs a tick's span at a time before
`takePeriod` (the same writes at the same frames); and built periods go out
as long as READY keeps coming. Late periods, render-ahead on / off, every
DSP checksum equal:

| input | first queue | answering at once |
| --- | ---: | ---: |
| vibrato worst case, 1,408 periods | 3 / 0 | 0 / 0 (least slack 145 / 90 frames) |
| Smoke on the Water | 3 / 83 | 0 / 4 |
| Conga, Smooth, Chariots of Fire | 0 / 0, 0 / 0, 0 / 1 | 0 / 0 each |

With render-ahead every external song keeps at least 582 frames (11.8 ms)
of slack. `song.mid` (253 / 95) and live input (257) are unchanged.

**Not while the DSP fills its ring.** Started by another program (a test
that runs the player twice from one parent), the vibrato song still had three
or four late periods under EmuTOS, none without the queue: building ahead
held the first deliveries back while the DSP was filling its ring. The first
eight periods now go out one at a time, as before the queue; building ahead
starts after them. Twelve such runs under TOS 4.02 and EmuTOS had no late
period, and every song in both modes had none either: Smoke on the Water
0 / 0 (before 0 / 4), Conga, Smooth and Chariots of Fire 0 / 0, the vibrato
worst case 0 / 0, `song.mid` and live input unchanged.

**Not under FreeMiNT.** Building ahead returns to user mode between periods,
where MiNT gives a busy neighbour whole time slices: beside a busy loop the
demo had 332 late periods of 990 instead of 45, and 345 with the queue held to
one period (its exchange then split over three `Supexec`s). Under MiNT
(`Pdomain` answers) the player therefore runs the old loop: each period built,
then exchanged in one `Supexec`. FreeMiNT 1.19 `648983e1`, memory protection
off, the demo, render-ahead on, late periods:

| binary | alone | beside a busy loop | busy loop, SIGINT after 10 s |
| --- | ---: | ---: | ---: |
| before the queue (`a2df978`), three code layouts | 0 | 45, 43, 43 | 49, 50, 37 |
| with the queue, the old loop under MiNT | 0 | 50 | 57 |

The three layouts are the same source with only the version string changed:
Hatari repeats a run exactly, so layout is what moves these counts. The build
with the queue, 4 KB larger, sits a few periods above that spread from one
sample; it runs the same loop. Every run stopped cleanly with equal checksums.

## Fast decays at their level (2026-12-22)

A control block plays one level per operator, and that level was where the
block's envelope began. A falling envelope is below its start for the whole
block, so a decay came out too loud, the more so the faster it is: by 0.6 dB at
decay rate 9 and by 15 dB at rate 15, where the chip falls 24 dB within one
block. Drums and plucked notes use these rates.

**What changed.**

- A falling envelope plays its mean power over the block. `kOplDecayLead`
  (Y:$0a40, beside the decay steps in X) holds how far that lies below the
  level the block starts at, for each of the 64 rates.
- An event can start a fall in the middle of a block: a key-off, or a key-on
  at the maximum attack rate. That operator then plays the mean of what is left
  of the block, and its envelope is set so that the next block takes it up
  where a ramp from the event would be (`opInside`, `op_inside` in the DSP).
  All other operators play on at the block's level.
- The envelope words have 14 fraction bits instead of 12. Full attenuation is
  then the top of a 24-bit word, and the DSP's limiter does the clamping that
  took compares and branches. `OP_SL` and `OP_TLKSL` are scaled the same way by
  the decoder, and the operator record is ordered for the pass's address
  register. `op_boundary` is shorter by more than the new level costs.

**Accuracy.** Short notes against ymfm's YM3812, the reference model rendered
on the PC; the DSP equals that model word for word (below). Error in energy:

| test | before | after |
| --- | ---: | ---: |
| decay rate 9 | +0.62 dB | +0.07 dB |
| decay rate 11 | +1.92 dB | +0.11 dB |
| decay rate 13 | +5.80 dB | +1.28 dB |
| decay rate 15 | +14.80 dB | +5.35 dB |
| key scale rate, block 7 | +0.53 dB | +0.13 dB |
| percussive note, release rate 8 | +0.39 dB | +0.06 dB |
| decay to sustain level 14 | +0.35 dB | +0.05 dB |

Pitch, total level, tremolo, vibrato and modulation depth are equal or better.
What is left at rates 13 to 15 is the control block itself: the chip's fall is
over within a fraction of the 32 frames that have one level here. A cymbal
measures 2.9 dB below ymfm; the exact kernel in `opl-kernel.h` gives the
practical kernel's level within 0.2 dB, so there the two references differ.

**Speed.** Calibrated Hatari, every bench word equal to the host reference,
every stream and song checksum equal, no late period in any run but the
layered one:

| case | before | after |
| --- | ---: | ---: |
| bench stress, timing, paths, cycles/frame | 271.39, 279.03, 219.37 | 263.10, 272.86, 213.22 |
| bench phase, rhythm, cycles/frame | 251.47, 243.76 | 242.61, 237.90 |
| stress stream min slack, render-ahead off / on | 47 / 47 frames | 65 / 64 frames |
| rhythm stream min slack, render-ahead off / on | 7 / 6 frames | 24 / 24 frames |
| `song.mid` min slack, render-ahead off / on | 95 / 253 frames | 117 / 265 frames |
| `live.bin` min slack, render-ahead on | 582 frames | 581 frames |

The program grew from 2,149 to 2,284 words, all of the pass in internal
program memory. The experimental 18-channel layout went from
538.26 to 521.08 cycles a frame, still far over the budget of 326.

**A gate that could not fail.** The layered stream had reported no late period
although no period of it can be on time: the kernel starts counting with the
first one that is. `rt-stream-gate.py` and `midi-gate.py` now also fail when
the least slack is zero. Every other run above has slack.

**Checked how.** In the table, `song.mid` and `live.bin` were written as stream
periods by `opl-midi --play` and played by the stream gate's host, not by
F030MID. F030MID was rebuilt later (GCC 15.2.0, 2026-12-22) and passes
`midi-gate` and `midi-live-gate`: checksums equal, no late period, least slack
265 frames with render-ahead, 117 without, and 271 with live input (253, 95 and
257 in the sections above).
`practical-unit-test` has a new check: a key-off and an instant key-on at
every frame of a block, at all 64 rates, against the ramp they start. Not
auditioned, and not run on hardware.

## From F030SID (2026-10-09): host transport and SSI input

Found in F030SID; details in its `docs/dsp-kernel.md` ("Host transport", "SSI
receive route") and `docs/performance.md` ("Pacing and the write queue").
Cycle figures are from the DSP56001 User's Manual (`F030SID/docs/DSP56001_um.pdf`
and a copy in F030MXDRV), in oscillator clocks; one instruction cycle (Icyc) is
two clocks.

- **`Dsp_BlkUnpacked` writes blind after its first word** (TOS 4.02). One-word
  transfers are safe. The stage-two load into the tight loader loop has held on
  the 68030 at 16 MHz, not on a 68060: at 16 and at 32 MHz it overruns the DSP and
  the load loses words, so `oplhost.s` tests the port before every word (2026-12-25,
  [68k host](68k-host.md#verification)). `oplplay.s`, `oplrt.s` and `f030mid.cpp`
  still load blind and are for the 68030. A multi-word block to a kernel that
  reads between frames loses words on any CPU.
  `Dsp_BlkHandShake` tests the port before every word, three bytes a word.
- **A host-port word costs the DSP at least 5 Icyc** when it is already waiting:
  `jclr #0,x:m_hsr,*` 6 clocks per test, `movep x:m_hrx,x:(r)+` 4 clocks.
  Everything beyond that is waiting for the 68030, which is the `wait_rx`
  cost found above.
- **SSI receive from DMA playback.** A two-`movep` fast receive interrupt is
  8 clocks (4 Icyc), one stereo track 98,340 interrupts a second, 2.5% of the
  DSP. On an overrun the hardware keeps the older word, sets ROE and uses
  the exception vector `P:$000E` (manual §11.3.2.3.6). Hatari does the opposite:
  it keeps the newer word, sets no flag and always raises `P:$000C`. Hatari
  also loses words in free-running mode whenever a 68030 instruction outlasts
  a slot. ScummVM's `ssi-dma-c2p` (branch `ssi-dma-c2p-test`) has the working
  free-running and handshake kernels and `SSIMIX` for sound beside data.
- **`REP` is not interruptible**, nor are consecutive `REP`s: an SSI interrupt
  waits for the repeat. A 49,170 Hz frame is 325.4 Icyc; with 8 slots a slot
  is 40.7 Icyc.
- **Pass rate matters more than lead for a busy DSP.** On F030SID's heaviest
  tune, small pushes every 5 ms kept the original's result (4-5 overtakes in
  120 s), while one push every 40 ms gave 113. The DSP renders nothing while it
  takes a push at the 68030's pace.

The published-player and earlier development records are indexed in
[releases and validation](releases.md#validation-records). They remain separate
from the historical optimization measurements above.
