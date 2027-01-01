"""watch_video: frames every 2-5 seconds, closer where the picture moves, the
sound judged by frequency rather than transcribed, and the file's own
metadata at the top. The vision model is faked; the video is made here."""
import os

import av
import numpy as np
import pytest

from router.classifier import display_tools
from tools import files, video
from tools.registry import call_tool

RATE = 10


def make_video(path, still=10, moving=10):
    rng = np.random.default_rng(0)
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4", rate=RATE)
        stream.width = stream.height = 64
        stream.pix_fmt = "yuv420p"
        grey = np.full((64, 64, 3), 128, np.uint8)
        for i in range((still + moving) * RATE):
            image = grey if i < still * RATE else rng.integers(0, 255, (64, 64, 3), np.uint8)
            for packet in stream.encode(av.VideoFrame.from_ndarray(image, format="rgb24")):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "get_workspace", lambda: str(tmp_path))
    return tmp_path


def test_frames_come_slower_when_still_and_faster_when_moving(tmp_path):
    make_video(tmp_path / "clip.mp4")
    times = [t for t, *_ in video.sample_frames(str(tmp_path / "clip.mp4"), 20)]
    gaps = np.diff(times)
    assert all(video.MIN_GAP - 0.01 <= g <= video.MAX_GAP + video.PROBE_EVERY for g in gaps)
    still = [g for t, g in zip(times, gaps) if t < 9]
    moving = [g for t, g in zip(times, gaps) if t >= 11]
    assert min(still) >= 4.5 and max(moving) <= 2.5


def test_a_long_video_spreads_its_frames_within_the_budget():
    assert video.stretch_for(60) == 1
    assert video.stretch_for(video.MAX_FRAMES * video.MIN_GAP * 3) == 3


def sound(kind, seconds=3):
    t = np.arange(seconds * video.AUDIO_RATE) / video.AUDIO_RATE
    chord = sum(0.1 * np.sin(2 * np.pi * f * t) for f in (261, 329, 392))
    if kind == "silence":
        return np.zeros_like(t)
    if kind == "chord":
        return chord
    if kind == "beat":
        return chord * (0.6 + 0.4 * (np.sin(2 * np.pi * 2 * t) > 0))
    # Syllables of uneven length with uneven gaps, like speech.
    rng, envelope, at = np.random.default_rng(1), np.zeros_like(t), 0.0
    while at < seconds:
        length = rng.uniform(0.08, 0.25)
        envelope[(t >= at) & (t < at + length)] = rng.uniform(0.4, 1)
        at += length + rng.uniform(0.03, 0.15)
    return 0.3 * envelope * np.sin(2 * np.pi * 150 * t) * (1 + np.sin(2 * np.pi * 900 * t))


@pytest.mark.parametrize("kind, heard", [("silence", "quiet"), ("chord", "music or steady sound"),
                                         ("beat", "music or steady sound"), ("speech", "speech-like")])
def test_sound_is_judged_by_its_frequencies(kind, heard):
    assert video.classify_second(sound(kind), video.AUDIO_RATE)["kind"] == heard


def test_a_sudden_loud_moment_is_a_jump():
    seconds = [{"db": -40, "kind": "quiet"}] * 3 + [{"db": -10, "kind": "speech-like"}]
    assert video.loud_jumps(seconds) == {3}


def test_watching_puts_the_metadata_first_and_merges_a_still_scene(workspace, monkeypatch):
    make_video(workspace / "trip.mp4", still=12, moving=0)
    monkeypatch.setattr(video, "vision_model", lambda: "qwen3.5:2b")
    monkeypatch.setattr(video, "caption", lambda *a: "A grey wall.")
    result = call_tool("watch_video", {"path": "trip.mp4"})
    assert result.startswith("Video: trip.mp4\nLength 0:12, 64x64 at 10 fps")
    assert "Audio: none" in result
    assert result.endswith("\n0:00-0:10 A grey wall.")


def test_a_missing_vision_model_says_how_to_get_it(workspace, monkeypatch):
    make_video(workspace / "trip.mp4", still=3, moving=0)
    monkeypatch.setattr(video, "vision_model", lambda: None)
    assert "ollama pull qwen3.5:2b" in call_tool("watch_video", {"path": "trip.mp4"})


def test_a_missing_video_is_not_swapped_for_another(workspace):
    result = call_tool("watch_video", {"path": "shadow-x.mp4"})
    assert "instead of describing one of them" in result


