#!/usr/bin/env python3
"""Write listening tunes for the bank tuning, and render them both ways.

usage: make-audition.py <output directory> [--baseline TAG] [--songs DIR]
                        [--song-seconds S]

Writes original, deterministic Standard MIDI Files that exercise what
gm-bank-tuning.h changes, renders each through the host tool built from the
current sources and through one built from TAG (default v0.2.2, the bank
before the tuning), and writes index.html to compare them side by side:

held.mid      the six replaced patches, one long held note or chord each:
              overdrive and distortion guitar, breath noise, seashore,
              helicopter, applause. They should keep sounding to the note-off.
levels-a.mid  programs 1-64, levels-b.mid programs 65-128: the same phrase at
              velocity 100 for every program, each family of eight preceded by
              the piano as a reference. They should sound about equally loud.
band.mid      a small band: rock organ, fingered bass and drums under an
              overdrive guitar lead, then a distortion guitar lead, after an
              intro of seashore and helicopter and ending in applause. The
              lead should sit above the organ.
vibrato.mid   a clean and an overdrive guitar with the modulation wheel at 0,
              32, 64 and 127, then the same notes with a vibrato made of pitch
              bend, then bends of a whole tone.

--songs renders every .mid in DIR the same two ways (songs longer than
--song-seconds, default 600, are cut there). Renders are 16-bit mono at the
codec's 49,170 Hz from the practical reference chip, which the DSP reproduces
word for word; they are not emulator captures or hardware recordings.
"""
import argparse
import array
import html
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
TOOL = HERE.parent / "build/headless/opl-midi"
PPQ = 480
BPM = 120
SEC = 2 * PPQ          # ticks a second at 120 beats a minute

GM_NAMES = [
    "Acoustic Grand Piano", "Bright Acoustic Piano", "Electric Grand Piano", "Honky-tonk Piano",
    "Electric Piano 1", "Electric Piano 2", "Harpsichord", "Clavinet",
    "Celesta", "Glockenspiel", "Music Box", "Vibraphone", "Marimba", "Xylophone", "Tubular Bells", "Dulcimer",
    "Drawbar Organ", "Percussive Organ", "Rock Organ", "Church Organ", "Reed Organ", "Accordion", "Harmonica",
    "Tango Accordion",
    "Nylon Guitar", "Steel Guitar", "Jazz Guitar", "Clean Guitar", "Muted Guitar", "Overdrive Guitar",
    "Distortion Guitar", "Guitar Harmonics",
    "Acoustic Bass", "Fingered Bass", "Picked Bass", "Fretless Bass", "Slap Bass 1", "Slap Bass 2",
    "Synth Bass 1", "Synth Bass 2",
    "Violin", "Viola", "Cello", "Contrabass", "Tremolo Strings", "Pizzicato Strings", "Orchestral Harp", "Timpani",
    "String Ensemble 1", "String Ensemble 2", "Synth Strings 1", "Synth Strings 2", "Choir Aahs", "Voice Oohs",
    "Synth Voice", "Orchestra Hit",
    "Trumpet", "Trombone", "Tuba", "Muted Trumpet", "French Horn", "Brass Section", "Synth Brass 1", "Synth Brass 2",
    "Soprano Sax", "Alto Sax", "Tenor Sax", "Baritone Sax", "Oboe", "English Horn", "Bassoon", "Clarinet",
    "Piccolo", "Flute", "Recorder", "Pan Flute", "Blown Bottle", "Shakuhachi", "Whistle", "Ocarina",
    "Square Lead", "Saw Lead", "Calliope Lead", "Chiff Lead", "Charang Lead", "Voice Lead", "Fifths Lead",
    "Bass + Lead",
    "New Age Pad", "Warm Pad", "Polysynth Pad", "Choir Pad", "Bowed Pad", "Metallic Pad", "Halo Pad", "Sweep Pad",
    "Rain", "Soundtrack", "Crystal", "Atmosphere", "Brightness", "Goblins", "Echoes", "Sci-fi",
    "Sitar", "Banjo", "Shamisen", "Koto", "Kalimba", "Bagpipe", "Fiddle", "Shanai",
    "Tinkle Bell", "Agogo", "Steel Drums", "Woodblock", "Taiko Drum", "Melodic Tom", "Synth Drum", "Reverse Cymbal",
    "Guitar Fret Noise", "Breath Noise", "Seashore", "Bird Tweet", "Telephone Ring", "Helicopter", "Applause",
    "Gunshot",
]
FAMILIES = ["Piano", "Chromatic percussion", "Organ", "Guitar", "Bass", "Strings", "Ensemble", "Brass",
            "Reed", "Pipe", "Synth lead", "Synth pad", "Synth effects", "Ethnic", "Percussive", "Sound effects"]


