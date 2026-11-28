import type { City, Report } from './types';

/** Data embedded by the single-file share build (scripts/build-share.mjs aliases this module).
 * In the normal local build it stays null and every request goes to the local service. */
export interface ShareSnapshot {
  exported_at:string;
  cities:{cities:City[];demo:City};
  reports:Record<string,Report>;
  methodology:Record<string,unknown>;
}
const snapshot:ShareSnapshot|null=null;
export default snapshot;
