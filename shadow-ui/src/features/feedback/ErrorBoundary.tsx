import { Component, type ReactNode } from "react";
import { SmallButton } from "@/features/settings/controls";
import { reportWindowError } from "@/lib/windowErrors";
import FeedbackDialog from "./FeedbackDialog";

interface Props {
  children: ReactNode;
  /** Drawn instead of the usual words, for something as small as one message. */
  instead?: ReactNode;
  /** A new value means something else is shown now, so it is worth drawing again. */
  watch?: unknown;
}

/* Without one, React answers any mistake while drawing by taking the whole window away. */
export default class ErrorBoundary extends Component<Props, { error: Error | null; writing: boolean }> {
  state = { error: null as Error | null, writing: false };

  static getDerivedStateFromError(error: unknown) {
    return { error: error instanceof Error ? error : new Error(String(error)) };
  }

  componentDidCatch(error: unknown) {
    reportWindowError(error);
  }

  componentDidUpdate(before: Props) {
    if (this.state.error && before.watch !== this.props.watch) this.setState({ error: null });
  }

  render() {
    const { error, writing } = this.state;
    if (!error) return this.props.children;
    if (this.props.instead !== undefined) return this.props.instead;
    return (
      <div role="alert" className="flex h-full min-h-0 flex-1 flex-col items-center justify-center gap-4 bg-bg p-6 text-center text-ink">
        <div className="max-w-sm space-y-1.5">
          <h1 className="text-[17px] font-medium">This screen broke</h1>
          <p className="text-[13.5px] leading-relaxed text-ink-muted">
            It's a mistake in Shadow, not something you did. Your saved chats are safe.
          </p>
          <p className="break-words font-mono text-[11px] leading-relaxed text-ink-faint">{error.message}</p>
        </div>
        <div className="flex gap-2">
          <SmallButton onClick={() => window.location.reload()}>Reload Shadow</SmallButton>
          <SmallButton onClick={() => this.setState({ writing: true })}>Send feedback</SmallButton>
        </div>
        {writing && <FeedbackDialog about={`A screen broke: ${error.message}\n\n`} onClose={() => this.setState({ writing: false })} />}
      </div>
    );
  }
}
