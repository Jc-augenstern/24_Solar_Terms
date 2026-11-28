import { useMemo, useState, type MouseEvent as ReactMouseEvent } from 'react';
import { ART_NOTE, DEMO_NOTE, labels, type City, type Report, type Status } from './types';
import { DemoNotice, ErrorNotice, SEASONS, SEASON_EN, STATES, ScoreTrack, StatusTag, TERM_NAMES, cityCategory, cityStatusLabel, pad } from './shared';
import { originOf, useCountUp, type Origin } from './motion';
import { Ruler, type RulerTerm } from './Ruler';

export function EmptyState() {
  return <section className="empty-state">
    <p className="mono eyebrow">地方档案 / 等待翻阅</p>
    <h2>名字仍在日历上，<br/>季节的模样，留在证据里。</h2>
    <p className="muted">从左侧选择家乡查看接入状态，或打开独立样例，体验完整的纪念流程。</p>
    <ol className="ghost-grid" aria-label="二十四节气">{TERM_NAMES.map((name,i)=><li key={name}><span className="mono">{pad(i+1)}</span>{name}</li>)}</ol>
    <p className="art-note">{ART_NOTE}</p>
  </section>;
}

export function LoadingState({name}:{name:string}) {
  return <section className="loading-state" role="status"><span className="loader" aria-hidden="true"><i/><i/><i/><i/><i/></span>正在翻开{name}的档案…</section>;
}

export function UnavailableState({city,error,demo,onRetry,onDemo}:{city:City;error:string;demo:City|null;onRetry:()=>void;onDemo:()=>void}) {
  const title=['not_connected','preparing','acquisition_blocked'].includes(city.data_status)?cityStatusLabel(city.data_status):'报告暂时无法打开';
  return <section className="unavailable-state">
    <p className="mono eyebrow">{city.name} / 档案状态</p>
    <h2>{title}</h2>
    <ErrorNotice retry={onRetry}>{error}</ErrorNotice>
    <p className="muted">报告准备状态表示获取、计算或校验进度；“资料不足”仅用于真实数据计算后未达到质量要求的节气。</p>
    {demo&&<button className="pill-button" onClick={onDemo}>体验独立样例<span aria-hidden="true">→</span></button>}
  </section>;
}

type ReportProps={
  report:Report;city:City;filter:Status|'all';onFilter:(next:Status|'all')=>void;
  onOpen:(id:string,origin:Origin)=>void;exporting:boolean;onPoster:(origin:Origin)=>void;
  exportError:string;onRetryPoster:()=>void;onMethod:()=>void;
};

