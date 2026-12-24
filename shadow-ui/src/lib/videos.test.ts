import { describe, expect, it } from "vitest";
import { isVideoFile, splitVideos } from "./videos";

const FILE = `v${"a1".repeat(16)}.mp4`;

describe("splitVideos", () => {
  it("takes the brain's video lines out of the text", () => {
    const saved = `What happens here?\n\n[Video attached: beach, day 2.mov, file ${FILE}]`;
    expect(splitVideos(saved)).toEqual({ text: "What happens here?", videos: [{ name: "beach, day 2.mov", file: FILE }] });
  });

  it("leaves text alone that only looks similar", () => {
    const typed = "[Video attached: x, file notes.txt]";
    expect(splitVideos(typed)).toEqual({ text: typed, videos: [] });
  });
});

describe("isVideoFile", () => {
  it("knows a video by its type or, when the type is empty, its extension", () => {
    expect(isVideoFile(new File([], "a.bin", { type: "video/mp4" }))).toBe(true);
    expect(isVideoFile(new File([], "clip.MKV"))).toBe(true);
    expect(isVideoFile(new File([], "photo.jpg", { type: "image/jpeg" }))).toBe(false);
  });
});
