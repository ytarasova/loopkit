import type { Connector, Proc, Store } from "../core/ports";
/**
 * A Store in git refs, outside the working folder and the index. Each work item is a ref whose tip tree holds
 * records.jsonl and evidence/<hash> for unversioned evidence whose hash names a blob or tree in the repo.
 */
export declare function gitRefsStore(proc: Proc): Store;
/** The git refs store as a connector: its ref namespace reads and an object can be written. */
export declare const gitRefsConnector: (proc: Proc) => Connector;
