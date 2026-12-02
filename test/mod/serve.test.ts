import { afterAll, expect, test } from "bun:test";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { serve } from "../../mod/serve/serve";

const dir = mkdtempSync(join(tmpdir(), "loopkit-serve-"));
writeFileSync(join(dir, "report.html"), "<!doctype html><title>the page</title>");
writeFileSync(join(dir, "secret.txt"), "not for the browser");
afterAll(() => rmSync(dir, { recursive: true, force: true }));

test("serve: the one page over http on 127.0.0.1; any other path, method or file is refused", async () => {
  const s = serve(dir);
  try {
    expect(s.hostname).toBe("127.0.0.1");
    const at = (path: string, init?: RequestInit) => fetch(`http://127.0.0.1:${s.port}${path}`, init);
    for (const path of ["/", "/report.html", "/report.html?x=1#needs-you"]) {
      const r = await at(path);
      expect(r.status).toBe(200);
      expect(r.headers.get("content-type")).toStartWith("text/html");
      expect(await r.text()).toStartWith("<!doctype html>");
    }
    for (const path of ["/secret.txt", "/serve.json", "/../secret.txt", "/%2e%2e/secret.txt", "/etc/passwd", "/report.html/", "/index.html"])
      expect((await at(path)).status).toBe(404);
    // A path the URL normalizes to the page ("/./report.html") gets the page: the request's path is only ever compared
    // with two fixed strings, so nothing else can come back.
    expect(await (await at("/./report.html")).text()).toStartWith("<!doctype html>");
    for (const method of ["POST", "PUT", "DELETE"]) expect((await at("/report.html", { method })).status).toBe(405);
  } finally { s.stop(true); }
});

test("serve: the ensure mode starts one server, prints its port, and reuses it", async () => {
  const run = () => Bun.spawnSync(["bun", resolve("mod/serve/serve.ts"), dir]);
  const a = run();
  expect(a.exitCode).toBe(0);
  const port = Number(a.stdout.toString().trim());
  try {
    expect((await fetch(`http://127.0.0.1:${port}/report.html`)).status).toBe(200);
    expect(Number(run().stdout.toString().trim())).toBe(port);   // the same server, not a second
  } finally {
    process.kill((JSON.parse(readFileSync(join(dir, "serve.json"), "utf8")) as { pid: number }).pid);
  }
}, 30000);
