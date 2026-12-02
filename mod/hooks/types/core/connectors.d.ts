import { type Blueprint } from "./blueprint";
import { type Host } from "./host";
import type { Module } from "./module";
import type { Connector, ConnectorCheck, Ports } from "./ports";
/** A connector's check; a check that throws is unhealthy, with its message as the detail. */
export declare function checked(c: Connector): Promise<ConnectorCheck>;
/**
 * Why a module needing these connectors cannot run: the first need with no healthy connector. A need is a kind, or a
 * kind and the one connector of it by name. Undefined when all have one. The connector a detail belongs to is named,
 * "model (cli): not installed", when several of the kind are unhealthy, or when `named` (doctor, which lists the
 * connectors by kind and name, so the reader can find the one to fix); a lone detail otherwise speaks for itself.
 */
export declare function needs(connectors: Connector[], kinds: ReturnType<Module["needs"]>, named?: boolean): Promise<string | undefined>;
/**
 * The connectors as a blueprint uses them: a model connector checks the model that blueprint names (none: no model).
 * With `why` (no blueprint accepted, so no model is set), a model connector is unhealthy for it and checks nothing.
 */
export declare const boundTo: (connectors: Connector[], f: Pick<Blueprint, "model">, why?: string) => Connector[];
/** The connectors with each check run at most once, however many times it is asked. */
export declare const once: (connectors: Connector[]) => Connector[];
export type Doctor = {
    connectors: {
        kind: string;
        name: string;
        ok: boolean;
        version?: string;
        detail: string;
        users: string[];
    }[];
    modules: {
        name: string;
        why?: string;
    }[];
    hosts: Host[];
    styles: string[];
    rows: {
        name: string;
        engaged?: string;
        why?: string;
    }[];
    blueprint: string;
    authorship: string;
};
/**
 * Each connector (its kind, health and the modules using it), each module with its status, the hosts in use, then each
 * row of the blueprint with its module, triggers, mode and health. With the hosts in use given, a trigger none of them
 * fires, nor the core, is marked. Each check runs once.
 */
export declare function doctorRows(connectors: Connector[], modules: Module[], blueprint: Blueprint, hosts?: Host[]): Promise<Omit<Doctor, "authorship" | "blueprint"> & {
    once: Connector[];
}>;
/**
 * What doctor reports: each connector, module and row of the blueprint (doctorRows), then the authorship coverage of the
 * work item `item` gives. A blueprint that cannot be read is said on its row; a store that cannot be read, on authorship.
 */
export declare function doctor(ports: Ports, item: () => Promise<string | undefined>): Promise<Doctor>;
/** One line per connector, then the kinds of module under "kinds:", one line per host in use, where the blueprint comes from, one per module of the blueprint ("module engine-tests (kind check), …"), then the authorship counts. */
export declare const doctorText: (d: Doctor) => string;
