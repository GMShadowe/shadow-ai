import type { VideoAttachment } from "@/types";

const EXTENSIONS = /\.(mp4|mov|m4v|mkv|webm|avi|3gp)$/i;

/* Browsers leave the type empty for some containers (an .mkv, an .avi), so
   the extension counts too. The brain checks the file itself either way. */
export function isVideoFile(file: File): boolean {
  return file.type.startsWith("video/") || EXTENSIONS.test(file.name);
}

/* The brain saves each attached video as a line at the end of the message:
   "\n\n[Video attached: <name>, file v<hex>.<ext>]". The bubble shows those
   as chips instead, and they stay in the text so an edit keeps the video. */
const LINE = /\n*\[Video attached: (.*?), file (v[0-9a-f]{32}\.[a-z0-9]+)\]/g;

export function splitVideos(content: string): { text: string; videos: VideoAttachment[] } {
  const videos = [...content.matchAll(LINE)].map((m) => ({ name: m[1], file: m[2] }));
  return { text: videos.length ? content.replace(LINE, "").trim() : content, videos };
}
