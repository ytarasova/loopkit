import type { Proc } from "../core/ports";

/** The Bun Proc: runs argv in cwd. A missing program answers 127; a run past timeoutMs is killed and answers timedOut. */
export function bunProc(cwd: string): Proc {
  return {
    async run(argv, opts = {}) {
      let p;
      try {
        p = Bun.spawn(argv, { cwd, stdin: opts.input === undefined ? "ignore" : new TextEncoder().encode(opts.input), stdout: "pipe", stderr: "pipe" });
      } catch (e) {
        if ((e as { code?: string }).code === "ENOENT") return { code: 127, stdout: "", stderr: `${argv[0]}: not found`, timedOut: false };
        throw e;
      }
      let timedOut = false;
      // ponytail: kills the direct child only; a grandchild holding the pipes keeps the read open. Kill the process group if a check tool needs it.
      const timer = opts.timeoutMs === undefined ? undefined : setTimeout(() => { timedOut = true; p.kill(); }, opts.timeoutMs);
      const [stdout, stderr, code] = await Promise.all([new Response(p.stdout).text(), new Response(p.stderr).text(), p.exited]);
      clearTimeout(timer);
      return { code, stdout, stderr, timedOut };
    },
  };
}
