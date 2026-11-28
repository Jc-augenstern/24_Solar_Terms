import type { CSSProperties, ReactNode } from 'react';
import { ART_NOTE, number, periods, type Action, type City, type Report, type Term, type Tributes } from './types';
import { DemoNotice, ErrorNotice, ScoreTrack, StatusTag, cityCategory, pad } from './shared';
import { reducedMotion } from './motion';
import { AnnualChart } from './Chart';
import { SHARE } from './share';

/** A brief ring and a few sparks/petals when a tribute is newly recorded. Decorative only. */
function Burst({kind}:{kind:Action}) {
  if(reducedMotion())return null;
  return <span className={`burst burst-${kind}`} aria-hidden="true"><span className="burst-ring"/>
    {Array.from({length:10},(_,i)=><i key={i} style={{'--a':`${i*36+(i%2?12:0)}deg`,'--d':`${38+(i%3)*14}px`,'--t':`${i*18}ms`} as CSSProperties}/>)}</span>;
}

type Props={
  report:Report;term:Term;city:City|null;tributes:Tributes|null;pending:Action|null;experienceReady:boolean;
  tributeError:string;feedback:string;celebrate:{action:Action;term:string;n:number}|null;
  onTribute:(action:Action)=>void;onRetryTributes:()=>void;onNewExperience:()=>void;onMethod:()=>void;
};

