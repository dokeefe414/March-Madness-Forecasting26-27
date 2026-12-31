const base = process.env.NEXT_PUBLIC_BASE_PATH || "";

export async function loadDashboardLedger<T>(): Promise<T> {
  let response = await fetch(base + "/current/dashboard-ledger.json", {cache:"no-store"});
  if (response.status === 404) {
    response = await fetch(base + "/forecasts/index.json", {cache:"no-store"});
  }
  if (!response.ok) throw new Error("The published forecast ledger is unavailable.");
  return response.json();
}

export type ConferencePick = {
  home:string; away:string; start:string; captured:string; snapshotId:string;
  elo:number; adjusted:number; through:string; cohort:string; change:"same"|"changed"|"even";
};
export type ConferencePeers = {games:number; eloBrier:number; adjustedBrier:number};
