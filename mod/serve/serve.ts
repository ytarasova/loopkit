#!/usr/bin/env bun
// Serves one file, the report page, over http on 127.0.0.1, so a terminal that opens only http links (most embedded
// terminals) opens the status line's links. Not part of the hooks module: the mod runs it with `bun`.
//
//   bun serve.ts <dir>          ensure: prints "<port> <token>" of the server for <dir>/report.html, starting one if
//                               none answers
//   bun serve.ts --run <dir>    the server itself: GET /<token>/ and /<token>/report.html answer that one file
//
// Security:
// - bound to 127.0.0.1 only; GET and HEAD only; no directory listing;
// - a request whose Host is not 127.0.0.1:<port> or localhost:<port> gets 403, so a page that rebinds its own name to
//   127.0.0.1 cannot read the report through a browser (DNS rebinding);
// - the path must carry the server's token, random per server (crypto.randomUUID), kept in <dir>/serve.json (0600)
//   and in the links the mod draws; any other path gets 404;
// - the request's path is only compared with fixed strings and never reaches the filesystem; the one file served is
//   fixed from the command line;
// - the page goes out with a content security policy: nothing it runs can send a request, post a form or be framed;
// - it exits after IDLE_MS with no request.
import { chmodSync, existsSync, readFileSync, writeFileSync } from "node:fs";

const IDLE_MS = 2 * 3600000;
// The page is one file: its script and style inline, nothing fetched. The policy keeps it so: no request leaves it, no
// form posts, no other page frames it.
const HEADERS = { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer", "x-frame-options": "DENY",
  "content-security-policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" };

/** The server: one page, behind the token and the Host check, nothing else. */
export function serve(dir: string, token: string, port = 0) {
  const page = `${dir}/report.html`, paths = new Set([`/${token}/`, `/${token}/report.html`]);
  let last = Date.now();
  const server: ReturnType<typeof Bun.serve> = Bun.serve({
    hostname: "127.0.0.1", port,
    fetch(req) {
      last = Date.now();
      const host = req.headers.get("host");
      if (host !== `127.0.0.1:${server.port}` && host !== `localhost:${server.port}`) return new Response("forbidden", { status: 403 });
      if (req.method !== "GET" && req.method !== "HEAD") return new Response("method not allowed", { status: 405, headers: { allow: "GET, HEAD" } });
      if (!paths.has(new URL(req.url).pathname)) return new Response("not found", { status: 404 });
      return new Response(Bun.file(page), { headers: HEADERS });
    },
  });
  // The server keeps the process alive; the idle timer alone does not.
  const idle = setInterval(() => { if (Date.now() - last > IDLE_MS) { clearInterval(idle); server.stop(); process.exit(0); } }, 60000);
  idle.unref();
  return server;
}

type Served = { port: number; token: string; pid: number };
/** Whether the server `s` answers with the page. */
async function answers(s: Served | undefined) {
  if (!s) return false;
  try {
    const r = await fetch(`http://127.0.0.1:${s.port}/${s.token}/report.html`, { method: "HEAD", signal: AbortSignal.timeout(800) });
    return r.ok;
  } catch { return false; }
}

if (import.meta.main) {
  const [mode, arg] = process.argv.slice(2);
  if (mode === "--run" && arg) {
    const token = crypto.randomUUID(), s = serve(arg, token), state = `${arg}/serve.json`;
    writeFileSync(state, JSON.stringify({ port: s.port!, token, pid: process.pid } satisfies Served), { mode: 0o600 });
    chmodSync(state, 0o600);
  } else if (mode && mode !== "--run") {
    const dir = mode, state = `${dir}/serve.json`;
    const served = (): Served | undefined => { try { return existsSync(state) ? JSON.parse(readFileSync(state, "utf8")) as Served : undefined; } catch { return undefined; } };
    if (!(await answers(served()))) {
      // A detached server, outliving this process: its idle timer ends it.
      Bun.spawn(["sh", "-c", 'nohup "$0" "$1" --run "$2" >/dev/null 2>&1 &', process.execPath, import.meta.path, dir], { stdio: ["ignore", "ignore", "ignore"] });
      const was = served()?.token;
      for (let i = 0; i < 40 && !(served()?.token !== was && await answers(served())); i++) await Bun.sleep(50);
    }
    const s = served();
    if (!(await answers(s))) { console.error("loopkit serve: no server answers"); process.exit(1); }
    console.log(`${s!.port} ${s!.token}`);
  } else {
    console.error("usage: bun serve.ts <dir> | bun serve.ts --run <dir>");
    process.exit(2);
  }
}
