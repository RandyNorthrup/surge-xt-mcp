# Night Relay song production test

An original 3:06 instrumental exercised the release candidate in a full production session. A stdio MCP client controlled a disposable Surge XT 1.3.4 instance on Windows. The user's standalone instance remained available. The session ran in the local build folder.

## Production path

1. Query the live control catalog, patch library, tuning and effects. Audition notes, chords, a melody and a frequency. Exercise controller, pressure, bend and stop messages.
2. Design and edit three patches, capture and restore controls, verify a modulation route, select a wavetable, save the patches and reload them. Confirm an unknown parameter and an accidental overwrite return errors.
3. Use the MCP render_preview tool to render 78 real stereo clips. The 147 tool calls cover all 38 registered tools, including the two intentional rejections. The session also read the guide resource and requested the sound-design prompt.
4. Sequence the captured clips into 1,898 musical events across 20 parts. Perform panning, ducking, delays, bus mixing and mastering outside the MCP server. Deliver a stereo WAV, an MP3, four aligned stems, a MIDI score and the source session.
5. Run the complete project suite against a separate disposable host with live testing and native WAV rendering required. All 59 tests passed. Ruff lint, formatting and strict mypy passed.

## Measured results

| Check | Result |
| --- | --- |
| Mix and decoded MP3 | 186.000 seconds, stereo, 8,202,600 frames each |
| WAV | 24-bit PCM, 44,100 Hz, -13.26 LUFS integrated, -1.20 dBTP |
| MP3 | 320 kbps, -13.26 LUFS integrated, -1.21 dBTP |
| Dynamic range | 8.6 LU loudness range |
| Main drop vs. breakdown | -11.72 vs. -18.93 dBFS RMS |
| Low end in the main drop | 28–90 Hz measured -13.27 dBFS RMS with left/right correlation 0.9997 |
| Clipping and dropouts | Zero full-scale samples in either decode. Zero 100 ms windows below -65 dBFS RMS during the scored arrangement. |
| Stem alignment | All four 24-bit FLAC stems have exactly 8,202,600 frames. Maximum absolute reconstruction error against the gain-matched pre-master was 0.00000030. |
| Editable score | 20 named MIDI tracks, 2,054 note-ons, seven section markers and an end marker |

Local artifacts live in `build/audition/Night Relay/`. The session ZIP contains the captured audio, score, patches, stems, replay scripts and measurements. Playback through speakers or headphones is the remaining subjective listening check.
