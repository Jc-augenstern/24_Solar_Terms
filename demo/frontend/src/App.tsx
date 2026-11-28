import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { api, getReport, experience, newExperience, requestKey } from './api';
import type { Action, City, Report, Status, Tributes } from './types';
import { makePoster } from './poster';
import { DemoNotice, ErrorNotice, errorText } from './shared';
import { captureCards, playCards, type Origin } from './motion';
import { Landing } from './Landing';
import { CityNav } from './CityNav';
import { EmptyState, LoadingState, ReportView, UnavailableState } from './Archive';
import { TermDetail } from './Detail';
import { MethodContent, Modal } from './Modal';
import { FRAMED, SHARE, SNAPSHOT_DATE } from './share';

type Poster={url:string;name:string;cityName:string;isDemo:boolean};

export default function App() {
  const [entered,setEntered]=useState(false);
  const [cities,setCities]=useState<City[]>([]),[demo,setDemo]=useState<City|null>(null),[citiesError,setCitiesError]=useState('');
  const [selectedCity,setSelectedCity]=useState<City|null>(null),[report,setReport]=useState<Report|null>(null);
  const [loading,setLoading]=useState(false),[reportError,setReportError]=useState('');
  const [filter,setFilter]=useState<Status|'all'>('all'),[termId,setTermId]=useState<string|null>(null),[method,setMethod]=useState(false);
  const [tributes,setTributes]=useState<Tributes|null>(null),[tributeError,setTributeError]=useState(''),[pending,setPending]=useState<Action|null>(null),[feedback,setFeedback]=useState('');
  const [experienceId,setExperienceId]=useState<string|null>(()=>{try{return experience()}catch{return null}});
  const [poster,setPoster]=useState<Poster|null>(null),[exporting,setExporting]=useState(false),[exportError,setExportError]=useState('');
  // Presentation-only state.
  const [termOrigin,setTermOrigin]=useState<Origin|null>(null),[posterOrigin,setPosterOrigin]=useState<Origin|null>(null);
  const [celebrate,setCelebrate]=useState<{action:Action;term:string;n:number}|null>(null);
  const cardRects=useRef<Map<string,DOMRect>|null>(null);
  // Generation counters: a late answer for an earlier city or term can never land in the current view.
  const requestNumber=useRef(0),tributeNumber=useRef(0),activeTerm=useRef(termId);
  const reportController=useRef<AbortController|null>(null);
  activeTerm.current=termId;

  const loadCities=useCallback(()=>{
    setCitiesError('');
    api<{cities:City[];demo:City}>('/cities').then(data=>{
      setCities(data.cities);setDemo(data.demo);
      setSelectedCity(previous=>previous?(previous.id==='demo'?data.demo:data.cities.find(c=>c.id===previous.id)||previous):null);
    }).catch(e=>setCitiesError(errorText(e)));
  },[]);
  useEffect(loadCities,[loadCities]);

  const chooseCity=useCallback(async(city:City)=>{
    const current=++requestNumber.current;++tributeNumber.current;
    reportController.current?.abort();const controller=new AbortController();reportController.current=controller;
    setSelectedCity(city);setReport(null);setReportError('');setTermId(null);setFilter('all');setTributes(null);setTributeError('');setFeedback('');setExportError('');setPoster(null);setExporting(false);setPending(null);
    setLoading(true);
    try{const next=await getReport(city.id,city.name,controller.signal);if(current===requestNumber.current)setReport(next)}
    catch(e){if(current===requestNumber.current)setReportError(errorText(e))}
    finally{if(current===requestNumber.current)setLoading(false)}
  },[]);
  useEffect(()=>()=>{++requestNumber.current;++tributeNumber.current;reportController.current?.abort()},[]);

  const loadTributes=useCallback(()=>{
    if(!report||!experienceId)return;
    const current=++tributeNumber.current;setTributeError('');
    api<Tributes>(`/cities/${report.city.id}/tributes?experience_id=${encodeURIComponent(experienceId)}`)
      .then(data=>{if(current===tributeNumber.current)setTributes(data)})
      .catch(e=>{if(current===tributeNumber.current)setTributeError(errorText(e))});
  },[report,experienceId]);
  useEffect(loadTributes,[loadTributes]);
  useEffect(()=>()=>{if(poster)URL.revokeObjectURL(poster.url)},[poster]);

  const term=report?.terms.find(t=>t.id===termId);

  async function tribute(action:Action) {
    if(!report||!term||!experienceId||pending)return;
    const generation=requestNumber.current,submitted=term.id;
    ++tributeNumber.current;setPending(action);setTributeError('');setFeedback('');
    try{
      const data=await api<Tributes>(`/cities/${report.city.id}/tributes`,{method:'POST',body:JSON.stringify({experience_id:experienceId,term_id:term.id,action,idempotency_key:requestKey(experienceId,report.city.id,term.id,action)})});
      if(generation===requestNumber.current){
        setTributes(data);
        if(data.recorded_now!==false)setCelebrate({action,term:submitted,n:Date.now()});
        if(activeTerm.current===submitted)setFeedback(data.recorded_now===false?'这份心意已记录，本次体验不重复计数。':action==='light'?'灯已点亮。为家乡的下一次节气守候。':'花已留下。这份纪念已保存到本机。');
      }
    }catch(e){if(generation===requestNumber.current)setTributeError(errorText(e))}
    finally{if(generation===requestNumber.current)setPending(null)}
  }
  async function generatePoster() {
    if(!report||exporting)return;
    const generation=requestNumber.current,source=report;
    setExportError('');setExporting(true);
    try{
      const blob=await makePoster(source);
      if(generation===requestNumber.current)setPoster({url:URL.createObjectURL(blob),name:`${source.city.name}_${source.terms.some(t=>t.status==='departed')?'城市讣告':'家乡守候卡'}${source.is_demo?'_演示样例':''}.png`,cityName:source.city.name,isDemo:source.is_demo});
    }catch(e){if(generation===requestNumber.current)setExportError(`图片导出失败：${errorText(e)}`)}
    finally{if(generation===requestNumber.current)setExporting(false)}
  }
  function beginNewExperience() {
    try{const id=newExperience();++tributeNumber.current;setTributes(null);setExperienceId(id);setFeedback('已开始新的体验；本机历史纪念记录继续保留。')}
    catch{setTributeError('浏览器无法保存体验标识，未开始新体验。请允许本地存储。')}
  }
  function go(toMuseum:boolean){setEntered(toMuseum);setTermId(null);window.scrollTo({top:0,behavior:'instant'})}
  function openTerm(id:string,origin:Origin){setTermOrigin(origin);setTermId(id);setFeedback('')}
  function changeFilter(next:Status|'all'){if(next===filter)return;cardRects.current=captureCards();setFilter(next)}
  useLayoutEffect(()=>{const before=cardRects.current;cardRects.current=null;if(before)playCards(before)},[filter]);
  const readyCount=cities.length?cities.filter(c=>c.data_status==='ready').length:null;

  return <>
    <header className={`topbar${entered?' in-museum':''}`}>
      <button className="brand" onClick={()=>go(false)} aria-label="返回作品入口"><span className="brand-mark" aria-hidden="true">候</span><span className="brand-name">节气讣告<small>家乡旧候纪念馆</small></span></button>
      <nav className="topbar-links"><span className="local-label mono"><i aria-hidden="true"/>{SHARE?`分享版 · 数据快照 ${SNAPSHOT_DATE}`:'本地档案 · 34 城'}</span><button className="link-button" onClick={()=>setMethod(true)}>方法与来源 ↗</button></nav>
    </header>
    {!entered?<Landing readyCount={readyCount} cityCount={cities.length} onEnter={()=>go(true)}/>:
    <main className="museum">
      <aside className="sidebar"><CityNav cities={cities} demo={demo} selected={selectedCity} onChoose={chooseCity} onRefresh={loadCities} onMethod={()=>setMethod(true)}
        error={citiesError?<ErrorNotice retry={loadCities}>{citiesError}</ErrorNotice>:null}/></aside>
      <div className="archive">
        {!selectedCity?<EmptyState/>
          :loading?<LoadingState name={selectedCity.name}/>
          :reportError?<UnavailableState city={selectedCity} error={reportError} demo={demo} onRetry={()=>chooseCity(selectedCity)} onDemo={()=>demo&&chooseCity(demo)}/>
          :report&&<ReportView report={report} city={selectedCity} filter={filter} onFilter={changeFilter} onOpen={openTerm} exporting={exporting}
            onPoster={origin=>{setPosterOrigin(origin);generatePoster()}} exportError={exportError} onRetryPoster={generatePoster} onMethod={()=>setMethod(true)}/>}
      </div>
    </main>}
    {term&&report&&<Modal title={`${term.name}档案`} size="lg" origin={termOrigin} onClose={()=>{setTermId(null);setFeedback('')}}>
      <TermDetail report={report} term={term} city={selectedCity} tributes={tributes} pending={pending} experienceReady={!!experienceId} tributeError={tributeError} feedback={feedback} celebrate={celebrate}
        onTribute={tribute} onRetryTributes={loadTributes} onNewExperience={beginNewExperience} onMethod={()=>setMethod(true)}/>
    </Modal>}
    {method&&<Modal title="方法与来源" onClose={()=>setMethod(false)}><MethodContent version={report?.method_version||'v0.1'}/></Modal>}
    {poster&&<Modal title="图片预览" origin={posterOrigin} onClose={()=>setPoster(null)}>
      <div className="poster-preview">
        <p className="mono eyebrow">1080 × 1440 / PNG</p>
        <h2>{poster.name.replace('.png','').replaceAll('_',' · ')}</h2>
        {poster.isDemo&&<DemoNotice/>}
        <img src={poster.url} alt={`${poster.cityName}24节气概览图片，包含来源、年份和艺术评级说明`}/>
        {SHARE&&FRAMED
          ?<p className="poster-save">在图片上右键选择“图片另存为”即可保存；手机上长按图片保存。</p>
          :<><a className="pill-button pill-dark download-button" href={poster.url} download={poster.name}>保存 PNG 图片 ↓</a>
            <p className="muted small">图片将在浏览器下载目录保存。若下载被拦截，请允许本机下载，或右键预览图片另存为。</p></>}
      </div>
    </Modal>}
  </>;
}
