# Final Cut Pro 7 XML for Premiere

Read this reference completely before generating, modifying or validating an editable Premiere XML.

## Timing domains

Keep these three clocks separate:

| XML concept | Meaning | Coordinate system |
|---|---|---|
| `clipitem/in`, `clipitem/out` | Selected range inside the original media | Source frames |
| `clipitem/start`, `clipitem/end` | Placement of that range in the edited sequence | Timeline frames |
| Audio Levels `keyframe/when` | Automation point inside the original media | Source frames |

For a selected source range `in_frame..out_frame` placed at `timeline_start..timeline_end`:

- require `timeline_end - timeline_start == out_frame - in_frame`;
- set each `clipitem/duration` to the total source duration in frames, not the selected duration;
- set the sequence duration to the final cumulative `timeline_end`;
- start the first timeline clip at zero and forbid gaps or overlaps unless the edit explicitly requires them.

Use the source's exact rational rate. At 23.976 fps, `24000/1001` is declared as `timebase=24`, `ntsc=TRUE`; at 25 fps use `timebase=25`, `ntsc=FALSE`. Start with `floor(seconds * fps)` and `ceil(seconds * fps)` for ends, then check those actual frame boundaries against retained and excluded word context and VAD/PCM. Rounding outward can restore discarded speech. Move to another verified frame if necessary; never accept it solely because its RMS is low. Build timeline positions by accumulating the final quantized lengths.

## Render fades versus XML fades

Rendered segments and editable XMLs express fades differently:

| Output | Fade clock | Practical fade |
|---|---|---|
| Rendered MP4 | Seconds local to each extracted segment | Exact 30 ms `afade` |
| FCP 7 XML | Source frames in Audio Levels keyframes | One frame, about 41.7 ms at 23.976 |

For an internal XML clip whose protected source range is `in_frame..out_frame`, write:

```text
(in_frame,     0)
(in_frame + 1, 1)
(out_frame - 1, 1)
(out_frame,    0)
```

Do not write `0, 1, clip_length-1, clip_length` when `in_frame > 0`. Premiere interprets `when` in source time; clip-local values move the fade-out earlier by approximately the source in-point and can leave the remainder at zero volume.

Keep the whole fade inside a measured non-speech interval, after quantization. Room tone may have a higher RMS than a fixed silence threshold; use local noise-floor, VAD and phonetic/context evidence together. A word missing from VAD is still speech. At the absolute start or end of a source, add the corresponding fade only if confirmed non-speech exists. If speech reaches the media endpoint, preserve the complete endpoint without fading over the phoneme.

## XML format and media

- Final Cut Pro 7 XML is the interchange format that Premiere imports; it is not a request to build or open a Final Cut Pro project. Premiere translates the XML and may interpret underspecified audio, linking and motion metadata differently from Final Cut Pro.
- Emit Final Cut Pro 7 XML as `<xmeml version="5">`; “FCP 7” names the interchange format, not the `xmeml` version.
- Emit one project and exactly one sequence per delivery XML.
- Use the user's delivery dimensions with square pixels; when unspecified, preserve the verified display raster/aspect. Do not default every video to vertical.
- For a same-rate sequence, repeat the exact declared rate in sequence, file and clip items. Mixed-rate/VFR workflows need a separate tested timing contract.
- Use timecode zero with `displayformat=NDF` unless the source workflow requires real source timecode.
- Point `pathurl` at original media. Never point delivery XMLs at mono transcription proxies.
- Percent-encode file URLs once. Do not manually encode an already encoded URI.
- For an interleaved stereo source, use the exploded-stereo profile below: 2 sequence outputs and 2 XML channel-component tracks that Premiere groups into one logical Stereo timeline track. A single XML track labeled `Stereo`, even with source channel declarations, is insufficient for the tested importer. Preserve the original source's sample rate and depth; use 48 kHz/16-bit when the source and delivery contract specify them. Two grouped Mono tracks are a different representation and are not the default for interleaved stereo.
- For metadata-rotated portrait footage, distinguish coded dimensions from display dimensions. When a known-good Premiere import already proves the upright interpretation, preserve its display raster in file sample characteristics. A source coded `3840×2160` with a ±90° display matrix will commonly have a `2160×3840` display raster, but verify the actual import.
- Add FCP Basic Motion to every video clip. Calculate Scale from the sequence and verified display dimensions: `100 * min(width_ratio, height_ratio)` for fit or `100 * max(...)` for fill. Scale 50 is a 4K-to-1080 example, not a universal preset. Preserve a user-requested framing choice.
- Omit Basic Motion Rotation when the verified display dimensions already import upright. Add Rotation only after a Premiere import proves it is necessary, and validate the sign visually. Metadata sign alone is insufficient.
- Define each `file id` fully only on its first occurrence in the XML; use `<file id="..."/>` references afterward.
- Create video/L/R component clip items with identical `start`, `end`, `in` and `out`. Give each instance unique IDs and reciprocal links to all three members. In every link, set `clipindex` to the clip's real 1-based position in its track; do not repeat `clipindex=1` for the whole timeline. Video uses track 1; audio L/R uses component tracks 1/2. Include `groupindex=1` on audio links only.
- Use deterministic XML-safe IDs. For a corrected re-import, version the filename and create a new sequence ID/UUID/name to avoid Premiere reusing the previous sequence.

