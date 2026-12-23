// The same as inside.py, for JavaScript packages: runs inside the locked container, with
// no network, no secrets and a read-only disk. Only Node's own modules are used.
//
// tests.json holds {test id: code}. Each piece of code defines old_behaviour() and
// new_behaviour(). Every function runs in a process and a folder of its own.

import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const FUNCTIONS = ["old_behaviour", "new_behaviour"];
const TIMEOUT_MS = 20_000;
const AT_ONCE = 4; // a few tests that hang must not use up all the time
const MAX_OUTPUT = 5_000_000;
const MARK = "PHANTOM-RESULT ";
const PACKAGES = process.env.PACKAGES || "/packages";

/** A web server for tests. reply(path) returns [status, headers, body]. */
async function serve(reply, use) {
  const server = http.createServer(async (request, response) => {
    request.resume();
    try {
      const [status, headers, body] = await reply(request.url);
      response.writeHead(status, headers);
      response.end(body);
    } catch {
      response.destroy();
    }
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  try {
    return await use(`http://127.0.0.1:${server.address().port}`);
  } finally {
    server.close();
  }
}

/** One web request: {status, headers, text}. Old versions of Node have no fetch. */
function request(url, { method = "GET", headers = {}, body = "" } = {}) {
  return new Promise((done, failed) => {
    const options = { method, headers: { Connection: "close", ...headers } };
    const sent = http.request(url, options, (reply) => {
      const parts = [];
      reply.on("data", (part) => parts.push(part));
      reply.on("error", failed);
      reply.on("end", () => {
        const text = Buffer.concat(parts).toString("utf8");
        done({ status: reply.statusCode, headers: reply.headers, text });
      });
    });
    sent.on("error", failed);
    sent.end(body);
  });
}

/** Ends the process at once: open servers and timers must not keep it alive. */
function answer(result) {
  fs.writeSync(1, `\n${MARK}${JSON.stringify(result)}\n`);
  process.exit(0);
}

function fail(error) {
  const text = error instanceof Error ? `${error.name}: ${error.message}` : `${error}`;
  answer({ error: text.slice(0, 300) });
}

/** In its own process: calls one function and prints what it returned. */
async function runOne(testsPath, id, name) {
  process.on("uncaughtException", fail);
  process.on("unhandledRejection", fail);
  const code = JSON.parse(fs.readFileSync(testsPath, "utf8"))[id];
  const file = path.resolve("check.mjs");
  fs.writeFileSync(file, `${code}\nexport { ${FUNCTIONS.join(", ")} };\n`);
  globalThis.require = createRequire(file);
  globalThis.serve = serve;
  globalThis.request = request;
  const value = await (await import(pathToFileURL(file)))[name]();
  // Only a real true or false is an answer.
  answer(typeof value === "boolean" ? { value } : { error: "no answer" });
}

function outcome(testsPath, id, name) {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "check-"));
  // Packages are found from the folder of the code that asks for them.
  const modules = path.join(PACKAGES, "node_modules");
  fs.symlinkSync(modules, path.join(folder, "node_modules"), "junction");
  const command = [fileURLToPath(import.meta.url), testsPath, id, name];
  return new Promise((done) => {
    const child = spawn(process.execPath, command, {
      cwd: folder,
      stdio: ["ignore", "pipe", "ignore"],
      env: { ...process.env, NODE_NO_WARNINGS: "1" },
    });
    let output = "";
    let problem = "stopped without an answer";
    const stop = (why) => {
      problem = why;
      child.kill("SIGKILL");
      child.stdout.destroy(); // a program it started may still hold this open
    };
    const timer = setTimeout(() => stop("took too long"), TIMEOUT_MS);
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", (text) => {
      output += text;
      if (output.length > MAX_OUTPUT) stop("printed too much");
    });
    child.on("error", () => {});
    child.on("exit", () => setTimeout(() => child.stdout.destroy(), 500));
    child.on("close", () => {
      clearTimeout(timer);
      const lines = output.split("\n").reverse();
      const line = lines.find((l) => l.startsWith(MARK));
      let result = { error: problem };
      try {
        if (line) result = JSON.parse(line.slice(MARK.length));
      } catch {
        // cut off in the middle
      }
      try {
        fs.rmSync(folder, { recursive: true, force: true });
      } catch {
        // the whole container is thrown away anyway
      }
      done(result);
    });
  });
}

async function main(testsPath) {
  const ids = Object.keys(JSON.parse(fs.readFileSync(testsPath, "utf8")));
  const results = Object.fromEntries(ids.map((id) => [id, {}]));
  const todo = ids.flatMap((id) => FUNCTIONS.map((name) => [id, name]));
  const work = async () => {
    for (let next = todo.shift(); next; next = todo.shift()) {
      const [id, name] = next;
      results[id][name] = await outcome(testsPath, id, name);
    }
  };
  await Promise.all(Array.from({ length: AT_ONCE }, work));
  fs.writeSync(1, `${MARK}${JSON.stringify(results)}\n`);
}

const [testsPath, id, name] = process.argv.slice(2);
if (name) runOne(testsPath, id, name).catch(fail);
else main(testsPath);
