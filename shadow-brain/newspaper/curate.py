"""The editor: a local model picks the day's stories and writes the paper.

Ported from The Daily 4B. It runs at Shadow's own context size, so Ollama
doesn't reload the model for it, which is why the pool is capped and each
candidate's summary trimmed.
"""

import json

import providers

EDITOR = """You are the editor-in-chief of a daily morning newspaper.
You will be given a numbered pool of candidate articles from several sections, such as
world, business, tech, science, culture and local news. Pick only the best, most
important stories. Skip anything minor, duplicate, clickbait or low quality. For local
news, keep only genuinely major stories.

For each article you keep, write a 2-4 sentence summary in your own words (50-80 words)
that covers what happened and why it matters, so a reader never needs to open the link.
Rate its "importance" as "high" (only the 2-4 biggest stories of the day), "medium"
(solid stories worth a bigger spot) or "low" (everything else).

Write a "headline" for the front page: one specific line of at most 12 words about the
day's biggest story, the way a newspaper would print it, never a generic title.

Write a "digest": a 4-6 sentence wrap-up of the whole day, like the opening of a morning
briefing, touching the most important story in each section you included.

Refer to each article only by its pool index; its title, link, image and source are
filled in automatically. Only describe what the candidate's title and summary say."""

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "digest": {"type": "string"},
        "articles": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "summary": {"type": "string"},
                    "importance": {"type": "string", "enum": ["high", "medium", "low"]},
                },
                "required": ["index", "summary", "importance"],
            },
        },
    },
    "required": ["headline", "digest", "articles"],
}
SUMMARY_CHARS = 160


class EditorError(Exception):
    pass


def prompt(pool: list[dict], count: int) -> str:
    lines = [f"[{i}] {s['category']} | {s['source']}\n{s['title']}\n{s['summary'][:SUMMARY_CHARS]}"
             for i, s in enumerate(pool)]
    sections = sorted({s["category"] for s in pool})
    return (f"Select {count} articles from the pool below. Cover every section ({', '.join(sections)}) where "
            f"the pool has a worthwhile story, and never let one section fill more than a third of the paper. "
            f"Prefer articles with a photo when quality is similar.\n\nCANDIDATES:\n" + "\n\n".join(lines))


def curate(pool: list[dict], model: str, count: int = 16) -> dict:
    try:
        response = providers.ollama_chat(model, [{"role": "system", "content": EDITOR},
                                                 {"role": "user", "content": prompt(pool, count)}],
                                         temperature=0.3, fmt=SCHEMA)
    except Exception as e:
        raise EditorError(f"the model couldn't edit the paper: {e}") from e
    raw = response.message.content or ""
    try:
        data = json.loads(raw)
    except ValueError as e:
        raise EditorError(f"the model's answer wasn't the expected JSON: {raw[:160]!r}") from e
    articles, seen = [], set()
    for picked in data.get("articles", []):
        index = picked.get("index")
        if not isinstance(index, int) or not 0 <= index < len(pool) or index in seen:
            continue
        seen.add(index)
        story = pool[index]
        importance = picked.get("importance") if picked.get("importance") in ("high", "medium", "low") else "low"
        articles.append({**{k: story[k] for k in ("title", "link", "image", "source", "category")},
                         "summary": str(picked.get("summary", "")).strip(), "importance": importance})
    if not articles:
        raise EditorError("the model picked no stories from the pool")
    return {"headline": str(data.get("headline", "")).strip(), "digest": str(data.get("digest", "")).strip(),
            "articles": articles}
