"use client";

import { useCallback, useEffect, useState } from "react";
import { button, Field, input, many, moment, Notice, subtitle, useConfirm } from "@/components/kit";
import PackageName from "@/components/PackageName";
import { api } from "@/lib/api";
import { fullName, plainName, type Registry } from "@/lib/packages";
import { cn } from "@/lib/utils";

type Project = {
  id: string;
  repo: string;
  private: boolean;
  package: string | null;
  release: string | null;
  not_followed: number;
  looked_at: string | null;
  busy_until: string | null;
  note: string | null;
  project_guides: { path: string; sha: string | null; note: string | null }[];
};
type Found = {
  repo: string;
  private: boolean;
  free: number;
  files: { path: string; size: number; followed: boolean }[];
};

const call = (path: string, method = "GET", body?: object) =>
  api(`/api/projects${path}`, method, body);

const isBusy = (p: Project) => !!p.busy_until && new Date(p.busy_until) > new Date();

function Choose({
  found,
  known,
  busy,
  follow,
  cancel,
}: {
  found: Found;
  known: boolean;
  busy: boolean;
  follow: (body: object) => void;
  cancel: () => void;
}) {
  const open = found.files.filter((f) => !f.followed);
  const [chosen, setChosen] = useState<string[]>(() =>
    // Not too many at first: each one uses some of the free limit.
    open.slice(0, Math.min(5, found.free)).map((f) => f.path)
  );
  const [registry, setRegistry] = useState<Registry>("pypi");
  const [name, setName] = useState("");
  const [release, setRelease] = useState("");
  const full = chosen.length >= found.free;

  if (open.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        {found.files.length > 0
          ? "You already follow all guides of this project."
          : "No guides (.md, .mdx or .rst files) were found in this project."}{" "}
        <button onClick={cancel} className={button.text}>
          Close
        </button>
      </p>
    );
  }
  return (
    <form
      className="space-y-6 border-t pt-6"
      onSubmit={(e) => {
        e.preventDefault();
        follow({
          repo: found.repo,
          paths: chosen,
          ...(name.trim() && {
            package: fullName(registry, name),
            release: release.trim(),
          }),
        });
      }}
    >
      <fieldset className="space-y-3">
        <legend className="mb-1 font-medium break-words">
          Guides in {found.repo}
          {found.private && " (private)"}
        </legend>
        <ul className="-mx-3 max-h-72 overflow-y-auto text-sm">
          {open.map((f) => (
            <li key={f.path}>
              <label className="flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2 break-all hover:bg-secondary/40 has-disabled:cursor-default has-disabled:opacity-40">
                <input
                  type="checkbox"
                  checked={chosen.includes(f.path)}
                  disabled={full && !chosen.includes(f.path)}
                  onChange={(e) =>
                    setChosen((all) =>
                      e.target.checked
                        ? [...all, f.path]
                        : all.filter((path) => path !== f.path)
                    )
                  }
                  className="size-4 shrink-0 accent-foreground"
                />
                <span className="flex-1">{f.path}</span>
                <span className="whitespace-nowrap text-muted-foreground tabular-nums">
                  {Math.max(1, Math.round(f.size / 1024))} KB
                </span>
              </label>
            </li>
          ))}
        </ul>
        <p className="text-sm text-muted-foreground">
          There is room for {many(found.free, "more guide")}.
        </p>
      </fieldset>
      {!known && (
        <fieldset className="space-y-4">
          <legend className="font-medium">Which package do they describe?</legend>
          <p className="text-sm leading-relaxed text-muted-foreground">
            Then Phantom also finds their statements and checks every new release.
          </p>
          <PackageName
            registry={registry}
            setRegistry={setRegistry}
            name={name}
            setName={setName}
            required={false}
          >
            <Field label="Release the guides are right for" className="sm:col-span-2">
              <input
                value={release}
                onChange={(e) => setRelease(e.target.value)}
                placeholder="0.27.0"
                maxLength={40}
                required={!!name.trim()}
                disabled={!name.trim()}
                className={input}
              />
            </Field>
          </PackageName>
        </fieldset>
      )}
      <div className="flex gap-2">
        <button disabled={busy || chosen.length === 0} className={button.main}>
          {busy ? "Saving..." : `Follow ${many(chosen.length, "guide")}`}
        </button>
        <button type="button" onClick={cancel} className={button.soft}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function Followed({
  project: p,
  busy,
  look,
  stop,
}: {
  project: Project;
  busy: boolean;
  look: () => void;
  stop: () => void;
}) {
  const guides = p.project_guides;
  return (
    <li className="space-y-2 py-5 text-sm break-words last:pb-0">
      <p className="flex flex-wrap items-baseline justify-between gap-x-4">
        <a
          href={`https://github.com/${p.repo}`}
          target="_blank"
          rel="noreferrer"
          className="text-base font-medium underline-offset-4 hover:underline"
        >
          {p.repo}
        </a>
        {p.package && (
          <span className="font-mono text-muted-foreground">{plainName(p.package)}</span>
        )}
      </p>
      <p className={isBusy(p) ? "text-unsure" : "text-muted-foreground"}>
        {isBusy(p)
          ? "Phantom is working on it now..."
          : `${guides.filter((g) => g.sha).length} of ${many(guides.length, "guide")} fetched, ${
              p.looked_at ? `last look ${moment(p.looked_at)}` : "not looked yet"
            }.`}
        {p.not_followed > 0 && ` ${p.not_followed} more are not followed.`}
      </p>
      {p.note && <p className="text-unsure">{p.note}</p>}
      {guides.map(
        (g) =>
          g.note && (
            <p key={g.path} className="text-unsure">
              {g.path}: {g.note}
            </p>
          )
      )}
      <p className="flex gap-4 pt-1">
        <button onClick={look} disabled={busy || isBusy(p)} className={button.text}>
          Look now
        </button>
        <button onClick={stop} disabled={busy} className={button.text}>
          Stop following
        </button>
      </p>
    </li>
  );
}

/** GitHub projects whose guides Phantom fetches and keeps up to date. */
export default function Projects({ changed }: { changed: () => void }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [byItself, setByItself] = useState(true);
  const [repo, setRepo] = useState("");
  const { ask, dialog } = useConfirm();
  const [found, setFound] = useState<Found | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const body = await call("");
      setProjects(body.projects);
      setByItself(body.by_itself);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  const working = projects.some(isBusy);
  useEffect(() => {
    const first = setTimeout(load, 0);
    const timer = working
      ? setInterval(() => {
          load();
          changed();
        }, 4000)
      : undefined;
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load, changed, working]);

  const act = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const change = (path: string, method: string, body?: object) =>
    act(async () => {
      await call(path, method, body);
      if (body) {
        setFound(null);
        setRepo("");
      }
      // The work starts a moment after the answer.
      if (method === "POST") await new Promise((done) => setTimeout(done, 1000));
      await load();
      changed();
    });

  const stop = async (p: Project) => {
    const sure = await ask({
      title: `Stop following ${p.repo}?`,
      text: "Its guides stay here. Phantom only stops fetching new versions of them.",
      yes: "Stop following",
    });
    if (sure) await change(`/${p.id}`, "DELETE");
  };

  return (
    <section className="pane space-y-5 p-6 sm:p-8">
      {dialog}
      <div className="space-y-2">
        <h2 className={subtitle}>Follow a GitHub project</h2>
        <p className="text-sm leading-relaxed text-muted-foreground">
          Phantom fetches the guides you choose and saves a new version when one changes. It
          only reads. Public projects always work, private ones only for the owner of this app.
        </p>
      </div>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          act(async () =>
            setFound(await call(`/files?repo=${encodeURIComponent(repo.trim())}`))
          );
        }}
      >
        <Field label="Project" className="min-w-52 flex-1">
          <input
            value={repo}
            onChange={(e) => setRepo(e.target.value)}
            placeholder="owner/name or a GitHub link"
            maxLength={300}
            required
            autoCapitalize="none"
            spellCheck={false}
            className={input}
          />
        </Field>
        <button disabled={busy} className={cn(found ? button.soft : button.main, "h-11")}>
          {busy && !found ? "Looking..." : "Show guides"}
        </button>
      </form>
      <Notice>{error}</Notice>
      {found && (
        <Choose
          key={found.repo}
          found={found}
          known={projects.some((p) => p.repo === found.repo && !!p.package)}
          busy={busy}
          follow={(body) => change("", "POST", body)}
          cancel={() => setFound(null)}
        />
      )}
      {projects.length > 0 && !byItself && (
        <Notice kind="unsure">
          Phantom does not look by itself while the app runs (NIGHT_WORK is off in the API
          settings). &ldquo;Look now&rdquo; works.
        </Notice>
      )}
      {projects.length > 0 && (
        <ul className="divide-y border-t">
          {projects.map((p) => (
            <Followed
              key={p.id}
              project={p}
              busy={busy}
              look={() => change(`/${p.id}/look`, "POST")}
              stop={() => stop(p)}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
