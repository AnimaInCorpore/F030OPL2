# Releases, gate environment and validation

[GitHub Releases](https://github.com/AnimaInCorpore/F030OPL2/releases/tag/v0.2.3)
currently provides the `v0.2.3` prerelease from source commit `dffd487`; the
`v0.2.2` prerelease from `9989dc0`, the
`v0.2.1` prerelease from `076214e`, the `v0.2.0` prerelease from `1171559` and the `v0.1.0` prerelease from `9dd60bd`
stay published unchanged. `v0.2.0` adds the
FreeMiNT DSP lock and clean stop on signals, dates the ZIP entries by the
source commit instead of 1980-01-01, and adds a FreeMiNT section to the
instructions. Assets
are `OPL2.ZIP`, `F030MID.TTP`, `F030MID.TOS`, `F030OPL2-SOURCE.tar.gz` and
`SHA256.TXT`. The ZIP uses flat uppercase 8.3 filenames and includes
a generated `DEMO.MID`, 40-column instructions, license text, source notices
and the source commit. The two player files are
identical; the `.TTP` extension lets the TOS desktop ask for parameters.
Commercial songs, toolchain binaries and ROMs are not included.

`v0.2.1`, published 2026-10-11 from source commit `076214e`: its player starts a file at once instead of first reading the whole
file (Smoke on the Water: about 10.3 s of silence before, 0.33 s now); reads
Control-C as a key under plain TOS and releases the DSP and the sound system
through the terminate vector however else it ends; plays the GM drum keys the
bank lacks by stand-ins; follows RPN 1 and 2 tuning; stops applying NRPN data
entry to the last RPN (which gave Chariots of Fire a 24-semitone bend range);
and turns the modulation wheel into a software vibrato. The MIDI engine and
reader changed with it; the DSP kernel, decoder and transport did not.

`v0.2.2`, published 2026-10-12 from source commit `9989dc0`: its player prints its version at start and in its closing summary;
when all nine voices are busy it takes a released voice, a pedal-held note, a
drum or a chord tone before a channel's only note, so long notes, solos and
opening sound effects are no longer cut off; under plain TOS it builds up to
half a second of periods ahead of the DSP; and the DSP kernel and the 68030's
decoder do less work per frame and per event. With render-ahead, the four
external songs play without a late period (v0.2.1: 11 for Smoke on the Water,
6 for Conga). The engine, decoder, DSP kernel and player changed; the stream
protocol and the bank did not.

`v0.2.3`, published 2026-12-22 from source commit `dffd487`: it plays fast decays at
their level, where the four releases before it are too loud (by 0.6 dB at decay
rate 9, 15 dB at rate 15, now 0.1 and 5;
[measurements](speed-quality.md#fast-decays-at-their-level-2026-12-22)). The DSP
kernel, its tables and the decoder changed, and the table upload grew by one block;
the player program, the MIDI engine and the bank did not change. The external
songs, FreeMiNT and Control-C checks were not repeated with it.

## Validation records

| Record | Source and scope |
| --- | --- |
| [validation.json](validation.json) | Initial 2026-10-05 baseline, before later stream optimizations; historical measurements are preserved. |
| [current-validation.json](current-validation.json) | Development snapshot of `8961ed6` on 2026-10-08: host checks, five DSP bench cases, one-second stress/rhythm streams in both modes, and MIDI file/raw-live gates. The filename is retained for existing links; this is not the latest packaged release record. |
| [release-validation-v0.2.3.json](release-validation-v0.2.3.json) | Published `v0.2.3` at `dffd487`, validated on 2026-12-22 before publication: packaged player, demo in both modes, raw-live input, DSP bench and stress/rhythm streams in both modes, and a vibrato worst case in both modes. |
| [release-validation-v0.2.2.json](release-validation-v0.2.2.json) | Published `v0.2.2` at `9989dc0`, validated on 2026-10-12 before publication: packaged player, demo in both modes, raw-live input, DSP bench and stress/rhythm streams in both modes, a vibrato worst case in both modes, four external songs in both modes against `v0.2.1`, FreeMiNT against the published `v0.2.1` player, and Control-C under EmuTOS and TOS 4.02. |
| [release-validation-v0.2.1.json](release-validation-v0.2.1.json) | Published `v0.2.1` at `076214e`, validated on 2026-10-10 before publication: packaged player, demo in both modes, raw-live input, a vibrato worst case in both modes, Control-C under EmuTOS and TOS 4.02, startup time, and four external songs in both modes against `v0.2.0` on the same files. |
| [release-validation-v0.2.0.json](release-validation-v0.2.0.json) | Published `v0.2.0` at `1171559`, validated on 2026-10-10: packaged player, generated demo in both render-ahead modes, raw-live input, host checks, uploaded-asset digests, and FreeMiNT measurements on the identical binary. Tester reports are listed separately from validation. |
| [release-validation.json](release-validation.json) | Published `v0.1.0` at `9dd60bd`, validated on 2026-10-08: packaged player, generated demo in both render-ahead modes, raw-live input, host checks and uploaded-asset digests. |
| [speed-quality.md](speed-quality.md) and [midi-player.md](midi-player.md#verification) | Dated optimization baselines and external-song corpus results, retained separately from publication tests. |

The demo renders 990 periods in every release and mode, with checksum 6,797,716 up to
`v0.2.2` and 16,207,380 in `v0.2.3`. Raw live input renders 247 periods, with
checksum 7,781,472 up to `v0.2.2` and 1,000,852 in `v0.2.3`. Every uploaded
table matched the fixture, no event overflow occurred and no period was late.
All MIDI host checks passed (158 for `v0.1.0` and `v0.2.0`, 228 for `v0.2.1`,
235 for `v0.2.2` and `v0.2.3`);
practical-model host checks had zero failures. On four external songs (not
shipped), `v0.2.1` had as many late periods as `v0.2.0` or fewer in each
mode: with render-ahead on, none for Smooth and Chariots of Fire, 6 (before 7)
for Conga and 11 (before 15) for Smoke on the Water.

DSP benches compare individual frame words. Stream and MIDI gates compare
aggregate checksums, upload images and counters; checksum equality alone is
not proof of every individual sample. The practical integer host reference
is approximate and distinct from the original Nuked-OPL3 comparison reference.

The source hashes in the development and release snapshots identify the
implementation tested. Between the `8961ed6` snapshot and `v0.1.0` only
documentation and release packaging changed. `v0.2.0` changes the player
program (`f030mid.cpp`: DSP lock, signals, `Pdomain`); the synthesis, MIDI
engine, DSP kernel and transport sources are the same, and so are its gate
counters and checksums. Historical JSON measurements have not been rewritten as new runs.

Release verification used TOS 4.02 and 14 MB emulated ST-RAM. Minimum hardware
RAM, other TOS versions, physical MIDI input, loaded-host timing and audio
quality remain unqualified. External song corpus, starvation injection and the
layered experiment were not rerun for the release. The one-second development
rhythm streams had no late period but reported zero minimum slack, so they
establish no positive margin for that workload. No endurance result is implied.

## Published instruction clarifications

The README inside the fixed `v0.1.0` ZIP describes `-t` too broadly. In this
binary it limits only physical live MIDI input, not `.mid` playback or raw
input. File keyboard-stop requests are polled about once a second. With no
explicit input the player checks `MIDIIN.RAW`, then `SONG.MID`, then physical
MIDI IN; it does not automatically select `DEMO.MID`. Enter `DEMO.MID` in the
TTP parameter box. These clarifications are included in the current
[instructions template](falcon-release.txt) for subsequent packages.

## Gate environment

F030OPL2's DSP and MIDI gates require a DSP-calibrated Hatari binary.
The calibration must address DSP clock accounting and CPU-side host-port wait
states. Stock-emulator timing is not a substitute for these gates. Emulated
deadlines remain model results, not physical Falcon measurements.

### Selecting the environment

Set `HATARI` to the calibrated emulator's executable path. Every current
emulator script reads this environment variable through `tools/opl/gate_env.py`.
Explicit configuration makes the gates independent of checkout discovery.
Overrides are not checked for calibration; use a known calibrated build for
timing claims.

```sh
export HATARI=/path/to/calibrated/hatari
make stream-gate
make midi-gate
```

The assembler, vasm/vlink, two-stage loader and TOS 4.02 ROM come from this
project and its pinned toolchain submodule under `third_party/f030dsp3d`.
`DOSBOX` controls the DSP assembler runner; `M68K_CXX` selects the MIDI player's
MiNT cross compiler. `local.mk` can set these Makefile variables. Export
`HATARI` in the shell so the Python gates inherit it.

On Windows run from an MSYS2 login shell with `/ucrt64/bin` on PATH and a
`HOME`. Scripts that require Hatari's control FIFO cannot use a Windows build
without Unix-domain-socket support. Directory junctions used by gates must be
unlinked with `gate_env.unlink_directory`, never recursively removed.

### What the gates measure

The synthesis cadence is 32 frames, the stream period is 768 frames, and the
Falcon codec clock is 25.175 MHz / 512, approximately 49.17 kHz. One DSP
instruction cycle budget is approximately 326 cycles per codec frame at the
Falcon's 16 MIPS throughput.

- `make check`: build and host unit checks; it does not launch Hatari.
- `make dsp-gate`: individual rendered-frame equality against the practical
  integer host reference, plus profiled synthesis cost.
- `make stream-gate rhythm-gate`: whole-stream transport through the 68030,
  DSP host port and SSI; aggregate output checksum equality and no late period.
- `make midi-gate midi-live-gate`: shared MIDI pipeline on the 68030 against
  host predictions, upload equality, counters and aggregate checksum. The file
  target runs render-ahead both on and off; live input defaults to off.

Name render-ahead explicitly in timing records. To measure both stream modes
and retain their results separately:

```sh
make stream-gate rhythm-gate
make stream-gate GATE_ARGS='--render-ahead --output build/stream-gate-ahead'
make rhythm-gate GATE_ARGS='--render-ahead --output build/rhythm-gate-ahead'
```

`rt-stream-gate.py --profile` captures whole-stream DSP work including
transport and SSI interrupts; `profile-labels.py` attributes it to labels.
Retain baseline and changed results rather than overwriting the baseline.
See [speed and quality](speed-quality.md) for dated project measurements and
known starvation-count discrepancies. An aggregate checksum does not establish
individual sample equality or audible quality. Audio audition, physical MIDI
port input and playback on a physical Falcon remain unestablished here.

## Build and verify

Use the build dependencies in [the README](../README.md#build-and-verify).
Run `make check`, then `make midi-gate midi-live-gate` with calibrated Hatari
and the MiNT cross compiler configured. File gates exercise render-ahead on
and off; the live gate supplies raw MIDI bytes rather than a physical port.
Keep the JSON results and logs. Run affected DSP/SSI gates if those sources
changed, including both stream modes for transport changes.

For a new release, commit the source and packaging changes and choose an
unused version. To reproduce the published `v0.1.0` package, start from a clean
checkout of its tag:

```sh
git switch --detach v0.1.0
make midi-release VERSION=v0.1.0
```

The packager checks the TOS executable header, requires a clean working tree
(including non-ignored untracked files), records the source commit and binary
SHA-256, and verifies the ZIP contents. Output stays in the ignored `release/v0.1.0` directory. The
player includes its DSP image, upload tables and MIDI instrument bank.

Gate the packaged executable and demo in both modes before publishing:

```sh
make package-gate VERSION=v0.1.0
```

The equivalent direct commands are:

```sh
python3 tools/opl/midi-gate.py release/v0.1.0/DEMO.MID --tos release/v0.1.0/F030MID.TTP --ahead on --output build/release-midi-on
python3 tools/opl/midi-gate.py release/v0.1.0/DEMO.MID --tos release/v0.1.0/F030MID.TTP --ahead off --output build/release-midi-off
python3 tools/opl/midi-gate.py build/midi-test/live.bin --raw --tos release/v0.1.0/F030MID.TTP --output build/release-midi-live
```

## Publish

Push the release commit. Create a versioned GitHub release targeting that exact
commit and upload the ZIP, both player files, matching source archive and
checksum file. Use a prerelease
while physical-Falcon compatibility is unqualified. Include the source version,
what was gated, and what was not auditioned or run on hardware in the notes.
The source asset archives the exact commit and includes `SOURCE-REVISION.TXT`
with the project and toolchain revisions. It excludes the toolchain binaries
and ROMs. For a Git checkout, initialize the submodule as documented. For an
extracted source archive, clone the toolchain and select its recorded commit:

```sh
git clone https://github.com/AnimaInCorpore/f030dsp3d.git third_party/f030dsp3d
git -C third_party/f030dsp3d checkout <recorded-toolchain-commit>
make check midi-tos
```

Keep published tags and assets fixed; use a new version for subsequent changes.
