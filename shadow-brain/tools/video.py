"""Watching a video on this computer.

What the file says about itself comes first (length, size, camera, when and
where it was filmed, chapters), then the soundtrack read as frequencies, then
frames seen by a small vision model. Frames are taken every 2-5 seconds:
closer together where the picture moves or the sound jumps, further apart
where nothing happens. Nothing leaves the machine.

The soundtrack is never transcribed. Whisper is heavy and worst on the
accents Shadow's users have, so the audio is judged by its spectrum alone:
quiet, speech-like or music and steady sound, and where it gets loud.
"""

import io
import os
import re
from datetime import datetime

import numpy as np

from tools.files import _safe_path

VISION_MODEL = "qwen3.5:2b"
MIN_GAP, MAX_GAP = 2.0, 5.0
MAX_FRAMES = 90
PROBE_EVERY = 0.5
# Mean change of a 64x36 grey frame per second at which frames come every MIN_GAP.
# Measured roughly: a still camera ~0.005, a walk with a phone ~0.05, fast cuts 0.2+.
FAST = 0.06
CUT = 0.25
LOUD_JUMP_DB = 12
# Past this, only keyframes are decoded: a long film decoded whole takes minutes.
KEYFRAMES_ONLY_AFTER = 600
FRAME_SIDE = 448
TEXT_SIDE = 1280
MAX_TEXT_LINES = 12
MIN_TEXT_CONFIDENCE = 0.5
AUDIO_RATE = 8000
SILENT_DB = -45
MAX_AUDIO_LINES = 30
VIDEO_EXTENSIONS = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".3gp")

# The previous frame's caption was in the request once, to say what changed:
# the 2B copied it word for word for three frames while the screen changed.
CAPTION_PROMPT = ("You describe one frame from a video in one plain sentence of at most 30 words: who or what "
                  "is in it and what is happening. Never guess names or places you can't see.")


def stamp(seconds: float) -> str:
    seconds = int(seconds)
    h, rest = divmod(seconds, 3600)
    return f"{h}:{rest // 60:02d}:{rest % 60:02d}" if h else f"{rest // 60}:{rest % 60:02d}"


def target_gap(velocity: float, stretch: float = 1.0) -> float:
    """MAX_GAP when nothing moves, MIN_GAP from FAST up."""
    return (MAX_GAP - (MAX_GAP - MIN_GAP) * min(1.0, velocity / FAST)) * stretch


def stretch_for(duration: float | None) -> float:
    """Widens every gap evenly when even all-MIN_GAP frames would pass MAX_FRAMES."""
    return max(1.0, (duration or 0) / (MAX_FRAMES * MIN_GAP))


# --- what the file says about itself -------------------------------------

def _iso6709(value: str) -> str | None:
    m = re.match(r"([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)", value or "")
    return f"{float(m[1]):.4f}, {float(m[2]):.4f}" if m else None


def _local_time(value: str) -> str | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    except (ValueError, AttributeError):
        return None


def describe_container(container) -> dict:
    tags = {k.lower(): v for k, v in (container.metadata or {}).items()}
    pick = lambda *keys: next((tags[k] for k in keys if tags.get(k)), None)
    info = {
        "duration": container.duration / 1_000_000 if container.duration else None,
        "made_by": " ".join(x for x in (pick("com.apple.quicktime.make", "make"),
                                        pick("com.apple.quicktime.model", "model")) if x) or None,
        "software": pick("com.apple.quicktime.software", "software", "encoder"),
        "filmed": _local_time(pick("com.apple.quicktime.creationdate", "creation_time", "date") or ""),
        "place": _iso6709(pick("com.apple.quicktime.location.iso6709", "location", "location-eng") or ""),
        "title": pick("title", "com.apple.quicktime.title"),
        "comment": pick("comment", "description", "com.apple.quicktime.description"),
        "chapters": [(c["start"] * c["time_base"], (c.get("metadata") or {}).get("title", ""))
                     for c in container.chapters()] if hasattr(container, "chapters") else [],
        "audio": [], "subtitles": [],
    }
    for s in container.streams:
        lang = (s.metadata or {}).get("language")
        lang = lang if lang and lang != "und" else None
        if s.type == "video" and "video" not in info:
            info["video"] = {"codec": s.codec_context.name, "width": s.codec_context.width,
                             "height": s.codec_context.height,
                             "fps": float(s.average_rate) if s.average_rate else None}
        elif s.type == "audio":
            info["audio"].append(" ".join(x for x in (s.codec_context.name, s.codec_context.layout.name, lang) if x))
        elif s.type == "subtitle":
            info["subtitles"].append(lang or "unlabelled")
    return info


