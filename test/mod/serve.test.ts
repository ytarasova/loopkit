import { afterAll, expect, test } from "bun:test";
import { mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { request } from "node:http";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { serve } from "../../mod/serve/serve";

const dir = mkdtempSync(join(tmpdir(), "loopkit-serve-"));
writeFileSync(join(dir, "report.html"), "<!doctype html><title>the page</title>");
writeFileSync(join(dir, "secret.txt"), "not for the browser");
afterAll(() => rmSync(dir, { recursive: true, force: true }));

/** A raw request with the Host header given (fetch sets its own). */
const get = (port: number, path: string, host = `127.0.0.1:${port}`, method = "GET") => new Promise<{ status: number; body: string; headers: Record<string, unknown> }>((ok, fail) => {
  const r = request({ host: "127.0.0.1", port, path, method, headers: { host } }, res => {
    let body = "";
    res.on("data", c => body += c).on("end", () => ok({ status: res.statusCode!, body, headers: res.headers }));
  });
  r.on("error", fail).end();
});

test("serve: the one page, behind the token, on 127.0.0.1; any other path, method, Host or file is refused", async () => {
  const token = crypto.randomUUID(), s = serve(dir, token);
  try {
    expect(s.hostname).toBe("127.0.0.1");
    for (const path of [`/${token}/report.html`, `/${token}/`, `/${token}/report.html?x=1`])
      for (const host of [`127.0.0.1:${s.port}`, `localhost:${s.port}`]) {
        const r = await get(s.port!, path, host);
        expect(r.status).toBe(200);
        expect(r.body).toStartWith("<!doctype html>");
        // What the page runs can send nothing anywhere, post nothing, and no other page frames it.
        expect(r.headers["content-security-policy"]).toContain("default-src 'none'");
        expect(r.headers["content-security-policy"]).toContain("frame-ancestors 'none'");
        expect(r.headers["x-frame-options"]).toBe("DENY");
      }
    // No token, a wrong token, other files, the way out of the folder: 404.
    for (const path of ["/", "/report.html", `/${crypto.randomUUID()}/report.html`, `/${token}/secret.txt`, `/${token}/../secret.txt`,
      `/${token}/serve.json`, "/secret.txt", "/../secret.txt", "/%2e%2e/secret.txt", "/etc/passwd", `/${token}`, `/${token}/report.html/`])
      expect((await get(s.port!, path)).status).toBe(404);
    // DNS rebinding: a page under another name resolved to 127.0.0.1 sends its own Host: 403, even with the token.
    for (const host of [`evil.example:${s.port}`, "127.0.0.1", `127.0.0.1:${s.port! + 1}`, `localhost.evil.example:${s.port}`, ""])
      expect((await get(s.port!, `/${token}/report.html`, host)).status).toBe(403);
    for (const method of ["POST", "PUT", "DELETE"]) expect((await get(s.port!, `/${token}/report.html`, undefined, method)).status).toBe(405);
  } finally { s.stop(true); }
});

test("serve: the ensure mode starts one server, prints its port and token, and reuses it; the token file is the user's alone", async () => {
  const run = () => Bun.spawnSync(["bun", resolve("mod/serve/serve.ts"), dir]);
  const a = run();
  expect(a.exitCode).toBe(0);
  const [port, token] = a.stdout.toString().trim().split(" ");
  try {
    expect(token).toMatch(/^[0-9a-f-]{36}$/);
    expect((await get(Number(port), `/${token}/report.html`)).status).toBe(200);
    expect(run().stdout.toString().trim()).toBe(`${port} ${token}`);   // the same server, not a second
    expect(statSync(join(dir, "serve.json")).mode & 0o077).toBe(0);
  } finally {
    process.kill((JSON.parse(readFileSync(join(dir, "serve.json"), "utf8")) as { pid: number }).pid);
  }
}, 30000);
