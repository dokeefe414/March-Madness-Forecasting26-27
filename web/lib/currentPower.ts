/** Display-only current-season rankings. Never overwrite production model inputs. */
import type {RatingsDataset,Team} from "./models";

export type Elo3Components={rawElo:number;reliableElo:number;prior:number;reliability:number;sos:number;form:number;efficiency:number;fourFactors:number;power:number;games:number;boxGames:number;fourFactorGames:number};
type Elo3Team={teamId:string;name:string;rating:number;rank:number;components?:Elo3Components};
export type Elo3Dataset={schemaVersion:number;season:number;model?:string;modelVersion?:string;historicalResearchEligible?:boolean;automaticPromotion?:boolean;selectedConfig?:number[];retrievedAtUtc:string;lastGameDate?:string;teams:Elo3Team[]};
export type PowerTeam=Team&{displayRank:number;displayRating:number;elo3Components?:Elo3Components};
export const fallbackMessage="Elo 3.0 is unavailable or out of sync. Showing original game-aware Elo ratings on both pages; no mixed-model ranks.";

const responsiveConfig=[24,.5,72,.55];
export function resolvePower(data:RatingsDataset, candidate:unknown, responsive?:unknown) {
  const v=candidate as Elo3Dataset|null;
  const upgraded=responsive as Elo3Dataset|null;
  const originals=new Map(data.teams.map(t=>[t.teamId,t]));
  const validDataset=(v:Elo3Dataset|null|undefined)=>!!v&&v.schemaVersion===1&&v.season===2027&&
    typeof data.retrievedAtUtc==="string"&&v.retrievedAtUtc===data.retrievedAtUtc&&
    (!v.lastGameDate||!data.lastGameDate||v.lastGameDate===data.lastGameDate)&&
    Array.isArray(v.teams)&&v.teams.length===data.teams.length&&
    originals.size===data.teams.length&&
    new Set(v.teams.map(t=>t?.teamId)).size===data.teams.length&&
    new Set(v.teams.map(t=>t?.rank)).size===data.teams.length&&
    v.teams.every(t=>t&&originals.has(t.teamId)&&originals.get(t.teamId)?.name===t.name&&
      Number.isFinite(t.rating)&&t.rating>0&&Number.isInteger(t.rank)&&t.rank>=1&&t.rank<=data.teams.length)&&
    [...v.teams].sort((a,b)=>a.rank-b.rank).every((t,i,arr)=>i===0||arr[i-1].rating>=t.rating);
  const valid=!!v&&v.model==="elo3"&&validDataset(v);
  const responsiveValid=!!upgraded&&upgraded.modelVersion==="elo3-responsive-v1"&&upgraded.historicalResearchEligible===true&&upgraded.automaticPromotion===false&&
    upgraded.lastGameDate===data.lastGameDate&&JSON.stringify(upgraded.selectedConfig)===JSON.stringify(responsiveConfig)&&validDataset(upgraded)&&
    upgraded.teams.every(t=>!!t.components&&["rawElo","reliableElo","prior","reliability","sos","form","efficiency","fourFactors","power","games","boxGames","fourFactorGames"].every(k=>Number.isFinite(t.components![k as keyof Elo3Components]))&&Math.abs(t.components!.power-t.rating)<=.011);
  const chosen=responsiveValid?upgraded:valid?v:null;
  const index=new Map(chosen?chosen.teams.map(t=>[t.teamId,t]):[]);
  const teams:PowerTeam[]=data.teams.map(t=>{
    const power=index.get(t.teamId);
    return {...t,displayRank:power?.rank??t.rank,displayRating:power?.rating??t.rating,elo3Components:power?.components};
  }).sort((a,b)=>a.displayRank-b.displayRank||a.teamId.localeCompare(b.teamId));
  return {data,teams,isElo3:!!chosen,isResponsive:responsiveValid,label:responsiveValid?"Elo 3.1 Responsive":valid?"Elo 3.0":"Original game-aware Elo",
    warning:responsiveValid?"":valid?"Responsive Elo is unavailable or not validated for this snapshot. Showing original Elo 3.0 consistently.":fallbackMessage};
}

export type CurrentPower=ReturnType<typeof resolvePower>;

/** Shared atomic pair of artifacts; both pages apply exactly the same checks. */
export async function loadCurrentPower(base:string):Promise<CurrentPower>{
  const [data,v3,responsive]=await Promise.all([
    fetch(base+"/current/2027.json",{cache:"no-store"}).then(r=>{
      if(!r.ok)throw Error("Current ratings unavailable");
      return r.json() as Promise<RatingsDataset>;
    }),
    fetch(base+"/current/elo-v3-teams.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).catch(()=>null),
    fetch(base+"/current/elo-responsive-teams.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).catch(()=>null)
  ]);
  if(data.mode!=="current"||data.season!==2027||!data.retrievedAtUtc||!Array.isArray(data.teams)||!data.teams.length||
    data.teams.some(t=>!t.teamId||!Number.isFinite(t.rating)||!Number.isInteger(t.rank)))
    throw Error("Current-season source record failed validation.");
  return resolvePower(data,v3,responsive);
}
