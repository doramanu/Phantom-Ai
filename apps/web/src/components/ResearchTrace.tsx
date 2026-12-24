import { Fold, Loading, many } from "@/components/kit";
import { cn } from "@/lib/utils";

export type TeamStep = {
  n: number;
  thought: string;
  tool?: string;
  input?: Record<string, unknown>;
  observation?: string;
  ok?: boolean;
};

export type TeamResearcher = {
  question?: string;
  steps: TeamStep[];
  done?: boolean;
  ok?: boolean;
  notes?: string;
};

export type TeamState = {
  plan: string[];
  researchers: Record<string, TeamResearcher>;
  stage?: string;
  critique?: { verdict: string; issues: string[] } | null;
};

export type SavedTeam = {
  mode?: string;
  plan?: string[];
  researchers?: (TeamResearcher & { agent: string })[];
  critique?: TeamState["critique"];
};

// What the API saved with a finished message -> the shape used while streaming.
export function teamFromSaved(saved: SavedTeam): TeamState {
  const researchers: Record<string, TeamResearcher> = {};
  for (const r of saved.researchers ?? []) {
    researchers[r.agent] = {
      question: r.question,
      steps: r.steps ?? [],
      done: true,
      ok: r.ok,
      notes: r.notes,
    };
  }
  return {
    plan: saved.plan ?? [],
    researchers,
    critique: saved.critique ?? null,
  };
}

const STAGES: Record<string, string> = {
  writing: "Writing the report...",
  reviewing: "Checking the draft against the sources...",
  revising: "Correcting the draft...",
};
const VERDICTS: Record<string, string> = {
  approve: "The critic approved the draft.",
  revise: "The critic asked for a correction.",
};

/** What an agent thought and did, step by step. */
export function Steps({ steps, className }: { steps: TeamStep[]; className?: string }) {
  return (
    <ol className={cn("space-y-4 border-l pl-5 text-sm break-words", className)}>
      {steps.map((step) => (
        <li key={step.n} className="space-y-1">
          <p>{step.thought}</p>
          {step.tool && (
            <p className="font-mono text-[13px] text-muted-foreground">
              {step.tool}({Object.values(step.input ?? {}).map((v) => JSON.stringify(v)).join(", ")})
            </p>
          )}
          {step.observation && (
            <p className={cn("line-clamp-4", step.ok === false ? "text-wrong" : "text-muted-foreground")}>
              {step.observation}
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}

/** A team at work: the questions it split the task into, and the critic's view. */
export default function ResearchTrace({ team, live }: { team: TeamState; live: boolean }) {
  return (
    <Fold
      open={live}
      title={`Research in ${many(team.plan.length, "question")}`}
      className="mb-5"
    >
      <div className="pane space-y-5 p-5 text-sm sm:p-6">
        <ol className="space-y-5">
          {team.plan.map((question, i) => {
            const r = team.researchers[`researcher-${i + 1}`];
            const state = !r
              ? ""
              : !r.done
                ? live && "Researching..."
                : r.ok === false
                  ? "This one failed"
                  : "Done";
            return (
              <li key={i} className="space-y-3">
                <p className="flex items-baseline justify-between gap-4">
                  <span className="font-medium">{question}</span>
                  <span
                    className={cn(
                      "shrink-0",
                      r?.done && r.ok === false ? "text-wrong" : "text-muted-foreground"
                    )}
                  >
                    {state}
                  </span>
                </p>
                {!!r?.steps.length && <Steps steps={r.steps} />}
              </li>
            );
          })}
        </ol>
        {team.critique && (
          <div className="space-y-2 border-t pt-5">
            <p>{VERDICTS[team.critique.verdict] ?? "The critic could not check this answer."}</p>
            {team.critique.issues.length > 0 && (
              <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
                {team.critique.issues.map((issue, i) => (
                  <li key={i}>{issue}</li>
                ))}
              </ul>
            )}
          </div>
        )}
        {live && team.stage && STAGES[team.stage] && <Loading>{STAGES[team.stage]}</Loading>}
      </div>
    </Fold>
  );
}
