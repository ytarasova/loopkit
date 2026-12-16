import type { Finding } from "../core/module";
import type { Connector, Proc, ProcResult, Reader } from "../core/ports";

/**
 * bun test's report, read from stdout and stderr together. No test collected (a "0 pass" with no fail, or "No tests
 * found") is unchecked. Exit 0 is clean only with a positive pass count; with none it is unchecked. Otherwise the
 * "(fail)" lines, each once and without their timing, are the findings. A failed run with no "(fail)" line could not
 * be read: unchecked, with its last lines.
 */
const bunTest: Reader = r => {
  const out = `${r.stdout}\n${r.stderr}`;
  if (/No tests found/.test(out) || (/^\s*0 pass/m.test(out) && !/^\s*[1-9]\d* fail/m.test(out)))
    return { status: "unchecked", findings: ["bun test collected no tests"] };
  if (r.code === 0) return /^\s*[1-9]\d* pass/m.test(out) ? { status: "clean", findings: [] }
    : { status: "unchecked", findings: ["bun test exited 0 with no passing test reported"] };
  const lines = out.split("\n").map(l => l.trim()).filter(Boolean);
  // The timing ("[0.19ms]", "[1.20s]") differs run to run; without it the same failure reads the same.
  const fails = [...new Set(lines.filter(l => l.startsWith("(fail)")).map(l => l.replace(/\s*\[[\d.]+m?s\]$/, "")))];
  if (fails.length) return { status: "findings", findings: fails };
  return { status: "unchecked", findings: [`bun test exited ${r.code} with no (fail) line`, ...lines.slice(-5)] };
};

// What a piece of evidence shows, for the model review (ports.proof). live: a run of the work itself, a program that is
// no test runner or other assurance check (a curl, the product's own CLI), an HTTP response, or an image. tests: only
// test runners and assurance checks (a linter, a typecheck, a scan, an audit, a mutation run), or with no command what
// runners print, or a link to a CI run. other: anything else (notes, a patch, a link to a PR). A command is a "$ " line,
// a line starting with an HTTP client, or the first line of a fenced block with no "$ " (commands, below), split at && || ; and |; each program is read where it starts, after env
// assignments and launchers (time, env, sudo, npx, bunx, uvx, python -m), and shell plumbing (cd, tail, tee) is set aside.
const RUNNER = new RegExp(String.raw`^(?:(?:(?:yarn|pnpm|bun)\s+(?:run\s+)?)?(?:pytest|py\.test|jest|vitest|mocha|jasmine|karma|ava|rspec|phpunit|unittest|nose2?|tox|nox|ctest)(?=\s|$)`
  + String.raw`|(?:playwright|cypress|go|cargo|bun|deno|dotnet|mvn|gradle|\./gradlew|gradlew|swift|mix|npm|yarn|pnpm|make|just|rake)\s+(?:run\s+)?tests?(?=\s|$|:)`
  + String.raw`|(?:python3?\s+)?(?:\S*\/)?test_\w+\.py(?=\s|$)|(?:bin\/)?rails\s+test(?=\s|$)|node\s+--test(?=\s|$)`
  + String.raw`|php\s+artisan\s+test(?=\s|$)|(?:flutter|dart)\s+test(?=\s|$)`
  + String.raw`|(?:tsc|eslint|biome|prettier|ruff|mypy|pyright|gitleaks|trufflehog|semgrep|bandit|stryker|mutmut|mutant)(?=\s|$)`
  + String.raw`|(?:npm|bun|pnpm|yarn|make|just)\s+(?:run\s+)?(?:lint|typecheck|type-check|check|format|coverage|audit)(?=\s|$|:)`
  + String.raw`|go\s+vet(?=\s|$)|golangci-lint(?=\s|$)|cargo\s+(?:clippy|fmt|audit)(?=\s|$)|coverage(?=\s|$)|pip-audit(?=\s|$))`, "i");
