import type { Panel } from "../panels";
import ChartCard from "./ChartCard";
import ImagesCard from "./ImagesCard";
import ListCard from "./ListCard";
import QuizCard, { type QuizPlace } from "./QuizCard";

export default function DisplayCard({ panel, place }: { panel: Panel | null; place?: QuizPlace }) {
  if (!panel) return null;
  switch (panel.kind) {
    case "list":
      return <ListCard panel={panel} />;
    case "chart":
      return <ChartCard panel={panel} />;
    case "images":
      return <ImagesCard panel={panel} />;
    case "quiz":
      return <QuizCard panel={panel} place={place} />;
  }
}
