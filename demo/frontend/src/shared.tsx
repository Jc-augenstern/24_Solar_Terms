import type { ReactNode } from 'react';
import { DEMO_NOTE, labels, type City, type Status } from './types';

export const STATES:Status[]=['alive','critical','departed','insufficient_data'];
export const SEASONS=['春','夏','秋','冬'] as const;
export const SEASON_EN=['Spring','Summer','Autumn','Winter'];
/** Order 1–24, starting from 立春, matching report term order. */
export const TERM_NAMES=['立春','雨水','惊蛰','春分','清明','谷雨','立夏','小满','芒种','夏至','小暑','大暑','立秋','处暑','白露','秋分','寒露','霜降','立冬','小雪','大雪','冬至','小寒','大寒'];
export const PENTADS=['初候','二候','三候'];

const STATUS_LABEL:Record<string,string>={ready:'真实报告可用',preparing:'数据准备中',running:'数据准备中',acquisition_blocked:'获取受阻',blocked:'获取受阻',failed:'获取受阻',invalid_report:'报告校验失败',report_missing:'报告文件缺失',not_connected:'尚未完成接入'};
const STATUS_SHORT:Record<string,string>={ready:'可读',preparing:'准备中',running:'准备中',acquisition_blocked:'受阻',blocked:'受阻',failed:'受阻',invalid_report:'校验失败',report_missing:'缺失',not_connected:'未接入'};
export const cityStatusLabel=(status:string)=>STATUS_LABEL[status]||'尚未完成接入';
export const cityStatusShort=(status:string)=>STATUS_SHORT[status]||'未接入';
export const cityCategory=(city:City)=>city.category_label||city.category||'城市';
export const errorText=(e:unknown)=>e instanceof Error?e.message:'操作失败，请重试。';
export const pad=(n:number)=>String(n).padStart(2,'0');

export function StatusTag({status}:{status:Status}) {
  return <span className={`status status-${status}`}><i aria-hidden="true"/>{labels[status]}</span>;
}
export function DemoNotice() {
  return <div className="demo-notice"><span aria-hidden="true" className="demo-mark">样例</span>{DEMO_NOTE}</div>;
}
export function ErrorNotice({children,retry}:{children:ReactNode;retry?:()=>void}) {
  return <div className="error-notice" role="alert"><p>{children}</p>{retry&&<button className="link-button" onClick={retry}>重新尝试</button>}</div>;
}
/** Thin score track with the two band boundaries (40, 70). Purely presentational. */
export function ScoreTrack({score,status,scale=false}:{score:number|null;status:Status;scale?:boolean}) {
  return <span className={`track track-${status}${scale?' track-scaled':''}`} aria-hidden="true">
    <span className="track-bar"><b style={{width:`${Math.max(0,Math.min(100,score??0))}%`}}/><em style={{left:'40%'}}/><em style={{left:'70%'}}/></span>
    {scale&&<span className="track-scale"><span style={{left:'0%'}}>0</span><span style={{left:'20%'}}>已故</span><span style={{left:'40%'}}>40</span><span style={{left:'55%'}}>病危</span><span style={{left:'70%'}}>70</span><span style={{left:'85%'}}>健在</span><span style={{left:'100%'}}>100</span></span>}
  </span>;
}

/** Approximate Gregorian start dates (month, day) for orders 1–24; used only for the decorative "today" marker. */
const STARTS:[number,number][]=[[2,4],[2,19],[3,5],[3,20],[4,4],[4,20],[5,5],[5,21],[6,5],[6,21],[7,7],[7,22],[8,7],[8,23],[9,7],[9,23],[10,8],[10,23],[11,7],[11,22],[12,7],[12,21],[1,5],[1,20]];
export function todaySlot(now=new Date()):number {
  const day=86400000;
  let best=0,bestStart=-Infinity;
  for(const year of [now.getFullYear()-1,now.getFullYear()])STARTS.forEach(([m,d],i)=>{const start=new Date(year,m-1,d).getTime();if(start<=now.getTime()&&start>bestStart){bestStart=start;best=i}});
  const pentad=Math.min(2,Math.floor((now.getTime()-bestStart)/day/5));
  return best*3+pentad;
}