# --- the soundtrack, as frequencies ---------------------------------------

def audio_seconds(path: str) -> list[dict]:
    """One entry a second: loudness and a rough kind of sound."""
    import av
    with av.open(path) as container:
        if not container.streams.audio:
            return []
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="s16", layout="mono", rate=AUDIO_RATE)
        chunks = [f.to_ndarray().ravel() for frame in container.decode(stream) for f in resampler.resample(frame)]
        chunks += [f.to_ndarray().ravel() for f in resampler.resample(None)]
    if not chunks:
        return []
    samples = np.concatenate(chunks).astype(np.float32) / 32768
    return [classify_second(samples, i) for i in range(0, len(samples) - AUDIO_RATE // 2, AUDIO_RATE)]


def classify_second(samples: np.ndarray, start: int) -> dict:
    """The second at start, heard with a second either side.

    Speech rises and falls a syllable at a time, 2-8 times a second, at no
    fixed rate; a beat keeps one rate, and a held note or hum barely moves.
    Measured on two voices against held chords and beats at 90-174 bpm: speech
    puts 0.4-0.8 of its loudness swings in 2-8 Hz with no two rates above 0.6
    of it; beats put 0.62-0.94 in two. shortcut: singing counts as
    speech-like, and real music was never measured; a small trained audio
    classifier is the upgrade."""
    second = samples[start:start + AUDIO_RATE]
    db = float(20 * np.log10(np.sqrt(np.mean(second ** 2)) + 1e-9))
    if db < SILENT_DB:
        return {"db": db, "kind": "quiet"}
    x = samples[max(0, start - AUDIO_RATE):start + 2 * AUDIO_RATE]
    hop = AUDIO_RATE // 50
    loudness = np.log(np.sum(x[: len(x) // hop * hop].reshape(-1, hop) ** 2, axis=1) + 1e-9)
    swings = np.abs(np.fft.rfft((loudness - loudness.mean()) * np.hanning(len(loudness)))) ** 2
    rates = np.fft.rfftfreq(len(loudness), 1 / 50)
    syllabic = swings[(rates >= 2) & (rates <= 8)]
    share = syllabic.sum() / (swings[rates >= 0.5].sum() + 1e-12)
    steady_rate = np.sort(syllabic)[-2:].sum() / (syllabic.sum() + 1e-12)
    kind = "speech-like" if share >= 0.4 and steady_rate < 0.6 else "music or steady sound"
    return {"db": db, "kind": kind}


def summarize_audio(seconds: list[dict]) -> list[str]:
    """At most about MAX_AUDIO_LINES ranges: a long video is judged a window at a time."""
    if not seconds:
        return []
    window = max(1, len(seconds) // MAX_AUDIO_LINES)
    kinds = []
    for i in range(0, len(seconds), window):
        part = [s["kind"] for s in seconds[i:i + window]]
        kinds.append(max(set(part), key=part.count))
    lines, start = [], 0
    for i in range(1, len(kinds) + 1):
        if i == len(kinds) or kinds[i] != kinds[start]:
            if i - start >= 2 or window > 1 or i == len(kinds):
                lines.append(f"{stamp(start * window)}-{stamp(min(i * window, len(seconds)))} {kinds[start]}")
            start = i
    loudest = max(range(len(seconds)), key=lambda i: seconds[i]["db"])
    if seconds[loudest]["kind"] != "quiet":
        lines.append(f"loudest at {stamp(loudest)}")
    return lines


def loud_jumps(seconds: list[dict]) -> set[int]:
    return {i for i in range(1, len(seconds)) if abs(seconds[i]["db"] - seconds[i - 1]["db"]) >= LOUD_JUMP_DB}


# --- the picture ----------------------------------------------------------

def sample_frames(path: str, duration: float | None, jumps: set[int] = frozenset()) -> list[tuple]:
    """(time, small PIL image, text read off it or None) for each frame worth looking at."""
    import av
    stretch = stretch_for(duration)
    picked, last_probe, last_grey, velocity = [], None, None, 0.0
    last_pick = -1e9
    with av.open(path) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        if (duration or 0) > KEYFRAMES_ONLY_AFTER:
            stream.codec_context.skip_frame = "NONKEY"
        frame = None
        for frame in container.decode(stream):
            t = frame.time or 0.0
            if last_probe is not None and t - last_probe < PROBE_EVERY:
                continue
            grey = frame.to_ndarray(format="gray", width=64, height=36).astype(np.float32) / 255
            change = float(np.abs(grey - last_grey).mean()) if last_grey is not None else 0.0
            dt = max(t - last_probe, 1e-3) if last_probe is not None else 1.0
            velocity = 0.5 * velocity + 0.5 * change / dt
            if change >= CUT or int(t) in jumps:
                velocity = max(velocity, FAST)
            last_probe, last_grey = t, grey
            if t - last_pick >= target_gap(velocity, stretch):
                picked.append((t, *_look(frame)))
                last_pick = t
                if len(picked) >= MAX_FRAMES:
                    break
        if frame is not None and len(picked) < MAX_FRAMES and (frame.time or 0) - last_pick >= MIN_GAP:
            picked.append((frame.time or 0.0, *_look(frame)))
    return picked


def _look(frame):
    """The frame small, for the vision model, and its text read at full size."""
    image = frame.to_image()
    if frame.rotation:
        image = image.rotate(frame.rotation, expand=True)
    image.thumbnail((TEXT_SIDE, TEXT_SIDE))
    text = read_text(image)
    image.thumbnail((FRAME_SIDE, FRAME_SIDE))
    return image, text


def read_text(image, limit: int = MAX_TEXT_LINES) -> list[str] | None:
    """The text on a frame, read by the Mac's own text reader (Vision), which
    read "ai.shdw.co.in" where the 2B saw "alashdw.co.in". The biggest
    `limit` confident lines, top to bottom; not only big ones, since that
    link was as small as the app's labels. None where there is no reader.
    shortcut: Mac only; RapidOCR works elsewhere but brings OpenCV, whose own
    copy of ffmpeg's libraries clashes with PyAV's in one process."""
    try:
        import Vision
        from Foundation import NSData
    except ImportError:
        return None
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=90)
    data = buffer.getvalue()
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setUsesLanguageCorrection_(False)  # a link or a name isn't a dictionary word
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(
        NSData.dataWithBytes_length_(data, len(data)), None)
    ok, error = handler.performRequests_error_([request], None)
    if not ok:
        print(f"[video] the text reader failed on a frame: {error}")
        return None
    lines = [(o.boundingBox(), o.topCandidates_(1)[0]) for o in request.results() or []]
    lines = [(box, c) for box, c in lines if c.confidence() >= MIN_TEXT_CONFIDENCE and len(c.string().strip()) > 1]
    biggest = sorted(lines, key=lambda line: -line[0].size.height)[:limit]
    return [c.string().strip() for box, c in sorted(biggest, key=lambda line: -line[0].origin.y)]


def installed_name(names) -> str | None:
    """VISION_MODEL as Ollama has it: a quantised tag like qwen3.5:2b-q4_K_M counts."""
    return next((n for n in names if n == VISION_MODEL or n.startswith(VISION_MODEL + "-")), None)


def vision_model() -> str | None:
    from providers import ollama_client
    return installed_name(m.model for m in ollama_client().list().models)


def caption(model: str, image, when: float, context: str, text: list[str] | None) -> str:
    from providers import keep_alive, make_room, ollama_client, ollama_options
    from safety import watched
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=80)
    ask = f"{context}\nFrame at {stamp(when)}."
    if text:
        ask += (" The text on this frame, read exactly by a text reader: " + " | ".join(text)
                + ". Quote text only from this, never by reading the picture yourself.")
    make_room(model)
    with watched():
        reply = ollama_client().chat(
            model=model, think=False, keep_alive=keep_alive(),
            options={**ollama_options(0), "num_predict": 60},
            messages=[{"role": "system", "content": CAPTION_PROMPT},
                      {"role": "user", "content": ask, "images": [buffer.getvalue()]}])
    return " ".join(reply.message.content.split())


def timeline(seen: list[tuple[float, str, list[str] | None]]) -> list[str]:
    """A still scene seen five times is one line, not five, and text still on
    screen from the frame before isn't repeated."""
    lines, shown = [], None
    for i, (t, words, text) in enumerate(seen):
        if lines and words == seen[i - 1][1] and text == seen[i - 1][2]:
            start = lines[-1].split(" ", 1)[0].split("-")[0]
            lines[-1] = f"{start}-{stamp(t)} " + lines[-1].split(" ", 1)[1]
            continue
        line = f"{stamp(t)} {words}"
        if text and text != shown:
            line += "\n  On screen: " + " | ".join(f'"{x}"' for x in text)
        shown = text or shown
        lines.append(line)
    return lines


# --- the tool -------------------------------------------------------------

def heading(name: str, info: dict) -> list[str]:
    lines = [f"Video: {name}"]
    v = info.get("video") or {}
    shape = [stamp(info["duration"]) if info.get("duration") else "length unknown"]
    if v:
        shape.append(f"{v['width']}x{v['height']}" + (f" at {v['fps']:.0f} fps" if v.get("fps") else ""))
        shape.append(v["codec"])
    lines.append("Length " + ", ".join(shape))
    made = [f"filmed {info['filmed']}" if info.get("filmed") else None,
            f"on {info['made_by']}" if info.get("made_by") else None,
            f"at {info['place']} (latitude, longitude)" if info.get("place") else None]
    if any(made):
        lines.append(" ".join(x for x in made if x).capitalize())
    for key in ("title", "comment", "software"):
        if info.get(key):
            lines.append(f"{key.capitalize()}: {info[key]}")
    lines.append("Audio: " + ("; ".join(info["audio"]) if info["audio"] else "none"))
    if info["subtitles"]:
        lines.append("Subtitle tracks: " + ", ".join(info["subtitles"]))
    if info["chapters"]:
        lines.append("Chapters: " + "; ".join(f"{stamp(float(s))} {t}".strip() for s, t in info["chapters"]))
    return lines


def probe(path: str) -> dict:
    """What the file says about itself; ValueError, in words, when it isn't a video."""
    import av
    try:
        with av.open(path) as container:
            info = describe_container(container)
    except av.FFmpegError as e:
        # The reason names the file's full path on disk, so it goes to the log, not to the person.
        print(f"[video] couldn't open {path}: {e}")
        raise ValueError("couldn't be opened as a video. It may be damaged, or in a format Shadow can't read.") from e
    if "video" not in info:
        raise ValueError(f"has no picture in it, only {', '.join(info['audio']) or 'nothing'}.")
    return info


def _find(path: str, session: dict | None) -> tuple[str, str]:
    """(full path, name to show): a video attached in this chat, by the file
    POST /videos gave it or by its own name (the 4B used the name), else a
    workspace path."""
    from storage import attached_videos, video_path
    session = session if isinstance(session, dict) else {}
    aid, chat, wanted = session.get("aid"), session.get("chat"), os.path.basename(path)
    for v in reversed(attached_videos(chat, aid) if chat else []):
        if wanted in (v["file"], v["name"]) and (found := video_path(v["file"], aid)):
            return found, v["name"]
    if found := video_path(wanted, aid):
        return found, wanted
    return _safe_path(path), wanted


def watch_video(path: str, session: dict | None = None) -> str:
    full, name = _find(path, session)
    if not os.path.isfile(full):
        return (f"Error: there is no file at {path}. Use find_files to look for it by name. If only other "
                "videos turn up, tell the user which ones you found instead of describing one of them.")
    try:
        info = probe(full)
    except ValueError as e:
        return f"Error: {path} {e}"

    model = vision_model()
    if not model:
        return (f"Error: the small vision model ({VISION_MODEL}) isn't downloaded, so Shadow can't look at "
                f"the frames. Tell the user to download it with: ollama pull {VISION_MODEL}")

    sound = audio_seconds(full)
    frames = sample_frames(full, info["duration"], loud_jumps(sound))
    context = " ".join(x for x in (f"Filmed on {info['made_by']}." if info.get("made_by") else "",
                                   f"Titled \"{info['title']}\"." if info.get("title") else "") if x)
    seen = [(when, caption(model, image, when, context, text), text) for when, image, text in frames]

    lines = heading(name, info)
    if sound:
        lines.append("Sound, judged by its frequencies (not transcribed, so words aren't known): "
                     + "; ".join(summarize_audio(sound)))
    gaps = "every 2-5 seconds" if stretch_for(info["duration"]) == 1 else "spread evenly over this long video"
    exact = ("text after \"On screen\" was read by this computer's text reader: trust it over the "
             "description, though symbols it doesn't know, like ₹, can come out as 2 or 7"
             if any(text is not None for _, _, text in frames) else "any text read from the frames can be wrong")
    lines += ["", f"What is seen ({len(frames)} frames, {gaps}, closer together where more happens; described "
              f"by a small model, so details can be wrong; {exact}):"]
    lines += timeline(seen)
    return "\n".join(lines)
