export type Span = {
  id: string;
  parent_id: string | null;
  name: string;
  kind: string;
  start_ms: number;
  duration_ms: number | null;
  status: "ok" | "error";
  error: string | null;
  attrs: Record<string, unknown>;
};

export type Row = {
  span: Span;
  depth: number;
  /** Bar position and width as percentages of the whole request. */
  left: number;
  width: number;
};

const MIN_WIDTH = 0.6; // keep very short spans visible

/**
 * Orders spans for a waterfall: each span directly after its parent (children
 * by start time), with its depth and bar geometry relative to `totalMs`.
 */
export function layoutSpans(spans: Span[], totalMs: number): Row[] {
  const total = Math.max(totalMs, 1);
  const byParent = new Map<string | null, Span[]>();
  const ids = new Set(spans.map((s) => s.id));
  for (const span of spans) {
    // A span whose parent was dropped (span cap) is shown at the top level.
    const key = span.parent_id && ids.has(span.parent_id) ? span.parent_id : null;
    byParent.set(key, [...(byParent.get(key) ?? []), span]);
  }

  const rows: Row[] = [];
  const walk = (parent: string | null, depth: number) => {
    const children = [...(byParent.get(parent) ?? [])].sort(
      (a, b) => a.start_ms - b.start_ms
    );
    for (const span of children) {
      const left = Math.min((span.start_ms / total) * 100, 100 - MIN_WIDTH);
      const width = Math.max(((span.duration_ms ?? 0) / total) * 100, MIN_WIDTH);
      rows.push({ span, depth, left, width: Math.min(width, 100 - left) });
      walk(span.id, depth + 1);
    }
  };
  walk(null, 0);
  return rows;
}

/** Told apart also by people who see colours differently, on the dark background. */
export const KINDS: Record<string, { label: string; color: string }> = {
  llm: { label: "Model", color: "#5b8def" },
  retrieval: { label: "Search in guides", color: "#2ba58a" },
  memory: { label: "Memory", color: "#a07be0" },
  tool: { label: "Tool", color: "#b98a2e" },
  stage: { label: "Step", color: "#77777f" },
};
