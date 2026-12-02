import type { Module } from "../module";
import { check } from "./check";
import { evidence } from "./evidence";
import { graph } from "./graph";
import { outcome } from "./outcome";
import { personReview } from "./person-review";
import { review } from "./review";

/** The core's modules, in the order doctor lists them. */
export const CORE_MODULES: Module[] = [outcome, graph, evidence, check, review, personReview];
