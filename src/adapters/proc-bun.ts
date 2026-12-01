import type { Proc } from "../core/ports";

/**
 * The Bun Proc: runs argv in cwd. A missing program answers 127. A run past timeoutMs has its whole
 * process group killed and answers timedOut, so a grandchild holding the pipes cannot keep it waiting.
 */
export function bunProc(cwd: string): Proc {
  return {
    async run(argv, opts = {}) {
      let p;
      try {
        p = Bun.spawn(argv, { cwd, env: process.env, detached: true, stdin: opts.input === undefined ? "ignore" : new TextEncoder().encode(opts.input), stdout: "pipe", stderr: "pipe" });
      } catch (e) {
        if ((e as { code?: string }).code === "ENOENT") return { code: 127, stdout: "", stderr: `${argv[0]}: not found`, timedOut: false };
        throw e;
      }
      const pid = p.pid;
      let timedOut = false;
      const timer = opts.timeoutMs === undefined ? undefined : setTimeout(() => {
        timedOut = true;
        try { process.kill(-pid, "SIGKILL"); } catch { /* the group is already gone */ }
      }, opts.timeoutMs);
      const [stdout, stderr, code] = await Promise.all([new Response(p.stdout).text(), new Response(p.stderr).text(), p.exited]);
      clearTimeout(timer);
      return { code, stdout, stderr, timedOut };
    },
  };
}
