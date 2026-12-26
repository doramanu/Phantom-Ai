// Builds the demo as plain files into out/. DEMO_PATH is the folder it will live in on the
// host, for example /Phantom-Ai on GitHub Pages.
import { spawnSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const next = createRequire(import.meta.url).resolve("next/dist/bin/next");
const done = spawnSync(process.execPath, [next, "build"], {
  stdio: "inherit",
  env: { ...process.env, DEMO_SITE: "1" },
});
// GitHub Pages leaves out folders like _next unless this file is there.
if (done.status === 0) writeFileSync("out/.nojekyll", "");
process.exit(done.status ?? 1);
