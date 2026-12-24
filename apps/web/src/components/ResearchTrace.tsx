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

const STAGE_LABEL: Record<string, string> = {
  writing: "Writer is drafting the report...",
  reviewing: "Critic is checking the draft against the sources...",
  revising: "Writer is revising after the critic's feedback...",
};

export default function ResearchTrace({
  team,
  live,
}: {
  team: TeamState;
  live: boolean;
}) {
  const agents = Object.keys(team.researchers).sort();
  return (
    <details open={live} className="mb-2 text-xs text-muted-foreground">
      <summary className="cursor-pointer">
        Research team ({agents.length || team.plan.length} researchers)
      </summary>

      <ol className="mt-1 list-decimal space-y-2 pl-4">
        {team.plan.map((question, i) => {
          const r = team.researchers[`researcher-${i + 1}`];
          return (
            <li key={i}>
              <div className="font-semibold">{question}</div>
              {r?.steps.map((step) => (
                <div key={step.n} className="ml-1">
                  <span className="italic">{step.thought}</span>
                  {step.tool && (
                    <div className="font-mono">
                      {"->"} {step.tool}({JSON.stringify(step.input)})
                    </div>
                  )}
                  {step.observation && (
                    <div className={step.ok === false ? "text-wrong" : "text-muted-foreground"}>
                      {step.observation}
                    </div>
                  )}
                </div>
              ))}
              {r?.done && (
                <div className={r.ok === false ? "text-wrong" : "text-foreground"}>
                  {r.ok === false ? "Research failed" : "Notes ready"}
                </div>
              )}
              {r && !r.done && live && <div className="text-muted-foreground">researching...</div>}
            </li>
          );
        })}
      </ol>

      {team.critique && (
        <div className="mt-2">
          <span className="font-semibold">Critic: </span>
          {team.critique.verdict === "approve"
            ? "approved the draft"
            : team.critique.verdict === "revise"
              ? "asked for a revision"
              : "could not check this answer"}
          {team.critique.issues.length > 0 && (
            <ul className="list-disc pl-5 text-muted-foreground">
              {team.critique.issues.map((issue, i) => (
                <li key={i}>{issue}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {live && team.stage && STAGE_LABEL[team.stage] && (
        <div className="mt-1 text-muted-foreground">{STAGE_LABEL[team.stage]}</div>
      )}
    </details>
  );
}