Use this full-file audio shape for a 48 kHz/16-bit interleaved stereo original. This declares the source; it does not replace the sequence component tracks:

```xml
<audio>
  <samplecharacteristics>
    <depth>16</depth>
    <samplerate>48000</samplerate>
  </samplecharacteristics>
  <layout>stereo</layout>
  <channelcount>2</channelcount>
  <audiochannel>
    <channellabel>left</channellabel>
    <sourcechannel>1</sourcechannel>
  </audiochannel>
  <audiochannel>
    <channellabel>right</channellabel>
    <sourcechannel>2</sourcechannel>
  </audiochannel>
</audio>
```

## Premiere exploded-stereo profile

Encode a single logical Stereo timeline track with the following fields:

| Location | Required representation |
|---|---|
| `sequence` | `explodedTracks="true"` |
| `media/audio` | `numOutputChannels=2` and the source/delivery sample characteristics |
| `audio/outputs` | Two output groups: index 1/channel 1 and index 2/channel 2, each `numchannels=1`, `downmix=0` |
| Left component `track` | `premiereTrackType="Stereo"`, `currentExplodedTrackIndex="0"`, `totalExplodedTrackCount="2"` |
| Right component `track` | Same type/total, `currentExplodedTrackIndex="1"` |
| Every audio `clipitem` | `premiereChannelType="stereo"`, a unique component ID, and the common original-file reference |
| `clipitem/sourcetrack` | `mediatype=audio`, `trackindex=1` for L and `2` for R |
| After all items in each `track` | `enabled=TRUE`, `locked=FALSE`, then `outputchannelindex=1` for L or `2` for R |

The order matters to the generated profile: never prepend `outputchannelindex` before the clip items. Apply identical source-time fades to both components. Do not double the timeline gain; the components route different source channels to different outputs.

For edit number `i`, each of the three clip items must contain this complete reciprocal link set:

| Linked member | `mediatype` | `trackindex` | `clipindex` | `groupindex` |
|---|---|---|---|---|
| Video instance ID | `video` | 1 | `i` | Omit |
| Left component instance ID | `audio` | 1 | `i` | 1 |
| Right component instance ID | `audio` | 2 | `i` | 1 |