def test_a_video_outside_the_workspace_is_refused(workspace):
    assert call_tool("watch_video", {"path": "../elsewhere.mp4"}).startswith("Error: Path escapes")


def test_a_quantised_tag_counts_as_the_vision_model():
    assert video.installed_name(["qwen3.5:4b", "qwen3.5:2b-q4_K_M"]) == "qwen3.5:2b-q4_K_M"
    assert video.installed_name(["qwen3.5:4b"]) is None


def test_a_video_is_granted_the_tool_but_a_video_link_is_not():
    assert "watch_video" in display_tools("what happens in trip.mov?")
    assert "watch_video" in display_tools("summarize the video I recorded yesterday")
    assert "watch_video" not in display_tools("summarize https://youtube.com/watch?v=abc.mp4")


def _upload(client, path, name="trip.mp4"):
    return client.post(f"/videos?name={name}", content=path.read_bytes())


def test_an_attached_video_is_saved_sent_watched_and_deleted_with_its_chat(client, tmp_path, monkeypatch):
    import storage
    from tests.helpers import quiet_turn
    make_video(tmp_path / "trip.mp4", still=3, moving=0)
    r = _upload(client, tmp_path / "trip.mp4")
    assert r.status_code == 200, r.text
    file = r.json()["file"]
    assert r.json()["seconds"] == pytest.approx(3, abs=0.2)

    monkeypatch.setattr(video, "vision_model", lambda: "qwen3.5:2b")
    monkeypatch.setattr(video, "caption", lambda *a: "A grey wall.")
    fake, _ = quiet_turn(monkeypatch, "It's a grey wall.")
    r = client.post("/chat/stream", json={"conversation_id": "v-1", "message": "",
                                          "videos": [{"file": file, "name": "trip]\nfile x.mp4"}]})
    assert r.status_code == 200, r.text
    first = fake.seen[0]
    sent = [m["content"] for m in first if m["role"] == "user"][-1]
    assert sent == f"What happens in this video?\n\n[Video attached: trip) file x.mp4, file {file}]"
    # Watched before the model's first word, under its own name, so the model never has to name the file.
    assert first[-1]["role"] == "tool" and first[-1]["content"].startswith("Video: trip) file x.mp4\nLength 0:03")
    assert "You already watched the video" in "\n".join(m["content"] for m in first if m["role"] == "system")

    # A later call by the video's own name, as the 4B made, finds the attachment.
    from tools.registry import SESSION_KEY
    session = {"chat": "v-1", "aid": None}
    assert call_tool("watch_video", {"path": "/Users/x/shadow_workspace/trip) file x.mp4",
                                     SESSION_KEY: session}).startswith("Video: trip) file x.mp4")

    assert storage.get_conversation("v-1")["messages"][0]["videos"] == [{"file": file, "name": "trip) file x.mp4"}]
    client.delete("/conversations/v-1")
    assert storage.video_path(file) is None


def test_an_upload_that_isnt_a_video_is_refused_and_not_kept(client, tmp_path):
    import assistants
    (tmp_path / "notes.mp4").write_bytes(b"not a video at all")
    r = _upload(client, tmp_path / "notes.mp4")
    assert r.status_code == 400
    assert r.json()["detail"] == ("trip.mp4 couldn't be opened as a video. It may be damaged, or in a format "
                                  "Shadow can't read.")
    assert _upload(client, tmp_path / "notes.mp4", name="notes.txt").status_code == 400
    assert not os.listdir(assistants.videos_dir())


def test_a_video_upload_is_not_held_to_the_image_size_limit(client, tmp_path, monkeypatch):
    import server
    monkeypatch.setattr(server, "MAX_BODY_BYTES", 10)
    make_video(tmp_path / "trip.mp4", still=2, moving=0)
    assert _upload(client, tmp_path / "trip.mp4").status_code == 200


def test_a_missing_or_anonymous_video_is_refused(client, tmp_path):
    r = client.post("/chat/stream", json={"conversation_id": "v-2", "message": "hi",
                                          "videos": [{"file": "v" + "0" * 32 + ".mp4"}]})
    assert r.status_code == 400 and "Attach it again" in r.json()["detail"]
    make_video(tmp_path / "trip.mp4", still=2, moving=0)
    file = _upload(client, tmp_path / "trip.mp4").json()["file"]
    r = client.post("/chat/stream", json={"conversation_id": "v-3", "message": "hi", "anonymous": True,
                                          "videos": [{"file": file}]})
    assert r.status_code == 400 and "anonymous" in r.json()["detail"]
