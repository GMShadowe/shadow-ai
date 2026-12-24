import { useEffect, useState } from "react";
import { getSelection, type Selection } from "@/lib/api";
import { askedId } from "@/lib/selection";

/* The text the Mac's Ask Shadow menu item opened this page with. */
export function useSelection() {
  const [id] = useState(() => askedId(window.location.search));
  const [selection, setSelection] = useState<Selection | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let gone = false;
    window.history.replaceState(null, "", "/");
    getSelection(id)
      .then((s) => !gone && setSelection(s))
      .catch((e: Error) => !gone && setError(e.message));
    return () => {
      gone = true;
    };
  }, [id]);

  function clear() {
    setSelection(null);
    setError(null);
  }

  return { selection, error, clear };
}
