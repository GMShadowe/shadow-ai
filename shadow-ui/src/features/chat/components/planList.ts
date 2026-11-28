/* The model's task list, read from a plan step's own arguments. */
export interface Plan {
  steps: string[];
  done: number;
}

export function planOf(args: Record<string, unknown> | undefined): Plan | null {
  const raw = args?.steps;
  const steps = (Array.isArray(raw) ? raw : typeof raw === "string" ? raw.split("\n") : [])
    .map((s) => String(s).replace(/^[\s\-*\d.)]+/, "").trim())
    .filter(Boolean);
  if (steps.length < 2) return null;
  const done = Math.max(0, Math.min(Number(args?.done) || 0, steps.length));
  return { steps, done };
}

export function planSummary(plan: Plan): string {
  return plan.done >= plan.steps.length
    ? `${plan.steps.length}/${plan.steps.length} done`
    : `${plan.done}/${plan.steps.length} done · next: ${plan.steps[plan.done]}`;
}
