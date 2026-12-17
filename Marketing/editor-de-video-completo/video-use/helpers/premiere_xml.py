"""Build/validate one-source, same-rate, progressive stereo Premiere FCP 7 XML.

Read references/fcp7-premiere-xml.md for the reviewed EDL/input contract.
This serializer validates structure and supplied evidence, not sound or import.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import uuid
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

PROFILE = "premiere-exploded-stereo-v1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def add(parent, tag, value=None, **attrs):
    child = ET.SubElement(parent, tag, attrs)
    if value is not None:
        child.text = str(value)
    return child


def rate_fields(fps):
    fps = Fraction(str(fps))
    if fps.denominator == 1 and fps > 0:
        return int(fps), "FALSE"
    for base in (24, 30, 60):
        if fps == Fraction(base * 1000, 1001):
            return base, "TRUE"
    raise ValueError("Use an exact integer rate or 24000/1001, 30000/1001, 60000/1001; no VFR")


def rate(parent, fps):
    base, ntsc = rate_fields(fps)
    node = add(parent, "rate")
    add(node, "timebase", base)
    add(node, "ntsc", ntsc)


def raster(parent, width, height, fps):
    rate(parent, fps)
    for key, value in {"width": width, "height": height, "anamorphic": "FALSE",
                       "pixelaspectratio": "square", "fielddominance": "none"}.items():
        add(parent, key, value)


def profile_contract(source, width, height, framing):
    require(source.get("orientation_verified") is True, "Verify source display orientation first")
    require(source["audio_channels"] == 2, "This profile requires interleaved stereo, not mono/surround")
    require(source.get("pixel_aspect_ratio", "1:1") in ("1:1", "1/1", "square"), "Square pixels required")
    require(source.get("field_order", "progressive") == "progressive", "Progressive source required")
    require(source.get("variable_frame_rate", False) is False, "VFR is unsupported; resolve its timing first")
    rate_fields(source["fps"])
    display = [source.get("display_width", source["coded_width"]),
               source.get("display_height", source["coded_height"])]
    coded = [source["coded_width"], source["coded_height"]]
    if display != coded or source.get("rotation", 0):
        require(source.get("display_raster_import_verified") is True,
                "Rotated media requires a verified upright Premiere display-raster profile")
    require(all(isinstance(n, int) and n > 0 for n in display + coded + [width, height]), "Invalid raster")
    require(framing in ("fit", "fill"), "Choose fit or fill")
    require(source["source_frames"] > 0 and source["sample_rate"] > 0, "Invalid source duration/audio rate")
    return {"profile": PROFILE, "fps": str(Fraction(source["fps"])), "display": display,
            "coded": coded, "sequence": [width, height], "framing": framing,
            "rotation": source.get("rotation", 0), "sample_rate": source["sample_rate"],
            "audio_depth": source.get("audio_depth", 16)}


def profile_hash(contract):
    return hashlib.sha256(json.dumps(contract, sort_keys=True).encode("utf-8")).hexdigest()


def frame_index(seconds, fps, end=False):
    value = Fraction(str(seconds)) * fps
    nearest = round(value)
    # Decimal serialization of an exact frame may differ by a tiny fraction.
    if abs(float(value - nearest)) <= 1e-7:
        return nearest
    return math.ceil(value) if end else math.floor(value)


def quantized_ranges(edl, source):
    fps = Fraction(source["fps"])
    duration = source["source_frames"]
    prepared = []
    require(bool(edl.get("ranges")), "Empty EDL")
    require(len({r["source"] for r in edl["ranges"]}) == 1, "One source per sequence required")
    for index, selected in enumerate(edl["ranges"], 1):
        require(selected.get("context_review", {}).get("status") == "passed",
                f"Range {index}: retained/excluded word context must be reviewed after quantization")
        start, end = selected["start"], selected["end"]
        require(math.isfinite(start) and math.isfinite(end) and 0 <= start < end, "Invalid source range")
        require(end <= float(Fraction(duration, 1) / fps) + 1e-9, "Selected range exceeds source duration")
        frames = selected.get("xml_frames", {})
        source_in = frames.get("in", frame_index(start, fps))
        source_out = frames.get("out", frame_index(end, fps, end=True))
        require(isinstance(source_in, int) and isinstance(source_out, int), "XML frames must be integers")
        require(abs(float(Fraction(str(start)) * fps) - source_in) <= 1 + 1e-7 and
                abs(float(Fraction(str(end)) * fps) - source_out) <= 1 + 1e-7,
                "Frame override differs from EDL by more than one frame; update and review the EDL")
        require(0 <= source_in < source_out <= duration, f"Range {index}: source frame bounds exceeded")
        fades = []
        for edge, span, endpoint in (("start", (source_in, source_in + 1), source_in == 0),
                                     ("end", (source_out - 1, source_out), source_out == duration)):
            safety = selected.get("cut_safety", {}).get(edge, {})
            require(safety.get("status") in ("safe", "tight"), f"Range {index}: unreviewed {edge} edge")
            room = safety.get("non_speech_interval")
            covered = room is not None and len(room) == 2 and (
                Fraction(str(room[0])) <= Fraction(span[0], 1) / fps + Fraction(1, 10**9) and
                Fraction(span[1], 1) / fps <= Fraction(str(room[1])) + Fraction(1, 10**9))
            require(covered or endpoint, f"Range {index}: complete {edge} fade lacks non-speech evidence")
            if covered:
                fades.extend(((span[0], 0 if edge == "start" else 1),
                              (span[1], 1 if edge == "start" else 0)))
        require(len({when for when, _ in fades}) == len(fades), "Clip too short for separate fades")
        prepared.append((source_in, source_out, fades))
    return prepared


def motion(clip, scale):
    effect = add(add(clip, "filter"), "effect", id="basicmotion")
    for key, value in {"name": "Basic Motion", "effectid": "basic", "effectcategory": "motion",
                       "effecttype": "motion", "mediatype": "video"}.items():
        add(effect, key, value)
    param = add(effect, "parameter")
    add(param, "parameterid", "scale")
    add(param, "name", "Scale")
    add(param, "value", f"{scale:.9f}".rstrip("0").rstrip("."))
    param = add(effect, "parameter")
    add(param, "parameterid", "center")
    add(param, "name", "Center")
    center = add(param, "value")
    add(center, "horiz", 0)
    add(center, "vert", 0)


def levels(clip, fades):
    effect = add(add(clip, "filter"), "effect")
    for key, value in {"name": "Audio Levels", "effectid": "audiolevels", "effectcategory": "audio",
                       "effecttype": "audio", "mediatype": "audio"}.items():
        add(effect, key, value)
    param = add(effect, "parameter")
    add(param, "parameterid", "level")
    add(param, "name", "Level")
    add(param, "value", 1)
    for when, value in fades:
        frame = add(param, "keyframe")
        add(frame, "when", when)
        add(frame, "value", value)


def build_xml(edl, source, width=None, height=None, framing="fit", name=None, version="v1"):
    width = width if width is not None else source.get("display_width", source["coded_width"])
    height = height if height is not None else source.get("display_height", source["coded_height"])
    contract = profile_contract(source, width, height, framing)
    prepared = quantized_ranges(edl, source)
    scale = (min if framing == "fit" else max)(width / contract["display"][0], height / contract["display"][1]) * 100
    signature = uuid.uuid5(uuid.NAMESPACE_URL, json.dumps({"edl": edl, "source": source,
        "contract": contract, "version": version, "name": name}, sort_keys=True))
    name = name or f"{edl['ranges'][0]['source']}_{width}x{height}_{version}"
    root = ET.Element("xmeml", version="5")
    project = add(root, "project")
    add(project, "name", name)
    sequence = add(add(project, "children"), "sequence", id=f"sequence-{signature}", explodedTracks="true")
    add(sequence, "uuid", signature)
    add(sequence, "name", name)
    duration = add(sequence, "duration", 0)
    rate(sequence, source["fps"])
    timecode = add(sequence, "timecode")
    rate(timecode, source["fps"])
    for key, value in {"string": "00:00:00:00", "frame": 0, "displayformat": "NDF"}.items():
        add(timecode, key, value)
    media = add(sequence, "media")
    video = add(media, "video")
    raster(add(add(video, "format"), "samplecharacteristics"), width, height, source["fps"])
    video_track = add(video, "track")
    audio = add(media, "audio")
    add(audio, "numOutputChannels", 2)
    sample = add(add(audio, "format"), "samplecharacteristics")
    add(sample, "depth", contract["audio_depth"])
    add(sample, "samplerate", source["sample_rate"])
    outputs = add(audio, "outputs")
    tracks = []
    for channel in (1, 2):
        group = add(outputs, "group")
        for key, value in {"index": channel, "numchannels": 1, "downmix": 0}.items():
            add(group, key, value)
        add(add(group, "channel"), "index", channel)
        tracks.append(add(audio, "track", premiereTrackType="Stereo",
            currentExplodedTrackIndex=str(channel - 1), totalExplodedTrackCount="2"))
    cursor = 0
    file_id = f"file-{signature}"
    for index, (source_in, source_out, fades) in enumerate(prepared, 1):
        ids = [f"clip-{kind}-{signature}-{index}" for kind in ("v", "a1", "a2")]
        members = [("video", video_track, ids[0], 1), ("audio", tracks[0], ids[1], 1),
                   ("audio", tracks[1], ids[2], 2)]
        end = cursor + source_out - source_in
        for kind, track, identity, channel in members:
            attrs = {"id": identity}
            if kind == "audio":
                attrs["premiereChannelType"] = "stereo"
            clip = add(track, "clipitem", **attrs)
            add(clip, "name", Path(source["path"]).name)
            add(clip, "enabled", "TRUE")
            add(clip, "duration", source["source_frames"])
            rate(clip, source["fps"])
            for key, value in {"start": cursor, "end": end, "in": source_in, "out": source_out}.items():
                add(clip, key, value)
            file = add(clip, "file", id=file_id)
            if index == 1 and kind == "video":
                add(file, "name", Path(source["path"]).name)
                add(file, "pathurl", Path(source["path"]).resolve().as_uri())
                rate(file, source["fps"])
                add(file, "duration", source["source_frames"])
                file_media = add(file, "media")
                raster(add(add(file_media, "video"), "samplecharacteristics"), *contract["display"], source["fps"])
                file_audio = add(file_media, "audio")
                file_sample = add(file_audio, "samplecharacteristics")
                add(file_sample, "depth", contract["audio_depth"])
                add(file_sample, "samplerate", source["sample_rate"])
                add(file_audio, "layout", "stereo")
                add(file_audio, "channelcount", 2)
                for label, chan in (("left", 1), ("right", 2)):
                    node = add(file_audio, "audiochannel")
                    add(node, "channellabel", label)
                    add(node, "sourcechannel", chan)
            sourcetrack = add(clip, "sourcetrack")
            add(sourcetrack, "mediatype", kind)
            add(sourcetrack, "trackindex", channel)
            if kind == "video":
                motion(clip, scale)
            else:
                levels(clip, fades)
            for link_kind, _, ref, link_track in members:
                link = add(clip, "link")
                for key, value in {"linkclipref": ref, "mediatype": link_kind,
                                   "trackindex": link_track, "clipindex": index}.items():
                    add(link, key, value)
                if link_kind == "audio":
                    add(link, "groupindex", 1)
        cursor = end
    for channel, track in enumerate(tracks, 1):
        add(track, "enabled", "TRUE")
        add(track, "locked", "FALSE")
        add(track, "outputchannelindex", channel)
    duration.text = str(cursor)
    validate_xml(root)
    return root, contract


def validate_xml(root):
    """Independent structural checks; cannot establish audition/import success."""
    require(root.tag == "xmeml" and root.get("version") == "5", "Expected xmeml version 5")
    sequences = root.findall(".//sequence")
    require(len(sequences) == 1, "Exactly one sequence required")
    sequence = sequences[0]
    require(sequence.get("explodedTracks") == "true", "Missing exploded stereo sequence attribute")
    video_tracks = sequence.findall("media/video/track")
    require(len(video_tracks) == 1, "One video track required")
    video = video_tracks[0].findall("clipitem")
    tracks = sequence.findall("media/audio/track")
    require(len(tracks) == 2, "Two stereo channel-component tracks required")
    audio = [track.findall("clipitem") for track in tracks]
    require(bool(video) and len(video) == len(audio[0]) == len(audio[1]), "Missing video/stereo component items")
    for channel, track in enumerate(tracks):
        require(track.attrib == {"premiereTrackType": "Stereo", "currentExplodedTrackIndex": str(channel),
                                 "totalExplodedTrackCount": "2"}, "Incomplete stereo track profile")
        require([node.tag for node in list(track)[-3:]] == ["enabled", "locked", "outputchannelindex"],
                "Track metadata must follow clip items")
        require(track.findtext("enabled") == "TRUE" and track.findtext("locked") == "FALSE" and
                track.findtext("outputchannelindex") == str(channel + 1), "Invalid track output metadata")
    require(sequence.findtext("media/audio/numOutputChannels") == "2", "Two outputs required")
    groups = sequence.findall("media/audio/outputs/group")
    require([(g.findtext("index"), g.findtext("channel/index"), g.findtext("numchannels"), g.findtext("downmix"))
             for g in groups] == [("1", "1", "1", "0"), ("2", "2", "1", "0")], "Invalid stereo routing")
    definitions = [f for f in root.findall(".//file") if f.find("pathurl") is not None]
    require(len(definitions) == 1, "One full original-file definition required")
    file = definitions[0]
    require(file.findtext("media/audio/layout") == "stereo" and file.findtext("media/audio/channelcount") == "2",
            "Incomplete source stereo declaration")
    require([(a.findtext("channellabel"), a.findtext("sourcechannel")) for a in file.findall("media/audio/audiochannel")]
            == [("left", "1"), ("right", "2")], "Invalid source channel mapping")
    uri = urlsplit(file.findtext("pathurl", ""))
    require(uri.scheme == "file" and uri.path and
            unquote(uri.path).replace("\\", "/").rsplit("/", 1)[-1] == file.findtext("name"), "Invalid original-file URL")
    for field in ("depth", "samplerate"):
        value = file.findtext(f"media/audio/samplecharacteristics/{field}")
        require(value is not None and int(value) > 0 and
                sequence.findtext(f"media/audio/format/samplecharacteristics/{field}") == value,
                "Source/delivery audio characteristics differ")
    all_clips = video + audio[0] + audio[1]
    require(len({c.get("id") for c in all_clips}) == len(all_clips) and all(c.get("id") for c in all_clips), "Duplicate/missing clip IDs")
    # Normalize whitespace so re-parsed pretty-printed XML compares consistently.
    expected_rate = tuple(sequence.findtext(f"rate/{key}") for key in ("timebase", "ntsc"))
    base = int(expected_rate[0])
    require(base > 0 and expected_rate[1] in ("TRUE", "FALSE"), "Invalid frame rate")
    rate_fields(Fraction(base * 1000, 1001) if expected_rate[1] == "TRUE" else base)
    for node in root.findall(".//rate"):
        require(tuple(node.findtext(key) for key in ("timebase", "ntsc")) == expected_rate, "Frame rates differ")
    source_duration = int(file.findtext("duration"))
    seq_sample = sequence.find("media/video/format/samplecharacteristics")
    source_sample = file.find("media/video/samplecharacteristics")
    require(seq_sample is not None and source_sample is not None, "Missing display raster")
    require(all(int(sample.findtext(axis)) > 0 for sample in (seq_sample, source_sample)
                for axis in ("width", "height")), "Invalid display raster")
    ratios = [int(seq_sample.findtext(axis)) / int(source_sample.findtext(axis)) for axis in ("width", "height")]
    valid_scales = [min(ratios) * 100, max(ratios) * 100]
    scales = []
    cursor = 0
    for index, members in enumerate(zip(video, *audio), 1):
        v, left, right = members
        timing = tuple(int(v.findtext(key)) for key in ("start", "end", "in", "out", "duration"))
        start, end, source_in, source_out, duration = timing
        require(start == cursor and end - start == source_out - source_in and
                0 <= source_in < source_out <= duration == source_duration, "Invalid source/timeline timing")
        cursor = end
        expected_links = [(c.get("id"), "video" if j == 0 else "audio", str(1 if j == 0 else j), str(index),
                           None if j == 0 else "1") for j, c in enumerate(members)]
        for j, clip in enumerate(members):
            require(tuple(int(clip.findtext(key)) for key in ("start", "end", "in", "out", "duration")) == timing,
                    "Video/audio timings differ")
            require(clip.find("file").get("id") == file.get("id"), "Unresolved file reference")
            require((clip.findtext("sourcetrack/mediatype"), clip.findtext("sourcetrack/trackindex")) ==
                    ("video" if j == 0 else "audio", str(1 if j == 0 else j)), "Invalid source track")
            require([tuple(link.findtext(key) for key in ("linkclipref", "mediatype", "trackindex", "clipindex", "groupindex"))
                     for link in clip.findall("link")] == expected_links, "Invalid reciprocal A/V links")
        params = v.findall("filter/effect[effectid='basic']/parameter")
        require(len(v.findall("filter/effect[effectid='basic']")) == 1, "Exactly one Basic Motion required")
        values = {p.findtext("parameterid"): p for p in params}
        require(set(values) == {"scale", "center"} and float(values["scale"].findtext("value")) > 0 and
                values["center"].findtext("value/horiz") == values["center"].findtext("value/vert") == "0",
                "Invalid motion parameters")
        scale = float(values["scale"].findtext("value"))
        require(any(math.isclose(scale, expected, abs_tol=1e-7) for expected in valid_scales), "Scale does not fit/fill the display raster")
        scales.append(scale)
        expected_fades = None
        for clip in (left, right):
            require(clip.get("premiereChannelType") == "stereo", "Missing stereo clip attribute")
            parameters = clip.findall("filter/effect[effectid='audiolevels']/parameter[parameterid='level']")
            require(len(parameters) == 1 and parameters[0].findtext("value") == "1", "Invalid audio level effect")
            fades = [(int(k.findtext("when")), float(k.findtext("value"))) for k in parameters[0].findall("keyframe")]
            valid = [(source_in, 0), (source_in + 1, 1), (source_out - 1, 1), (source_out, 0)]
            if source_in == 0 and fades[:2] != valid[:2]:
                valid = valid[2:]
            if source_out == source_duration and fades[-2:] != valid[-2:]:
                valid = valid[:-2]
            require(fades == valid, "Fade times must use protected source-frame coordinates")
            require(expected_fades is None or fades == expected_fades, "Stereo fades differ")
            expected_fades = fades
    require(int(sequence.findtext("duration")) == cursor, "Sequence duration mismatch")
    require(all(math.isclose(scale, scales[0], abs_tol=1e-7) for scale in scales), "Clip framing differs within the sequence")
    raster_node = sequence.find("media/video/format/samplecharacteristics")
    require(int(raster_node.findtext("width")) > 0 and int(raster_node.findtext("height")) > 0, "Invalid sequence raster")
    effective_fps = Fraction(base * 1000, 1001) if expected_rate[1] == "TRUE" else Fraction(base)
    return {"profile": PROFILE, "clips": len(video), "duration_frames": cursor,
            "duration_seconds": float(cursor / effective_fps),
            "verification": "structural_only"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", type=Path)
    parser.add_argument("--edl", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--hygiene", type=Path)
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    parser.add_argument("--framing", choices=("fit", "fill"), default="fit")
    parser.add_argument("--name")
    parser.add_argument("--version", default="v1")
    parser.add_argument("--batch", action="store_true", help="Require an initial import record for this profile")
    parser.add_argument("--first-import-qc", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    try:
        if args.validate:
            print(json.dumps(validate_xml(ET.parse(args.validate).getroot()), ensure_ascii=False))
            return
        require(all((args.edl, args.inventory, args.hygiene, args.output)), "Supply EDL, inventory, hygiene and output paths")
        require((args.width is None) == (args.height is None), "Supply both width and height or neither")
        read = lambda path: json.loads(path.read_text(encoding="utf-8"))
        edl, inventory, hygiene = read(args.edl), read(args.inventory), read(args.hygiene)
        require(hygiene.get("status") == "ok" and hygiene.get("ranges") == len(edl["ranges"]), "Hygiene gate pending")
        require(len(hygiene.get("checks", [])) == len(edl["ranges"]) and
                all(c.get("status") in ("clean", "approved_after_review") for c in hygiene["checks"]), "Unresolved interior flags")
        sources = {r["source"] for r in edl["ranges"]}
        require(len(sources) == 1, "One source per XML required")
        source = next(s for s in inventory["sources"] if s["source"] in sources)
        require(Path(source["path"]).is_file(), "Original media not found")
        require(args.output.resolve() not in {Path(source["path"]).resolve(), args.edl.resolve(),
                 args.inventory.resolve(), args.hygiene.resolve(), args.first_import_qc.resolve() if args.first_import_qc else None},
                "Output cannot overwrite media or evidence inputs")
        require(args.output.suffix.lower() == ".xml", "Output must use the .xml extension")
        root, contract = build_xml(edl, source, args.width, args.height, args.framing, args.name, args.version)
        digest = profile_hash(contract)
        if args.batch:
            require(args.first_import_qc is not None, "Initial Premiere import record required for batch")
            qc = read(args.first_import_qc)
            require(qc.get("status") == "passed" and qc.get("profile_sha256") == digest and qc.get("checked_by"),
                    "Initial import must pass for the same compatibility profile")
            initial = Path(qc["xml_path"])
            require(hashlib.sha256(initial.read_bytes()).hexdigest() == qc.get("xml_sha256"), "Initial imported XML changed")
        ET.indent(root, space="  ")
        document = b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n' + ET.tostring(root, encoding="utf-8") + b"\n"
        report = validate_xml(ET.fromstring(document))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(document)
        report.update({"xml": str(args.output), "xml_sha256": hashlib.sha256(document).hexdigest(),
                       "profile_sha256": digest, "contract": contract})
        print(json.dumps(report, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, OSError, StopIteration, ET.ParseError) as error:
        parser.exit(2, f"XML validation failed: {error}\n")


if __name__ == "__main__":
    main()