export function ReportView({report,city,filter,onFilter,onOpen,exporting,onPoster,exportError,onRetryPoster,onMethod}:ReportProps) {
  const [hot,setHot]=useState<string|null>(null),[focus,setFocus]=useState<Status|null>(null);
  const counts=useMemo(()=>Object.fromEntries(STATES.map(s=>[s,report.terms.filter(t=>t.status===s).length])) as Record<Status,number>,[report]);
  const sorted=useMemo(()=>[...report.terms].sort((a,b)=>a.order-b.order),[report]);
  const ruler=useMemo<RulerTerm[]>(()=>sorted.map(t=>({id:t.id,name:t.name,order:t.order,status:t.status,score:t.score,display:t.score_display})),[sorted]);
  const departed=useCountUp(counts.departed,900,300);
  const kind=counts.departed?'城市讣告':'家乡守候卡';
  const point=report.city.representative_point;
  const showUpdate=city.update_status&&!['complete','ready','published'].includes(city.update_status)&&(city.update_reason||city.reason);
  const open=(id:string)=>(e:ReactMouseEvent<Element>)=>onOpen(id,originOf(e));
  return <>
    {report.is_demo&&<DemoNotice/>}
    <section key={`${report.report_id}:${report.generated_at}`} className={`verdict${counts.departed?' has-departed':''}`}>
      <div className="archive-heading">
        <div>
          <p className="mono eyebrow">02 — 城市名册 · {report.is_demo?'独立样例':'ERA5 真实再分析'}</p>
          <h1>{report.city.name}<span>旧候名册</span></h1>
          <p className="archive-meta"><span>历史 {report.baseline.start}—{report.baseline.end}</span><span>近期 {report.recent.start}—{report.recent.end}</span>
            {!report.is_demo&&<><span>{city.region||report.city.region} · {cityCategory(city)}</span><span>代表点 WGS84 {point.latitude}°N {point.longitude}°E</span></>}</p>
        </div>
        <button className="pill-button pill-dark poster-button" onClick={e=>onPoster(originOf(e))} disabled={exporting}>{exporting?'正在生成图片…':`生成${kind}`}<span className="pill-arrow" aria-hidden="true">↗</span></button>
      </div>
      <div className="verdict-body">
        <div className="verdict-count"><b>{departed}</b><span className="mono">/ {report.terms.length}</span><small>{counts.departed?'个节气已故':'暂无节气已故'}</small></div>
        <div className="verdict-copy">
          <p className="report-summary">{report.summary}</p>
          <p className="art-note">{ART_NOTE}</p>
          {counts.departed===0&&<p className="no-obituary"><strong>这份名单，暂时没有讣告。</strong><span>我们仍可以为家乡留下观察与守候。</span></p>}
        </div>
      </div>
      <div className="verdict-ruler"><div className="ruler-caption mono"><span>七十二候 · 刻度高度为旧候相似指数</span><span>悬停读数，点击打开档案</span></div>
        <Ruler terms={ruler} hot={hot} onHot={setHot} onPick={onOpen} focus={focus}/></div>
      <div className="filter-bar" role="group" aria-label="筛选节气状态">
        <button className={`chip chip-all${filter==='all'?' active':''}`} aria-pressed={filter==='all'} onClick={()=>onFilter('all')}>全部<b className="mono">{report.terms.length}</b></button>
        {STATES.map(s=><button key={s} className={`chip chip-${s}${filter===s?' active':''}${counts[s]?'':' zero'}`} aria-pressed={filter===s} onClick={()=>onFilter(s)}
          onMouseEnter={()=>setFocus(s)} onMouseLeave={()=>setFocus(null)} onFocus={()=>setFocus(s)} onBlur={()=>setFocus(null)}><i aria-hidden="true"/>{labels[s]}<b className="mono">{counts[s]}</b></button>)}
      </div>
    </section>
    {showUpdate&&<p className="update-status" role="status">{city.update_status==='preparing'?'数据更新中，当前展示已校验报告。':''}{city.reason||city.update_reason}</p>}
    {exportError&&<ErrorNotice retry={onRetryPoster}>{exportError}</ErrorNotice>}
    <div className="seasons">{SEASONS.map((season,index)=>{
      const terms=sorted.filter(t=>t.season===season&&(filter==='all'||t.status===filter));
      if(!terms.length)return null;
      return <section className="season" key={season}>
        <header className="season-head"><h2>{season}</h2><span className="mono">{SEASON_EN[index]} · {pad(terms[0].order)}—{pad(terms[terms.length-1].order)}</span>
          <span className="season-marks" aria-hidden="true">{terms.map(t=><i key={t.id} className={`mark mark-${t.status}`}/>)}</span></header>
        <div className="term-grid">{terms.map(t=><button key={t.id} data-term={t.id} className={`term-card term-${t.status}${hot===t.id?' is-hot':''}`} aria-label={`打开${t.name}档案`}
          onClick={open(t.id)} onMouseEnter={()=>setHot(t.id)} onMouseLeave={()=>setHot(null)} onFocus={()=>setHot(t.id)} onBlur={()=>setHot(null)}>
          <span className="card-top"><span className="mono card-index">{pad(t.order)}</span><StatusTag status={t.status}/></span>
          <span className="card-name">{t.name}</span>
          <span className="term-score"><strong>{t.score==null?'—':t.score_display}</strong><span>旧候相似指数</span></span>
          <ScoreTrack score={t.score} status={t.status}/>
          <span className="card-text">{t.reason||t.summary}</span>
          <span className="card-foot"><span>{t.sensitivity?.sensitive?'对参数敏感':'阅读变化证据'}</span><span className="round-arrow" aria-hidden="true">↗</span></span>
        </button>)}</div>
      </section>;
    })}</div>
    {filter!=='all'&&counts[filter]===0&&<div className="filter-empty"><p>本报告没有“{labels[filter]}”节气。</p><button className="link-button" onClick={()=>onFilter('all')}>查看全部名册</button></div>}
    <footer className="report-footer">
      <div><p className="mono eyebrow">为下一次节气留下观察</p><p>记录下一次交节时的天气与生活感受。个人观察可以成为记忆，但不代替气候统计，也不改变这份艺术评级。</p></div>
      <div className="source-note">
        <p>{report.source.url?<a className="source-link" href={report.source.url} target="_blank" rel="noreferrer">{report.source.name} ↗</a>:report.source.name} · {report.source.model}</p>
        <p>{report.is_demo?DEMO_NOTE:'城市代表点再分析，不是气象站实测'}</p><p>{report.source.attribution}</p><p>方法 {report.method_version} · {report.review_status}</p>
        <button className="link-button" onClick={onMethod}>查看方法与来源 ↗</button>
      </div>
    </footer>
  </>;
}