def vlq(value):
    out = [value & 0x7F]
    value >>= 7
    while value:
        out.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(out))


def track(events):
    """events: (tick, bytes) pairs; note-offs sort before note-ons at a tick."""
    events = sorted(events, key=lambda e: (e[0], 0 if e[1][0] & 0xF0 == 0x80 else 1))
    data, last = b"", 0
    for tick, message in events:
        data += vlq(tick - last) + message
        last = tick
    data += vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + data


def smf(tracks):
    tempo = [(0, b"\xff\x51\x03" + (60000000 // BPM).to_bytes(3, "big")),
             (0, b"\xff\x58\x04\x04\x02\x18\x08")]
    body = [track(tempo)] + [track(t) for t in tracks]
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(body), PPQ) + b"".join(body)


def note(tick, length, ch, key, vel):
    return [(tick, bytes([0x90 | ch, key, vel])), (tick + length, bytes([0x80 | ch, key, 0]))]


def setup(ch, program, tick=0, volume=100):
    return [(tick, bytes([0xB0 | ch, 7, volume])), (tick, bytes([0xB0 | ch, 11, 127])),
            (tick, bytes([0xC0 | ch, program]))]


def marker(tick, text):
    raw = text.encode("ascii")
    return (tick, b"\xff\x06" + vlq(len(raw)) + raw)


def bend(tick, ch, value):
    value = max(0, min(16383, value))
    return (tick, bytes([0xE0 | ch, value & 0x7F, value >> 7]))


def held_tune():
    """The six replaced patches, each held long enough to hear it hold."""
    ev, cues, t = [], [], SEC // 2
    parts = [(29, (40, 47, 52), 10, "Overdrive Guitar: E5 power chord held 10 s"),
             (30, (45, 52, 57), 10, "Distortion Guitar: A5 power chord held 10 s"),
             (121, (60,), 5, "Breath Noise: held 5 s"),
             (122, (60,), 12, "Seashore: held 12 s (slow swell, then it should stay)"),
             (125, (60,), 8, "Helicopter: held 8 s"),
             (126, (60,), 8, "Applause: held 8 s")]
    for program, keys, seconds, text in parts:
        ev += setup(0, program, t - SEC // 4)
        ev.append(marker(t, text))
        for key in keys:
            ev += note(t, seconds * SEC, 0, key, 100)
        cues.append((t / SEC, f"{program + 1}. {text}"))
        t += seconds * SEC + 2 * SEC
    return smf([ev]), cues


def phrase(t, ch, base, vel=100):
    """Three rising eighths, then the triad held a beat and a half."""
    beat = PPQ
    ev = []
    for i, k in enumerate((0, 4, 7)):
        ev += note(t + i * beat // 2, beat // 2 - 20, ch, base + k, vel)
    for k in (0, 4, 7):
        ev += note(t + 3 * beat // 2, 3 * beat - 40, ch, base + k, vel)
    return ev, 5 * beat   # 2.5 s with the rest


def level_tune(first, last):
    ev, cues, t = [], [], SEC // 2
    for family in range(first // 8, last // 8):
        ev += setup(0, 0, t - 60)
        ev.append(marker(t, f"Reference: piano, before {FAMILIES[family]}"))
        cues.append((t / SEC, f"Reference: 1. {GM_NAMES[0]} (before {FAMILIES[family]})"))
        part, length = phrase(t, 0, 60)
        ev += part
        t += length + PPQ
        for program in range(family * 8, family * 8 + 8):
            base = 48 if 32 <= program < 40 else 60
            ev += setup(0, program, t - 60)
            ev.append(marker(t, f"{program + 1}. {GM_NAMES[program]}"))
            cues.append((t / SEC, f"{program + 1}. {GM_NAMES[program]}"))
            part, length = phrase(t, 0, base)
            ev += part
            t += length
        t += PPQ
    return smf([ev]), cues


# Original A minor pentatonic lead lines, (key, beats) pairs, a 4-bar phrase each.
LEAD_A = [(76, 1), (74, .5), (72, .5), (69, 2),
          (67, .5), (69, .5), (72, 1), (74, 2),
          (72, 1), (69, 1), (67, 1), (69, 1),
          (64, 4)]
LEAD_B = [(81, 1), (79, .5), (76, .5), (74, 2),
          (72, .5), (74, .5), (76, 1), (79, 2),
          (76, 1), (74, 1), (72, 1), (74, 1),
          (76, 4)]
CHORDS = [(57, 60, 64), (55, 59, 62), (53, 57, 60), (52, 56, 59)]   # Am G F E
ROOTS = [45, 43, 41, 40]


def band_tune():
    bar = 4 * PPQ
    organ, bass, drums, lead, fx = [], [], [], [], []
    cues = []
    intro = PPQ
    fx += setup(5, 122, 0) + setup(6, 125, 0) + setup(7, 126, 0)
    fx += note(intro, 4 * bar, 5, 60, 100)
    fx += note(intro + 2 * bar, 2 * bar, 6, 60, 100)
    cues += [(intro / SEC, "Intro: 123. Seashore"), ((intro + 2 * bar) / SEC, "126. Helicopter joins")]
    start = intro + 4 * bar
    organ += setup(1, 18, start - 60, 100)
    bass += setup(2, 33, start - 60, 100)
    lead += setup(3, 29, start - 60, 100)
    drums += [(start - 60, bytes([0xB9, 7, 100]))]
    bars = 16
    for b in range(bars):
        t = start + b * bar
        chord, root = CHORDS[b % 4], ROOTS[b % 4]
        for half in (0, 2 * PPQ):
            for k in chord:
                organ += note(t + half, 2 * PPQ - 40, 1, k, 80)
        for e in range(8):
            bass += note(t + e * PPQ // 2, PPQ // 2 - 40, 2, root, 90)
        for e in range(8):
            drums += note(t + e * PPQ // 2, 60, 9, 42, 70)
        for beat in (0, 2):
            drums += note(t + beat * PPQ, 120, 9, 36, 100)
        drums += note(t + 2 * PPQ + PPQ // 2, 120, 9, 36, 80)
        for beat in (1, 3):
            drums += note(t + beat * PPQ, 120, 9, 38, 95)
    cues.append((start / SEC, "Band: 19. Rock Organ, 34. Fingered Bass, drums; lead 30. Overdrive Guitar"))
    switch = start + 8 * bar
    lead += [(switch - 60, bytes([0xC3, 30]))]
    cues.append((switch / SEC, "Lead changes to 31. Distortion Guitar"))
    for section, line in ((start, LEAD_A), (start + 4 * bar, LEAD_B), (switch, LEAD_A), (switch + 4 * bar, LEAD_B)):
        t = section
        for key, beats in line:
            length = int(beats * PPQ)
            lead += note(t, length - 30, 3, key, 100)
            t += length
    end = start + bars * bar
    for k in CHORDS[0]:
        organ += note(end, 2 * bar - 60, 1, k, 80)
    bass += note(end, 2 * bar - 60, 2, ROOTS[0], 90)
    lead += note(end, 2 * bar - 60, 3, 69, 100)
    drums += note(end, 240, 9, 49, 100) + note(end, 240, 9, 36, 100)
    fx += note(end + bar, 3 * bar, 7, 60, 100)
    cues += [(end / SEC, "Final chord, held two bars"), ((end + bar) / SEC, "127. Applause")]
    return smf([fx, organ, bass, drums, lead]), cues


def vibrato_tune():
    ev, cues, t = [], [], SEC // 2
    hold = 3 * SEC
    for program in (27, 29):
        ev += setup(0, program, t - 60)
        for depth in (0, 32, 64, 127):
            ev += [(t - 30, bytes([0xB0, 1, depth]))]
            ev += note(t, hold, 0, 64, 100)
            cues.append((t / SEC, f"{program + 1}. {GM_NAMES[program]}: E4, modulation wheel {depth}"))
            t += hold + SEC // 2
        ev += [(t - 30, bytes([0xB0, 1, 0]))]
        # A vibrato of pitch bend: 5.5 Hz, +-40 cents at the default 2-semitone range.
        ev += note(t, hold, 0, 64, 100)
        step = 10
        for i in range(0, hold, step):
            ev.append(bend(t + i, 0, 8192 + round(1638 * math.sin(2 * math.pi * 5.5 * i / SEC))))
        ev.append(bend(t + hold, 0, 8192))
        cues.append((t / SEC, f"{program + 1}. {GM_NAMES[program]}: E4, vibrato made of pitch bend, 5.5 Hz"))
        t += hold + SEC // 2
        # Bends of a whole tone up and back, as a guitarist plays them.
        for start_key in (64, 69):
            ev += note(t, 2 * SEC, 0, start_key, 100)
            for i in range(0, SEC // 4, step):
                ev.append(bend(t + SEC // 4 + i, 0, 8192 + 8191 * i // (SEC // 4)))
            for i in range(0, SEC // 4, step):
                ev.append(bend(t + SEC + i, 0, 16383 - 8191 * i // (SEC // 4)))
            ev.append(bend(t + 2 * SEC, 0, 8192))
            t += 2 * SEC + SEC // 2
        cues.append((t / SEC - 5, f"{program + 1}. {GM_NAMES[program]}: bends of a whole tone"))
        t += SEC
    return smf([ev]), cues


def build_baseline(tag, work):
    """The host tool as `tag` had it, built from `git archive`."""
    src = work / f"src-{tag}"
    src.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(["git", "-C", str(REPO), "archive", tag, "tools/opl"],
                             check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", str(src)], input=archive, check=True)
    tool = work / f"opl-midi-{tag}"
    subprocess.run(["g++", "-O2", "-std=c++11", str(src / "tools/opl/midi/opl-midi.cpp"), "-o", str(tool)],
                   check=True)
    return tool


def render(tool, midi, out, seconds=None):
    """Render through `tool` and write 16-bit mono; returns the length in seconds."""
    with tempfile.TemporaryDirectory() as tmp:
        stereo = Path(tmp) / "out.wav"
        cmd = [str(tool), str(midi), "--wav", str(stereo)]
        if seconds:
            cmd += ["--seconds", str(seconds)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        with wave.open(str(stereo)) as w:
            rate, frames = w.getframerate(), w.readframes(w.getnframes())
        samples = array.array("h", frames)
        if sys.byteorder != "little":
            samples.byteswap()
        left, right = samples[0::2], samples[1::2]
        if left != right:
            raise SystemExit(f"{midi}: left and right differ; the OPL2 render should be mono")
        if sys.byteorder != "little":
            left.byteswap()
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(left.tobytes())
        return len(left) / rate


def page(out, items, baseline, songs_note):
    rows = []
    for title, about, stem, cues, seconds in items:
        cue_html = ""
        if cues:
            cue_html = "<details><summary>Cues</summary><table>" + "".join(
                f"<tr><td class=t>{int(s // 60)}:{s % 60:04.1f}</td><td>{html.escape(c)}</td></tr>" for s, c in cues
            ) + "</table></details>"
        rows.append(f"""<section><h2>{html.escape(title)}</h2><p>{html.escape(about)}
<span class=len>{int(seconds // 60)}:{int(seconds % 60):02d}</span></p>
<div class=ab><figure><figcaption>Tuned bank (this branch)</figcaption>
<audio controls preload=none src="{stem}.tuned.wav"></audio></figure>
<figure><figcaption>{html.escape(baseline)} bank</figcaption>
<audio controls preload=none src="{stem}.{baseline}.wav"></audio></figure></div>{cue_html}</section>""")
    (out / "index.html").write_text(f"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Bank Tuning Audition</title>
<style>
:root{{--bg:#fafaf7;--fg:#1d1d1b;--muted:#66655f;--line:#dddcd4;--card:#fff}}
@media (prefers-color-scheme:dark){{:root{{--bg:#191917;--fg:#ecebe4;--muted:#a3a299;--line:#3a3935;--card:#22221f}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0;padding:24px 16px}}
main{{max-width:860px;margin:auto}} h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:17px;margin:0 0 4px}}
p{{margin:0 0 10px;color:var(--muted)}} section{{background:var(--card);border:1px solid var(--line);
border-radius:10px;padding:14px 16px;margin:14px 0}} .ab{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
@media (max-width:640px){{.ab{{grid-template-columns:1fr}}}} figure{{margin:0}} figcaption{{font-size:13px;
color:var(--muted)}} audio{{width:100%}} .len{{float:right;font-variant-numeric:tabular-nums}}
details{{margin-top:8px}} table{{border-collapse:collapse;font-size:13px}} td{{padding:1px 10px 1px 0;
vertical-align:top}} .t{{font-variant-numeric:tabular-nums;color:var(--muted)}}
</style><main><h1>Bank tuning audition</h1>
<p>Each pair is the same file through the tuned General MIDI bank and through the {html.escape(baseline)} bank.
Renders come from the host's practical reference chip, which the DSP reproduces word for word; they are not
emulator captures or Falcon recordings. {html.escape(songs_note)}</p>
{''.join(rows)}</main></html>
""")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("output", type=Path)
    ap.add_argument("--baseline", default="v0.2.2")
    ap.add_argument("--songs", type=Path)
    ap.add_argument("--song-seconds", type=float, default=600)
    args = ap.parse_args()
    if not TOOL.exists():
        raise SystemExit(f"{TOOL} is missing: run make check first")
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    baseline = build_baseline(args.baseline, out / "tools")
    tunes = [
        ("held", "Held patches", "The six replaced patches, each held: they should keep sounding to the note-off.",
         held_tune),
        ("band", "Band balance", "Organ, bass and drums under an overdrive, then distortion guitar lead, after a "
         "seashore and helicopter intro: the lead should sit above the organ.", band_tune),
        ("levels-a", "Levels, programs 1-64", "The same phrase at velocity 100 for each program, each family after "
         "the piano as a reference: they should sound about equally loud.", lambda: level_tune(0, 64)),
        ("levels-b", "Levels, programs 65-128", "As above, for programs 65-128.", lambda: level_tune(64, 128)),
        ("vibrato", "Vibrato and bends", "Clean and overdrive guitar with the modulation wheel at 0, 32, 64 and 127, "
         "then a pitch-bend vibrato and whole-tone bends. Not changed by the tuning except the overdrive's level "
         "and hold.", vibrato_tune),
    ]
    items = []
    for stem, title, about, make in tunes:
        data, cues = make()
        midi = out / f"{stem}.mid"
        midi.write_bytes(data)
        seconds = render(TOOL, midi, out / f"{stem}.tuned.wav")
        render(baseline, midi, out / f"{stem}.{args.baseline}.wav")
        items.append((title, about, stem, cues, seconds))
        print(f"{stem}: {seconds:.1f} s", flush=True)
    songs_note = ""
    if args.songs:
        for midi in sorted(args.songs.glob("*.mid")):
            stem = "song-" + midi.stem
            seconds = render(TOOL, midi, out / f"{stem}.tuned.wav", args.song_seconds)
            render(baseline, midi, out / f"{stem}.{args.baseline}.wav", args.song_seconds)
            items.append((midi.stem, f"From {midi.name}" + (f", first {args.song_seconds:.0f} s"
                          if seconds >= args.song_seconds - 3 else ", whole song"), stem, [], seconds))
            print(f"{stem}: {seconds:.1f} s", flush=True)
        songs_note = "The songs are external files, not part of this repository."
    page(out, items, args.baseline, songs_note)
    shutil.rmtree(out / "tools")
    print(f"wrote {out / 'index.html'}")


if __name__ == "__main__":
    main()
