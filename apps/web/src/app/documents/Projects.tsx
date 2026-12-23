"use client";

import { useCallback, useEffect, useState } from "react";
import PackageName from "@/components/PackageName";
import { fullName, plainName, type Registry } from "@/lib/packages";
import { supabase } from "@/lib/supabase";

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

async function call(path: string, method = "GET", body?: object) {
  const { data } = await supabase.auth.getSession();
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/projects${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${data.session?.access_token}`,
      ...(body && { "Content-Type": "application/json" }),
    },
    body: body && JSON.stringify(body),
  });
  const reply = await res.json().catch(() => null);
  if (res.ok) return reply;
  const detail = reply?.detail;
  throw new Error(typeof detail === "string" ? detail : "Something went wrong.");
}

const isBusy = (p: Project) => !!p.busy_until && new Date(p.busy_until) > new Date();
const input = "rounded border px-2 py-1 text-sm";
const button = "rounded border px-3 py-1 text-sm disabled:opacity-50";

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
      <p className="text-sm text-gray-500">
        {found.files.length > 0
          ? "You already follow all guides of this project."
          : "No guides (.md, .mdx or .rst files) were found in this project."}{" "}
        <button onClick={cancel} className="underline">
          Close
        </button>
      </p>
    );
  }
  return (
    <form
      className="space-y-3 rounded border p-3"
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
      <p className="text-sm">
        <strong>{found.repo}</strong>
        {found.private && " (private)"}: choose the guides to follow. There is room for{" "}
        {found.free} more documents.
      </p>
      <ul className="max-h-60 overflow-y-auto text-sm">
        {open.map((f) => (
          <li key={f.path}>
            <label className="flex gap-2 py-0.5 break-all">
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
              />
              {f.path}
              <span className="whitespace-nowrap text-gray-500">
                {Math.max(1, Math.round(f.size / 1024))} KB
              </span>
            </label>
          </li>
        ))}
      </ul>
      {!known && (
        <div className="space-y-1">
          <p className="text-sm text-gray-500">
            Do they describe a Python or JavaScript package? Then Phantom also finds their statements and
            checks every new release.
          </p>
          <div className="flex flex-wrap gap-2">
            <PackageName
              registry={registry}
              setRegistry={setRegistry}
              name={name}
              setName={setName}
              label="Package the guides describe"
              required={false}
            />
            <input
              value={release}
              onChange={(e) => setRelease(e.target.value)}
              placeholder="Guides are right for, e.g. 0.27.0"
              aria-label="Release the guides are right for"
              maxLength={40}
              required={!!name.trim()}
              disabled={!name.trim()}
              className={`w-64 ${input} disabled:opacity-50`}
            />
          </div>
        </div>
      )}
      <div className="flex gap-2">
        <button disabled={busy || chosen.length === 0} className={button}>
          {busy ? "Saving..." : `Follow ${chosen.length}`}
        </button>
        <button type="button" onClick={cancel} className={button}>
          Cancel
        </button>
      </div>
    </form>
  );
}

/** GitHub projects whose guides Phantom fetches and keeps up to date. */
export default function Projects({ changed }: { changed: () => void }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [byItself, setByItself] = useState(true);
  const [repo, setRepo] = useState("");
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

  return (
    <section className="space-y-3">
      <h2 className="font-bold">Follow a GitHub project</h2>
      <p className="text-sm text-gray-500">
        Phantom fetches the guides you choose and saves a new version when one changes.
        It only reads. Public projects always work, and private ones only for the owner of
        this app.
      </p>
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          act(async () =>
            setFound(await call(`/files?repo=${encodeURIComponent(repo.trim())}`))
          );
        }}
      >
        <input
          value={repo}
          onChange={(e) => setRepo(e.target.value)}
          placeholder="owner/name or GitHub link"
          aria-label="GitHub project"
          maxLength={300}
          required
          className={`w-72 ${input}`}
        />
        <button disabled={busy} className={button}>
          {busy && !found ? "Looking..." : "Show guides"}
        </button>
      </form>
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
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
        <p className="text-sm text-amber-700">
          Phantom does not look by itself while the app runs (NIGHT_WORK is off in the API
          settings). &ldquo;Look now&rdquo; works.
        </p>
      )}
      <ul className="space-y-2">
        {projects.map((p) => {
          const guides = p.project_guides;
          const notes = guides.filter((g) => g.note);
          return (
            <li key={p.id} className="space-y-1 rounded border p-3 text-sm break-words">
              <p>
                <a
                  href={`https://github.com/${p.repo}`}
                  target="_blank"
                  rel="noreferrer"
                  className="font-medium underline"
                >
                  {p.repo}
                </a>
                , {guides.filter((g) => g.sha).length} of {guides.length} guides fetched
                {p.package && `, about ${plainName(p.package)}`}
              </p>
              <p className="text-gray-500">
                {isBusy(p)
                  ? "Phantom is working on it now..."
                  : p.looked_at
                    ? `Last look: ${new Date(p.looked_at).toLocaleString()}.`
                    : "Not looked yet."}
                {p.not_followed > 0 && ` ${p.not_followed} more guides are not followed.`}
              </p>
              {p.note && <p className="text-amber-700">{p.note}</p>}
              {notes.map((g) => (
                <p key={g.path} className="text-amber-700">
                  {g.path}: {g.note}
                </p>
              ))}
              <div className="flex gap-3 text-xs">
                <button
                  onClick={() => change(`/${p.id}/look`, "POST")}
                  disabled={busy || isBusy(p)}
                  className="underline disabled:opacity-50"
                >
                  Look now
                </button>
                <button
                  onClick={() => {
                    if (confirm(`Stop following ${p.repo}? Its documents stay.`))
                      change(`/${p.id}`, "DELETE");
                  }}
                  disabled={busy}
                  className="underline disabled:opacity-50"
                >
                  Stop following
                </button>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
