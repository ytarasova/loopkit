import type { Writer } from "../core/records";

/**
 * Who is acting. An agent's shell (CLAUDECODE set), LOOPKIT_ACTOR=agent, or no terminal is an agent; only a terminal
 * with neither is the person `name`. Nothing in the environment turns an agent into a person.
 */
export function actorFrom(env: Record<string, string | undefined>, isTerminal: boolean, name: string): Writer {
  const agent = env.CLAUDECODE !== undefined || env.LOOPKIT_ACTOR === "agent" || !isTerminal;
  return agent ? { kind: "agent", name: "agent" } : { kind: "person", name };
}

/** What CI services set in the environment, one name each: any of them set, no person drives the run. The one table. */
export const CI_MARKERS = ["CI", "GITHUB_ACTIONS", "GITLAB_CI", "BUILDKITE", "CIRCLECI", "JENKINS_URL", "TEAMCITY_VERSION",
  "TF_BUILD", "TRAVIS", "BITBUCKET_BUILD_NUMBER", "CODEBUILD_BUILD_ID", "DRONE", "APPVEYOR"];
/**
 * For a host that cannot read its environment by name (the mod): a program printing the value of each CI marker set,
 * one `printenv` per name (the BSD printenv of macOS reads only its first), the names as arguments, never in the script.
 * `ciIn` reads what it printed: a value, or a run that failed, is CI.
 */
export const CI_PROBE = ["sh", "-c", 'for k do printenv "$k"; done; exit 0', "sh", ...CI_MARKERS];
export const ciIn = (r: { code: number; stdout: string }) => r.code !== 0 || r.stdout.split("\n").some(l => l.trim() !== "");
/** Whether a CI marker is set in `env`. */
export const inCI = (env: Record<string, string | undefined>) => CI_MARKERS.some(k => env[k]);
/**
 * Whether a person drives this run of the CLI (Ports.interactive): a person at a terminal as actorFrom tells one (an
 * agent's shell never is, a terminal or not), no CI marker set, and never `tick`, which an outside schedule calls.
 */
export const interactiveFrom = (env: Record<string, string | undefined>, isTerminal: boolean, command: string | undefined) =>
  actorFrom(env, isTerminal, "").kind === "person" && command !== "tick" && !inCI(env);
