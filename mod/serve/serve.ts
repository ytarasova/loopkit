#!/usr/bin/env bun
// Serves one file, the report page, over http on 127.0.0.1, so a terminal that opens only http links (most embedded
// terminals) opens the status line's links. Not part of the hooks module: the mod runs it with `bun`.
//
//   bun serve.ts <dir>          ensure: prints the port of the server for <dir>/report.html, starting one if none answers
//   bun serve.ts --run <dir>    the server itself: GET / and /report.html answer that one file; anything else is 404
//
// Security: bound to 127.0.0.1 only; GET (and HEAD) only; no directory listing; the request's path is compared with two
// fixed strings and never reaches the filesystem; the one file served is fixed from the command line. It exits after
// IDLE_MS with no request.
import { existsSync, readFileSync, writeFileSync } from "node:fs";

const IDLE_MS = 2 * 3600000;
const PAGES = new Set(["/", "/report.html"]);

/** The server: one page, nothing else. */
export function serve(dir: string, port = 0) {
  const page = `${dir}/report.html`;
  let last = Date.now();
  const server = Bun.serve({
    hostname: "127.0.0.1", port,
    fetch(req) {
      last = Date.now();
      if (req.method !== "GET" && req.method !== "HEAD") return new Response("method not allowed", { status: 405, headers: { allow: "GET, HEAD" } });
      if (!PAGES.has(new URL(req.url).pathname)) return new Response("not found", { status: 404 });
      const file = Bun.file(page);
      return new Response(file, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff" } });
    },
  });
  // The server keeps the process alive; the idle timer alone does not.
  const idle = setInterval(() => { if (Date.now() - last > IDLE_MS) { clearInterval(idle); server.stop(); process.exit(0); } }, 60000);
  idle.unref();
  return server;
}

/** Whether a loopkit server answers on `port`. */
async function answers(port: number) {
  try {
    const r = await fetch(`http://127.0.0.1:${port}/report.html`, { method: "HEAD", signal: AbortSignal.timeout(800) });
    return r.ok;
  } catch { return false; }
}

if (import.meta.main) {
  const [mode, arg] = process.argv.slice(2);
  if (mode === "--run" && arg) {
    const s = serve(arg);
    writeFileSync(`${arg}/serve.json`, JSON.stringify({ port: s.port, pid: process.pid }));
  } else if (mode && mode !== "--run") {
    const dir = mode, state = `${dir}/serve.json`;
    const port = () => existsSync(state) ? (JSON.parse(readFileSync(state, "utf8")) as { port: number }).port : 0;
    if (!(port() && await answers(port()))) {
      // A detached server, outliving this process: its idle timer ends it.
      Bun.spawn(["sh", "-c", 'nohup "$0" "$1" --run "$2" >/dev/null 2>&1 &', process.execPath, import.meta.path, dir], { stdio: ["ignore", "ignore", "ignore"] });
      const was = port();
      for (let i = 0; i < 40 && !(port() && port() !== was && await answers(port())); i++) await Bun.sleep(50);
    }
    if (!(port() && await answers(port()))) { console.error("loopkit serve: no server answers"); process.exit(1); }
    console.log(port());
  } else {
    console.error("usage: bun serve.ts <dir> | bun serve.ts --run <dir>");
    process.exit(2);
  }
}