const PLUMBING = /^(?:cd|tail|head|tee|grep|cat|echo|ls|sort|wc|sed|awk|true|export|source|set)(?=\s|$)/;
const LAUNCHER = /^(?:(?:\w+=\S*|time|env|sudo|nohup)\s+)*(?:(?:npx|bunx|uvx|(?:pnpm|npm)\s+exec|(?:uv|poetry|pipenv)\s+run|bundle\s+exec|python3?\s+-m)\s+)?/;
const COMMAND = /^[ \t]*(?:\$ (.*)|((?:curl|wget|http|https|httpie|xh)\s.*))$/gm;   // indented too, as under a numbered step
// An image shown: embedded, or an https URL to an image file anywhere in the text, linked or bare.
const IMAGE = /!\[[^\]\n]*\]\(\s*https?:\/\/|<img\s[^>]*src=["']https?:\/\/|https?:\/\/[^\s)>"']+\.(?:png|jpe?g|gif|webp|svg)(?:[?#][^\s)>"']*)?(?=[\s)>"']|$)/i;
const IMAGE_FILE = /\.(?:png|jpe?g|gif|webp|svg)(?:[?#]\S*)?$/i;
const HTTP_RESPONSE = /^[ \t]*HTTP\/[\d.]+ \d{3}\b/m;
const TEST_OUTPUT = /^[ \t=]*\d+ (?:passed|passing|pass)\b|^Ran \d+ tests?\b|^test result: |^(?:PASS|FAIL)\s+\S+\.(?:test|spec)\.\w+|^Tests?:?\s+\d+ passed|^ok\s+\S+\s+[\d.]+m?s\b/im;
const CI_RUN = /^\s*https?:\/\/\S+\/(?:actions\/runs|jobs?|builds?|pipelines)\/\d+\S*\s*$/;
/** What the piece of evidence at `address`, holding `text`, shows: a live run, only tests, or neither. */
export function proofOf(text: string, address = ""): "live" | "tests" | "other" {
  if (IMAGE_FILE.test(address) || IMAGE_FILE.test(text.trim())) return "live";
  // A step file or a PR body: what is under "## Assurance" is assurance whatever runs it; only the rest can show a run.
  const assurance = ASSURANCE.exec(text)?.[0] ?? "", shown = text.replace(assurance, "");
  if (IMAGE.test(shown) || HTTP_RESPONSE.test(shown)) return "live";
  const programs = commands(shown).flatMap(c => c.split(/&&|\|\||;|\|/))
    .map(p => p.trim().replace(LAUNCHER, "")).filter(p => p && !PLUMBING.test(p));
  if (programs.some(p => !RUNNER.test(p))) return "live";
  return assurance.trim() || programs.length || TEST_OUTPUT.test(shown) || CI_RUN.test(shown) ? "tests" : "other";
}
const ASSURANCE = /^##\s+Assurance\b[^\n]*\n[\s\S]*?(?=^##\s|^###\s+UC\d|(?![\s\S]))/im;   // to the next section, or a use case's heading
/**
 * The commands in a text: each "$ " line, each line starting with an HTTP client, and the first line of each fenced
 * block that marks none with "$ " and is not a runner's output. Fences are read open and closed, so a closing one never
 * opens a block.
 */
function commands(text: string): string[] {
  const out = [...text.matchAll(COMMAND)].map(m => m[1] ?? m[2]!);
  let open = false;
  text.split("\n").forEach((line, i, lines) => {
    if (!line.trimStart().startsWith("```")) return;
    open = !open;
    const first = lines[i + 1]?.trim();
    if (open && first && !first.startsWith("```") && !first.startsWith("$ ") && !TEST_OUTPUT.test(first)
      && !/^[ \t=]*(?:=+|-+)\s|^\s*\d+\s+\w+\s*$/.test(first)) out.push(first);
  });
  return out;
}
/** Whether a piece of evidence is only a test run. */
export const testRunOnly = (text: string, address = "") => proofOf(text, address) === "tests";

/**
 * Any program: exit 0 is clean; any other code is a finding saying so, with the last lines it printed. Those lines are
 * context, not one failure each (unnamed): a new failure can leave the code and the tail as they were on the base.
 */
const exitCode: Reader = Object.assign((r: ProcResult) => r.code === 0 ? { status: "clean" as const, findings: [] }
  : { status: "findings" as const, findings: [`exited ${r.code}`, ...`${r.stdout}\n${r.stderr}`.split("\n").map(l => l.trim()).filter(Boolean).slice(-5)] },
  { unnamed: true as const });

// Each key a finding may carry, with the values it takes (any string where none are listed).
const FINDING: Record<string, string[] | undefined> = { text: undefined, tag: undefined, about: undefined,
  severity: ["important", "nit", "pre-existing"], to: ["worker", "person"] };
const isFinding = (f: unknown) => typeof f === "string" || (typeof f === "object" && f !== null && typeof (f as Finding).text === "string"
  && Object.entries(f).every(([k, v]) => k in FINDING && typeof v === "string" && (FINDING[k] ?? [v]).includes(v)));
/**
 * A program that prints a Result as JSON on stdout: `{ "status": ..., "findings": [...] }`, each finding a text or
 * `{ "text", "severity"?, "to"?, "tag"?, "about"? }`. clean has no findings; findings has at least one; unchecked
 * says why in them or not. Anything else is unchecked, with what it printed.
 */
const resultJson: Reader = r => {
  const bad = { status: "unchecked" as const, findings: [`the program did not print a Result: ${r.stdout.trim().slice(0, 200) || `exit ${r.code}`}`] };
  let x: { status?: unknown; findings?: unknown };
  try { x = JSON.parse(r.stdout); } catch { return bad; }
  if (typeof x !== "object" || x === null || !Array.isArray(x.findings) || !x.findings.every(isFinding)) return bad;
  const n = x.findings.length;
  if (!((x.status === "clean" && !n) || (x.status === "findings" && n) || x.status === "unchecked")) return bad;
  return { status: x.status, findings: x.findings as (string | Finding)[] };
};

/** One reader per check tool, keyed by the name a blueprint row gives in `with.tool`. A second tool is one more key. */
export const readers = { "bun-test": bunTest, "exit-code": exitCode, "result-json": resultJson } satisfies Record<string, Reader>;

/**
 * Each check tool as a connector of kind "tool", named as its reader: healthy when its program runs. exit-code and
 * result-json read whatever program the row runs, so they are always healthy; a program not found is the row's own
 * unchecked judgement.
 */
export const toolConnectors = (proc: Proc): Connector[] => [{ name: "bun-test", kind: "tool", async check() {
  const r = await proc.run(["bun", "--version"], { timeoutMs: 15000 });
  return r.code === 0 ? { ok: true, version: r.stdout.trim(), detail: "runs bun test" } : { ok: false, detail: `bun is not installed: ${r.stderr.trim()}` };
} }, ...[["exit-code", "reads the exit code of the module's program"], ["result-json", "reads the Result the module's program prints"]]
  .map(([name, detail]) => ({ name: name!, kind: "tool", check: async () => ({ ok: true, detail: detail! }) }))];
