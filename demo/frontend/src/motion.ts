import { useEffect, useState, type MouseEvent as ReactMouseEvent } from 'react';

// Presentation-only helpers. Nothing here reads or alters report values.
export const reducedMotion=()=>typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches;

export type Origin={x:number;y:number};
/** Pointer position of a click, or the element's centre when activated from the keyboard. */
export function originOf(e:ReactMouseEvent<Element>):Origin {
  if(e.clientX||e.clientY)return {x:e.clientX,y:e.clientY};
  const r=e.currentTarget.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2};
}

/** Counts from 0 to target once; used only for decorative counts, never for index scores. */
export function useCountUp(target:number,duration=900,delay=0):number {
  const [value,setValue]=useState(()=>reducedMotion()?target:0);
  useEffect(()=>{
    if(reducedMotion()){setValue(target);return}
    let frame=0;const begin=performance.now()+delay;
    const step=(now:number)=>{const t=Math.min(1,Math.max(0,(now-begin)/duration));setValue(Math.round(target*(1-Math.pow(1-t,3))));if(t<1)frame=requestAnimationFrame(step)};
    setValue(0);frame=requestAnimationFrame(step);
    return ()=>cancelAnimationFrame(frame);
  },[target,duration,delay]);
  return value;
}

/** Opens a dialog from the point that was clicked. */
export function growFrom(el:HTMLElement,origin:Origin|null|undefined) {
  if(!origin||reducedMotion()||typeof el.animate!=='function')return;
  const r=el.getBoundingClientRect(),o=`${origin.x-r.left}px ${origin.y-r.top}px`;
  el.animate([{transformOrigin:o,transform:'scale(.94) translateY(12px)',opacity:0},{transformOrigin:o,transform:'none',opacity:1}],{duration:460,easing:'cubic-bezier(.22,.8,.24,1)'});
}

/** FLIP: remember card positions before a filter change, then glide survivors and lift newcomers. */
export function captureCards():Map<string,DOMRect> {
  const map=new Map<string,DOMRect>();
  document.querySelectorAll<HTMLElement>('.term-card[data-term]').forEach(el=>map.set(el.dataset.term!,el.getBoundingClientRect()));
  return map;
}
export function playCards(before:Map<string,DOMRect>) {
  if(reducedMotion())return;
  let fresh=0;
  document.querySelectorAll<HTMLElement>('.term-card[data-term]').forEach(el=>{
    if(typeof el.animate!=='function')return;
    const old=before.get(el.dataset.term!),now=el.getBoundingClientRect();
    if(old){const dx=old.left-now.left,dy=old.top-now.top;if(dx||dy)el.animate([{translate:`${dx}px ${dy}px`},{translate:'0 0'}],{duration:520,easing:'cubic-bezier(.22,.8,.24,1)'})}
    else el.animate([{translate:'0 18px',scale:.97},{translate:'0 0',scale:1}],{duration:460,delay:Math.min(fresh++,10)*30,easing:'cubic-bezier(.22,.8,.24,1)',fill:'backwards'});
  });
}