This profile follows a [Premiere-exported XML example](https://community.adobe.com/questions-729/fcpxml-shows-video-small-when-exported-in-adobe-premiere-pro-1413229). A Windows/Premiere 2026 import was confirmed working after a single-track version imported with an empty audio timeline. The successful revision changed channel-component metadata, links, outputs and track-child order together; that test does not isolate one tag as the sole cause. Treat this as a tested compatibility profile, not proof of identical behavior in every Premiere version or operating system. Reuse a known-good destination profile and test an initial sequence before batch generation.

The authoring OS is not a demonstrated cause of that failure. Host differences can affect file URLs, codecs, plugins and importer versions, but do not attribute missing timeline audio to macOS versus Windows without a controlled comparison. See Apple's [format element catalog](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Elements/Elements.html) for the base format; the Premiere attributes above are importer-specific.

## Editorial hygiene before serialization

An acoustically safe edge does not prove that the selected take is clean. Before turning an EDL into XML:

1. Map every proposed range to its transcript words and all VAD intervals inside it.
2. Flag internal non-speech gaps of at least 750 ms inside an intended continuous sentence, unexplained gaps of at least 1.2 s anywhere, short tokens whose ASR duration exceeds 1 s, and multiple speech islands where one fluent delivery is expected.
3. Search the selected range and at least 1 second on each side for laughter, countdowns, off-camera direction, resets, false starts and abandoned words.
4. Listen to or visually inspect every flag. VAD distinguishes energy from silence; it does not distinguish the intended line from laughter or backstage speech.
5. Reject, split or replace contaminated ranges. Do not let acoustic padding pull excluded material back into the edit.
6. Review the first/last retained words and the excluded neighbors again after adjusting edges, then read through each joined sentence. Check opening/trailing pauses as well as internal gaps. Do not drop valid teaching content merely to satisfy a silence threshold; reconsider the boundary, take or documented pacing choice.
7. For XML-only work, audition source ranges directly in the normal mode. An explicitly user-authorized transcript + VAD + PCM workflow may proceed with evidence-based review and its stated limitations. Record editorial analysis, actual audition and Premiere import as separate checks; structural success does not establish the other two.

Encode Scale and centered Position as a video `filter` with Basic Motion. Add Rotation only when verified:

```xml
<effect id="basicmotion">
  <name>Basic Motion</name>
  <effectid>basic</effectid>
  <effectcategory>motion</effectcategory>
  <effecttype>motion</effecttype>
  <mediatype>video</mediatype>
  <parameter>
    <parameterid>scale</parameterid>
    <name>Scale</name>
    <value>50</value>
  </parameter>
  <parameter>
    <parameterid>center</parameterid>
    <name>Center</name>
    <value><horiz>0</horiz><vert>0</vert></value>
  </parameter>
</effect>
```

Scale `50` above is illustrative. Use the resolved output contract and calculated framing. Rotation remains source-dependent and must be omitted when the tested display-raster profile already imports upright.

## Reusable generator and evidence contract

Use [the Premiere XML generator](../helpers/premiere_xml.py) for one original interleaved stereo source per sequence. It supports progressive square-pixel CFR at integer rates or `24000/1001`, `30000/1001`, `60000/1001`, with sequence and source at the same rate. It does not infer orientation, audition media, select words or prove Premiere import. Mono/surround, mixed rates, VFR, non-square pixels and custom rotation/effects need a separately validated extension.

Pass `--edl`, `--inventory`, `--hygiene`, `--output`; add `--width 1920 --height 1080 --framing fit` for an explicitly requested 1080p landscape delivery. With neither dimension supplied, the helper preserves the verified source display raster. Pass both dimensions together. `--name` and `--version` determine versioned identity alongside input content. The helper never overwrites source media.

The inventory's `sources` array contains `source`, original `path`, exact `fps`, `source_frames`, `coded_width`, `coded_height`, `audio_channels=2`, `sample_rate`, `audio_depth` (default 16) and `orientation_verified=true`. Include verified `display_width`/`display_height` when different from coded dimensions. For rotated media, also set `rotation` and `display_raster_import_verified=true` only after a destination import proves the upright interpretation. Record unsupported properties accurately rather than omitting them to bypass checks.

Every protected EDL range needs `source`, `start`, `end`, `context_review.status=passed` and `cut_safety` for both edges. Use `context_review` to retain first/last kept words, excluded neighbors and review method. Review the actual quantized frame context before setting `passed`. Optional `xml_frames.in/out` specify independently reviewed integer source frames within one frame of the EDL edge; larger changes require updating and reviewing the EDL first. The frame values become the effective cut and must be reflected in editorial review. Every interior edge must have a measured `non_speech_interval` covering its **whole** one-frame fade, not merely a `room_ms` estimate. Example at 25 fps:

```json
{
  "ranges": [{
    "source": "lesson",
    "start": 1.04,
    "end": 3.96,
    "context_review": {"status": "passed", "method": "asr_vad_pcm"},
    "cut_safety": {
      "start": {"status": "safe", "non_speech_interval": [1.0, 1.2]},
      "end": {"status": "safe", "non_speech_interval": [3.84, 4.0]}
    }
  }]
}
```

The corresponding fades cover frames `26..27` and `98..99`, wholly inside those supplied non-speech intervals. At a true absolute source endpoint, a fade may be omitted if speech reaches it. Evidence declarations are inputs to the serializer, not measurements performed by it.

The hygiene report must have `status=ok`, `ranges=N` and exactly N checks with `status=clean` or `approved_after_review`. Keep the review evidence in the project; those labels do not claim audition.

After writing, the generator re-parses and independently validates the serialized XML. `--validate <xml>` runs the structural checks on an existing file and reports `verification=structural_only`. The generation report includes XML SHA-256, compatibility-profile SHA-256 and the resolved contract. Preserve that report in the user's verification directory.

For a requested first-import-then-batch workflow, create the initial XML without `--batch`, perform the authorized import test and record `status=passed`, `checked_by`, `profile_sha256`, `xml_path`, `xml_sha256`, plus only the checks actually confirmed. A human user's confirmation is valid evidence; attribute it to the user. Generate later files with `--batch --first-import-qc <record.json>`. The helper requires the same profile and an unchanged initial XML. Changes to rate, raster/framing, audio representation or importer behavior require another representative import. Different source profiles cannot inherit that record silently.

Maintain the `PROFILE` version in the helper: bump it when changing serialized channel representation, links or timing behavior. Record the destination Premiere/OS version when known; a profile hash does not establish compatibility with a different importer.

Keep prior failed XML versions separate from the current delivery, preserving them recoverably. Do not package them with approved imports. A batch manifest should identify current XMLs, source fingerprints, durations and verification coverage.

## Validation gate

Do not deliver an XML until all checks pass:

1. Parse the serialized file with `xmllint --noout` or an equivalent XML parser, then run the profile validator. Well-formed syntax alone is insufficient.
2. Require root `xmeml` version 5 and exactly one sequence.
3. For N stereo EDL ranges, require N video items, N left component items and N right component items (2N audio items total). Require one logical stereo track after Premiere import; do not confuse its two XML components with two Mono timeline tracks.
4. Require the first timeline start at zero, no accidental gaps/overlaps, and `end-start == out-in` for every clip.
5. Require every video/L/R set to have identical timing, unique IDs and complete reciprocal links to all three members. Require each link's `clipindex` to equal the real 1-based position of that clip in its component track and its `trackindex` to resolve to that member.
6. Require every file reference to resolve to one full definition and to point at the intended original filename.
7. Require source duration to be greater than or equal to every `out`.
8. Require audio keyframes on both L/R components to equal `[(in,0), (in+1,1), (out-1,1), (out,0)]` for every faded internal clip, with conditional omission at protected absolute endpoints.
9. Require the sequence raster to match the delivery contract and every video clip to contain exactly one Basic Motion effect with the calculated/requested Scale and centered Position. Require Rotation only when a Premiere-tested source profile calls for it; otherwise require it to be absent.
10. Require file sample characteristics to match the verified display raster for metadata-rotated footage.
11. For interleaved stereo, require the complete exploded-stereo profile above: sequence attribute, 2 outputs/groups, component track attributes, Stereo clip attributes, source indices 1/2 and metadata after all clip items. Require the full source definition to declare its sample rate/depth, `layout=stereo`, 2 channels, left/source 1 and right/source 2.
12. Require the declared frame rate to match the delivery contract.
13. Run editorial hygiene and context review on every range using the agreed verification mode. Structural XML validation and edge safety do not detect all laughter, backstage material, false starts or long pauses inside a selected range.
14. Perform Premiere import testing to the user's requested coverage. For the initial sequence, inspect first/middle/last cuts, upright orientation, requested framing, populated stereo audio, linked A/V and fades; verify Stereo in `Modify > Audio Channels` and L/R meter activity when accessible. Record the actual checker and confirmed observations. A user confirmation can establish successful import, but does not authorize claiming personally inspected dialogs/meters. In an approved first-import-then-batch workflow, later files using the frozen profile receive structural validation; report individual imports as unperformed unless they occurred. Do not manually edit the Premiere timeline when its role is only import testing.

When comparing against a rendered preview, expect tiny duration differences from frame/container quantization. Treat missing words, clipped phonemes, shifted fades, muted tails, gaps or overlaps as failures; do not dismiss them as XML quirks.
