/* What the brain adds to a message for each attached file or folder. In the
   text itself, so a re-run or an edit keeps it; the bubble shows chips. Kept
   in step with shadow-brain/attached.py. */
const LINE = /\n*\[Attached (file|folder): ([^[\]\n]+)\]/g;

export interface AttachedFile {
  path: string;
  name: string;
  folder: boolean;
}

export function splitFiles(content: string): { text: string; files: AttachedFile[] } {
  const files = [...content.matchAll(LINE)].map((m) => ({ path: m[2], name: m[2].split("/").pop() ?? m[2], folder: m[1] === "folder" }));
  return { text: files.length ? content.replace(LINE, "").trim() : content, files };
}

/** One thing to attach: a file, or a folder as its files with their place in it. */
export interface Picked {
  name: string;
  folder: boolean;
  files: { path: string; file: File }[];
}

const HIDDEN = new Set(["node_modules", "__pycache__", "venv"]);
const kept = (path: string) => !path.split("/").some((p) => p.startsWith(".") || HIDDEN.has(p));

/** A folder chosen in the file dialog arrives as loose files that know their path. */
export function fromFolderInput(list: Iterable<File>): Picked[] {
  const folders = new Map<string, Picked>();
  for (const file of list) {
    const path = file.webkitRelativePath || file.name;
    if (!kept(path)) continue;
    const name = path.split("/")[0];
    const folder = folders.get(name) ?? { name, folder: true, files: [] };
    folder.files.push({ path, file });
    folders.set(name, folder);
  }
  return [...folders.values()];
}

function entries(folder: FileSystemDirectoryEntry): Promise<FileSystemEntry[]> {
  const reader = folder.createReader();
  const all: FileSystemEntry[] = [];
  return new Promise((resolve, reject) => {
    // Chrome hands over at most 100 at a time, until it hands over none.
    const next = () => reader.readEntries((some) => (some.length ? (all.push(...some), next()) : resolve(all)), reject);
    next();
  });
}

async function walk(entry: FileSystemEntry, path: string, into: Picked, limit: number): Promise<void> {
  if (!kept(path) || into.files.length > limit) return;
  if (entry.isFile) {
    const file = await new Promise<File>((resolve, reject) => (entry as FileSystemFileEntry).file(resolve, reject));
    into.files.push({ path, file });
    return;
  }
  for (const child of await entries(entry as FileSystemDirectoryEntry)) await walk(child, `${path}/${child.name}`, into, limit);
}

/** What was dropped: loose files, and folders with everything inside them. The
    entries must be taken before the first await, or the browser empties them. */
export async function fromDrop(data: DataTransfer, limit: number): Promise<{ files: File[]; folders: Picked[] }> {
  const dropped = [...data.items].filter((i) => i.kind === "file").map((i) => i.webkitGetAsEntry?.() ?? null);
  const loose = [...data.files];
  if (!dropped.some((e) => e?.isDirectory)) return { files: loose, folders: [] };
  const names = new Set(dropped.filter((e) => e?.isDirectory).map((e) => e!.name));
  const folders: Picked[] = [];
  for (const entry of dropped) {
    if (!entry?.isDirectory) continue;
    const folder: Picked = { name: entry.name, folder: true, files: [] };
    await walk(entry, entry.name, folder, limit);
    folders.push(folder);
  }
  return { files: loose.filter((f) => !names.has(f.name)), folders };
}
