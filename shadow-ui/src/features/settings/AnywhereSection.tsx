import { useEffect, useState } from "react";
import { getSelectionService, setSelectionService, type SelectionService } from "@/lib/api";
import { Note, Row, Toggle } from "./controls";

export default function AnywhereSection() {
  const [service, setService] = useState<SelectionService | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getSelectionService().then(setService).catch((e: Error) => setError(e.message));
  }, []);

  async function change(on: boolean) {
    try {
      setService(await setSelectionService(on));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (!service) return error ? <div className="text-xs text-danger">{error}</div> : <div className="shimmer text-sm">Loading</div>;
  if (!service.supported) return <Note>Asking from any app works only on a Mac for now.</Note>;

  return (
    <div>
      <Row
        label="Ask Shadow in every app"
        description="Adds Ask Shadow to the Mac's Services menu, with the shortcut Control Option S."
      >
        <Toggle checked={service.installed} onChange={change} label="Ask Shadow in every app" />
      </Row>
      {error && <div className="mt-2 text-xs text-danger">{error}</div>}
      {service.warning && <div className="mt-2 text-xs text-danger">{service.warning}</div>}
      <Note>
        Select text in any app and press Control Option S, or right-click it and pick Services, then Ask Shadow. Shadow
        opens with that text, and you choose to explain, rewrite, reply or summarize. It goes to the model you have
        picked, with no tools and no web search. If an app doesn't react, quit and reopen it once, or check the shortcut
        in System Settings, Keyboard, Keyboard Shortcuts, Services.
      </Note>
    </div>
  );
}
