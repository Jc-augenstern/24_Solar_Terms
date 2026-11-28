import { useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from 'react';
import { labels, type Status } from './types';
import { PENTADS, TERM_NAMES } from './shared';
import type { Origin } from './motion';

export type RulerTerm={id:string;name:string;order:number;status:Status;score:number|null;display:string};
type Props={
  /** Report terms sorted by order; omitted on the landing page. */
  terms?:RulerTerm[];
  /** Term highlighted from outside (e.g. a hovered card). */
  hot?:string|null;
  onHot?:(id:string|null)=>void;
  onPick?:(id:string,origin:Origin)=>void;
  /** Slot to rest on when nothing is hovered (landing: today's pentad). */
  rest?:number|null;
  focus?:Status|null;
};
const SLOTS=72;

/** 七十二候刻度尺: 72 pentad ticks, every third one a solar term.
 * In a report the term tick height is its index score; the pointer magnifies nearby ticks. */
export function Ruler({terms,hot,onHot,onPick,rest=null,focus=null}:Props) {
  const box=useRef<HTMLDivElement>(null),lastTerm=useRef<number|null>(null);
  const [pointer,setPointer]=useState<number|null>(null);
  const hotIndex=hot&&terms?terms.findIndex(t=>t.id===hot):-1;
  const active=pointer??(hotIndex>=0?hotIndex*3+1:rest);
  const slotAt=(e:{clientX:number})=>{const r=box.current!.getBoundingClientRect();return Math.max(0,Math.min(SLOTS-1,Math.floor((e.clientX-r.left)/r.width*SLOTS)))};
  function move(e:ReactPointerEvent){
    const slot=slotAt(e),term=Math.floor(slot/3);
    setPointer(slot);
    if(terms&&onHot&&term!==lastTerm.current){lastTerm.current=term;onHot(terms[term]?.id??null)}
  }
  function leave(){setPointer(null);if(lastTerm.current!==null){lastTerm.current=null;onHot?.(null)}}
  const termOf=(slot:number)=>Math.floor(slot/3);
  const pill=active==null?null:terms
    ?(()=>{const t=terms[termOf(active)];return t?`${t.name} · ${t.score==null?'无评级':t.display} · ${labels[t.status]}`:null})()
    :`${pointer==null&&active===rest?'今日 · ':''}${TERM_NAMES[termOf(active)]} · ${PENTADS[active%3]}`;
  return <div className={`ruler${terms?' ruler-report':' ruler-landing'}${pointer!=null?' is-scrubbing':''}`} data-focus={focus||undefined} aria-hidden="true">
    <div className="ruler-ticks" ref={box} onPointerMove={move} onPointerLeave={leave} onPointerCancel={leave}
      onClick={e=>{if(!terms||!onPick)return;const t=terms[termOf(slotAt(e))];if(t)onPick(t.id,{x:e.clientX,y:e.clientY})}}>
      {pill&&active!=null&&<span className="ruler-pill" style={{left:`${(active+.5)/SLOTS*100}%`,transform:`translateX(${active<8?-10:active>63?-90:-50}%)`}}>{pill}</span>}
      {Array.from({length:SLOTS},(_,slot)=>{
        const major=slot%3===0,t=terms?.[termOf(slot)];
        const h=major?(t?(t.score==null?22:26+t.score*.92):56):(t?14:22);
        const d=active==null?99:Math.abs(slot-active),b=Math.exp(-d*d/14);
        return <span key={slot} className={`tick${major?' tick-major':''}${t&&major?` s-${t.status}`:''}${active!=null&&termOf(slot)===termOf(active)&&major?' is-hot':''}`}
          style={{'--h':`${h.toFixed(1)}px`,'--b':b.toFixed(3),'--i':slot} as CSSProperties}/>;
      })}
    </div>
    <div className="ruler-labels">{(terms?terms.map(t=>t.name):TERM_NAMES).map((name,i)=><span key={name} className={active!=null&&termOf(active)===i?'is-hot':''} style={{gridColumn:`${i*3+1} / span 1`}}>{name}</span>)}</div>
  </div>;
}