export function TermDetail({report,term,city,tributes,pending,experienceReady,tributeError,feedback,celebrate,onTribute,onRetryTributes,onNewExperience,onMethod}:Props) {
  const recorded=(action:Action)=>!!tributes?.recorded.some(r=>r.term_id===term.id&&r.action===action);
  const lit=recorded('light'),flowered=recorded('flower');
  const representative=city?.representative_point||report.city.representative_point;
  const coordinateSource=representative?.source?.url||representative?.source_url;
  const point=report.city.representative_point,grid=report.city.grid;
  const tributeButton=(action:Action,label:string,done:string,icon:ReactNode)=>{
    const isDone=recorded(action);
    return <button className={`tribute-button tribute-${action}${isDone?' is-done':''}`} disabled={!!pending||!experienceReady||isDone} onClick={()=>onTribute(action)}>
      {icon}{pending===action?'保存中…':isDone?done:label}
      {celebrate?.action===action&&celebrate.term===term.id&&<Burst key={celebrate.n} kind={action}/>}
    </button>;
  };
  return <article className={`detail detail-${term.status}`}>
    {report.is_demo&&<DemoNotice/>}
    <header className="detail-hero">
      <p className="mono eyebrow">{report.city.name} / {term.season}季 / 档案 {pad(term.order)}</p>
      <div className="detail-heading">
        <div><h2>{term.name}</h2><p>{term.name}时段的旧候画像</p></div>
        <div className="detail-score"><StatusTag status={term.status}/><strong>{term.score==null?'—':term.score_display}</strong><span>旧候相似指数</span></div>
      </div>
      <ScoreTrack score={term.score} status={term.status} scale/>
      <p className="detail-summary">{term.reason||term.summary}</p>
      <p className="detail-meta mono">{periods(report)} · {report.source.name} · {report.method_version}</p>
    </header>
    {term.sensitivity?.sensitive&&<p className="sensitivity-note">对参数敏感：单项权重、尺度或分档边界扰动可改变状态。这不是统计置信度。</p>}
    <section className="detail-block story">
      <div><div className="block-head"><h3><span className="mono">01</span>节气的文化含义</h3></div><p>{term.culture.text}</p>
        <a href={term.culture.source_url} target="_blank" rel="noreferrer" className="source-link">来源：{term.culture.source_name} ↗</a></div>
      <div><div className="block-head"><h3><span className="mono">02</span>{report.is_demo?'样例历史画像':'当地历史画像'}</h3></div><p>{term.historical_portrait}</p></div>
    </section>
    <section className="detail-block comparison">
      <div className="block-head"><h3><span className="mono">03</span>今昔指标对比</h3><button className="link-button" onClick={onMethod}>如何计算 ↗</button></div>
      <div className="metric-grid">{term.metrics.map(m=><div className="metric-card" key={m.key}>
        <h4>{m.name}<small className="mono">{m.unit} · 权重 {Math.round(m.weight*100)}%</small></h4>
        <p className={`metric-delta${m.delta==null?'':m.delta>0?' up':m.delta<0?' down':''}`}><strong>{number(m.delta,true)}</strong>{m.unit}<span>近期较历史的变化</span></p>
        <div className="metric-values"><span><small className="mono">{report.baseline.start}—{report.baseline.end}</small>{number(m.baseline)}</span><i aria-hidden="true">→</i><span><small className="mono">{report.recent.start}—{report.recent.end}</small>{number(m.recent)}</span></div>
        <p className="metric-foot">有效年度 {m.baseline_n} / {m.recent_n} · 历史样本标准差 {number(m.baseline_std)} {m.unit}</p>
      </div>)}</div>
    </section>
    <AnnualChart key={`${report.city.id}:${report.report_id}:${report.generated_at}:${term.id}`} term={term} report={report}/>
    <section className={`tribute-section detail-block${lit?' is-lit':''}`}>
      <div className="tribute-copy">
        <div className="block-head"><h3><span className="mono">05</span>留一份心意</h3></div>
        <p className="tribute-title">{term.status==='alive'?'为这一候，继续守候。':'记住家乡的季节模样。'}</p>
        <p>{tributes?`本机纪念次数：${tributes.total} 次`:'正在读取本机纪念记录…'} <span className="muted">{report.is_demo?'（独立样例）':'（当前城市）'}</span></p>
        {tributes&&<p className="muted">本档案：点灯 {tributes.terms[term.id]?.light||0} 次 · 献花 {tributes.terms[term.id]?.flower||0} 次</p>}
      </div>
      <div className="tribute-actions">
        {tributeButton('light','点一盏灯','已点亮',lit?<span className="flame" aria-hidden="true"><i/></span>:<span className="icon-candle" aria-hidden="true"><i/></span>)}
        {tributeButton('flower','献一束花','已献花',<span className={`icon-flower${flowered?' is-on':''}`} aria-hidden="true">✿</span>)}
      </div>
      {!experienceReady&&<ErrorNotice>无法保存本地体验标识，请允许浏览器本地存储后刷新。纪念操作暂不可用。</ErrorNotice>}
      {tributeError&&<ErrorNotice retry={onRetryTributes}>{tributeError} 未确认保存成功；请检查后重试。</ErrorNotice>}
      {feedback&&<p className="tribute-feedback" role="status">{feedback}</p>}
      <p className="tribute-foot">同一体验、城市、节气和动作只记录一次；刷新不重计。{SHARE?'纪念只保存在你的浏览器里。':''}<button className="link-button" onClick={onNewExperience} disabled={!!pending}>开始新体验</button></p>
    </section>
    <section className="evidence-source detail-block">
      <div className="block-head"><h3><span className="mono">06</span>来源与记录</h3></div>
      {!report.is_demo&&city&&<p>{city.region} · {cityCategory(city)}</p>}
      <p>{report.source.description}</p>
      <p className="small">{report.source.attribution}</p>
      <p className="small">{representative?.description}{point.latitude!=null?`（${point.latitude}, ${point.longitude}）`:''}{grid?.latitude!=null?`；返回网格 ${grid.latitude}, ${grid.longitude}，高程 ${grid.elevation==null?'未提供':grid.elevation+' m'}`:''}</p>
      {!report.is_demo&&<p className="small">统一采用北京时间 UTC+08:00 日窗口；nearest 网格选择，关闭高程降尺度。代表点不等于城市或所属地区平均。{coordinateSource&&<a className="source-link" href={coordinateSource} target="_blank" rel="noreferrer"> 坐标核对来源 ↗</a>}</p>}
      <p className="small mono">报告 {report.report_id} · {report.review_status}</p>
      {report.source.url&&<a href={report.source.url} target="_blank" rel="noreferrer" className="source-link">核查原始来源（需联网） ↗</a>}
      <p className="art-note">{ART_NOTE}</p>
    </section>
  </article>;
}
