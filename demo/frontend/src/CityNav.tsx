import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { City } from './types';
import { cityCategory, cityStatusLabel, cityStatusShort } from './shared';

type Props={cities:City[];demo:City|null;selected:City|null;error:ReactNode;onChoose:(city:City)=>void;onRefresh:()=>void;onMethod:()=>void};

/** Left rail in the spirit of a quiet text index: groups, plain rows, a dot marks the current city. */
export function CityNav({cities,demo,selected,error,onChoose,onRefresh,onMethod}:Props) {
  const [query,setQuery]=useState('');
  const list=useRef<HTMLElement>(null);
  const filtered=useMemo(()=>{const q=query.trim().toLocaleLowerCase();return cities.filter(c=>[c.name,c.region,c.id,...(c.aliases||[])].some(s=>s?.toLocaleLowerCase().includes(q)))},[cities,query]);
  const groups=useMemo(()=>{const m=new Map<string,City[]>();for(const c of filtered){const k=cityCategory(c);m.set(k,[...(m.get(k)||[]),c])}return [...m]},[filtered]);
  const ready=cities.filter(c=>c.data_status==='ready').length;
  const locate=()=>{const box=list.current,row=box?.querySelector<HTMLElement>('[aria-current="true"]');if(box&&row){const b=box.getBoundingClientRect(),r=row.getBoundingClientRect();if(r.top<b.top||r.bottom>b.bottom)box.scrollTop+=r.top-b.top-box.clientHeight/2+row.offsetHeight/2}};
  useEffect(locate,[selected?.id,query]);
  return <div className="nav">
    <div className="nav-head">
      <p className="mono eyebrow">01 — 选择家乡</p>
      <p className="city-coverage"><span><b>{ready}</b> / {cities.length||34} 城有真实报告</span><button className="link-button" onClick={onRefresh}>刷新状态</button></p>
    </div>
    {error?<div className="nav-error">{error}</div>:<>
      <div className="search"><span aria-hidden="true">⌕</span><input type="search" aria-label="搜索城市或省级地区" value={query} onChange={e=>setQuery(e.target.value)} placeholder="城市、省份或拼音" autoComplete="off"/></div>
      {selected&&selected.id!=='demo'&&<p className="current-city">正在查看 <strong>{selected.name}</strong><span>{selected.region}</span><button className="link-button" onClick={()=>{setQuery('');requestAnimationFrame(locate)}}>定位</button></p>}
      <label className="mobile-city"><span className="mono">选择家乡档案</span><select aria-label="选择家乡城市" value={filtered.some(c=>c.id===selected?.id)?selected?.id||'':''} onChange={e=>{const c=cities.find(c=>c.id===e.target.value);if(c)onChoose(c)}}>
        <option value="" disabled>{filtered.length?'选择城市':'没有匹配城市'}</option>
        {groups.map(([group,items])=><optgroup label={group} key={group}>{items.map(c=><option value={c.id} key={c.id}>{c.name} · {c.region} · {cityStatusLabel(c.data_status)}</option>)}</optgroup>)}
      </select></label>
      <nav className="city-list" aria-label="城市选择" ref={list}>
        {groups.map(([group,items])=><section className="city-group" key={group}><h3><span>{group}</span><span className="mono">{items.length}</span></h3>
          {items.map(c=><button key={c.id} className={`city-button${c.data_status==='ready'?' is-ready':''}${selected?.id===c.id?' selected':''}`} onClick={()=>onChoose(c)} aria-label={`选择${c.name}`} aria-current={selected?.id===c.id?'true':undefined} title={c.reason||cityStatusLabel(c.data_status)}>
            <span className="city-name">{c.name}</span><span className="city-region">{c.region}</span><span className="city-state">{cityStatusShort(c.data_status)}</span>
          </button>)}
        </section>)}
        {!filtered.length&&<p className="city-empty" role="status">没有匹配城市。<button className="link-button" onClick={()=>setQuery('')}>查看全部</button></p>}
      </nav>
    </>}
    <div className="sample-card">
      <p className="mono eyebrow">开发与交互验证</p>
      <p>样例城为虚构数据，不计入真实城市覆盖。</p>
      <button className={`pill-button sample-button${selected?.id==='demo'?' selected':''}`} onClick={()=>demo&&onChoose(demo)} disabled={!demo}>进入独立样例<span aria-hidden="true">→</span></button>
    </div>
    <button className="link-button nav-method" onClick={onMethod}>阅读评级方法 ↗</button>
  </div>;
}
