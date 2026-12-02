import type { Connector, Proc, Store } from "../core/ports";
/**
 * A Store in git refs, outside the working folder and the index. Each work item is a ref whose tip tree holds
 * records.jsonl only. The content its unversioned evidence names (a blob or a tree in the repo) is kept under LOCAL.
 */
export declare function gitRefsStore(proc: Proc): Store;
/**
 * One-off, for an item ref written before evidence content moved out (its commits' trees hold evidence/). Records are
 * only added, never edited, so the ref is rebuilt, not edited: the same chain of records.jsonl, commit by commit, with
 * each commit's dates and the loopkit identity, and no evidence/. The old tip is kept, never pushed, at
 * refs/loopkit-local/backup/<item>-<old tip>; its evidence entries join the local evidence ref. A writer that moves the
 * ref meanwhile makes it throw; run it again. Gives the items rebuilt.
 */
export declare function moveSnapshots(proc: Proc): Promise<string[]>;
/** The git refs store as a connector: its ref namespace reads and an object can be written. */
export declare const gitRefsConnector: (proc: Proc) => Connector;
