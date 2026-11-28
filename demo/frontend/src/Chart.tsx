import { useEffect, useRef, useState } from 'react';
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import { AriaComponent, GridComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent } from 'echarts/components';
import { SVGRenderer } from 'echarts/renderers';
import { DEMO_NOTE, number, type MetricKey, type Report, type Term } from './types';
import { DemoNotice } from './shared';
import { reducedMotion } from './motion';

echarts.use([LineChart, GridComponent, TooltipComponent, MarkAreaComponent, MarkLineComponent, AriaComponent, SVGRenderer]);
const C={ink:'#141413',muted:'#8a8a84',line:'#e7e7e2',past:'#2c7a8a',now:'#d8432a'};

/** Year-by-year evidence. Exactly one ResizeObserver, released on unmount (checked by lifecycle QA). */
export function AnnualChart({term,report}:{term:Term;report:Report}) {
  const [metric,setMetric]=useState<MetricKey>('temperature');
  const ref=useRef<HTMLDivElement>(null);
  const chosen=term.metrics.find(m=>m.key===metric)!;
  useEffect(()=>{
    if(!ref.current||!chosen)return;
    const chart=echarts.init(ref.current,undefined,{renderer:'svg'});
    const years=Array.from({length:report.recent.end-report.baseline.start+1},(_,i)=>report.baseline.start+i);
    const byYear=new Map(term.annual.map(a=>[a.year,a]));
    const animate=!reducedMotion();
    chart.setOption({
      animation:animate,animationDuration:1100,animationEasing:'cubicOut',
      aria:{enabled:true,description:`${term.name}年度${chosen.name}，${report.is_demo?DEMO_NOTE:report.source.name}`},
      grid:{left:48,right:20,top:34,bottom:32},
      tooltip:{trigger:'axis',renderMode:'richText',backgroundColor:C.ink,borderWidth:0,padding:[7,11],textStyle:{color:'#fff',fontSize:12},
        axisPointer:{type:'line',lineStyle:{color:C.ink,width:1,type:'dashed'}},valueFormatter:(v:unknown)=>v==null?'无有效值':`${Number(v).toFixed(2)} ${chosen.unit}`},
      xAxis:{type:'category',data:years.map(String),boundaryGap:false,axisLine:{lineStyle:{color:C.line}},axisTick:{lineStyle:{color:C.line}},axisLabel:{color:C.muted,fontSize:11,interval:Math.max(0,Math.floor(years.length/6)-1)}},
      yAxis:{type:'value',name:chosen.unit,scale:true,nameTextStyle:{color:C.muted,fontSize:11},axisLabel:{color:C.muted,fontSize:11},splitLine:{lineStyle:{color:C.line}}},
      series:[{name:chosen.name,type:'line',connectNulls:false,showSymbol:false,symbolSize:7,lineStyle:{width:1.4,color:C.ink},itemStyle:{color:C.ink,borderColor:'#fff',borderWidth:2},
        data:years.map(year=>{const a=byYear.get(year);return a?.valid?a[metric]:null}),
        markArea:{silent:true,label:{show:false},data:[[{xAxis:String(report.baseline.start),itemStyle:{color:'rgba(44,122,138,.07)'}},{xAxis:String(report.baseline.end)}],[{xAxis:String(report.recent.start),itemStyle:{color:'rgba(216,67,42,.07)'}},{xAxis:String(report.recent.end)}]]},
        // Both period means come straight from the report, so the shift reads at a glance.
        markLine:{silent:true,symbol:'none',animation:animate,animationDuration:600,animationDelay:900,
          label:{formatter:'{b}',position:'insideStartTop',distance:[4,6],fontSize:11,color:C.ink,backgroundColor:'rgba(255,255,255,.92)',padding:[2,6],borderRadius:99},
          data:[
            ...(chosen.baseline==null?[]:[[{name:`历史均值 ${chosen.baseline.toFixed(2)}`,xAxis:String(report.baseline.start),yAxis:chosen.baseline,lineStyle:{color:C.past,width:2.5,type:'solid'}},{xAxis:String(report.baseline.end),yAxis:chosen.baseline}]]),
            ...(chosen.recent==null?[]:[[{name:`近期均值 ${chosen.recent.toFixed(2)}`,xAxis:String(report.recent.start),yAxis:chosen.recent,lineStyle:{color:C.now,width:2.5,type:'solid'}},{xAxis:String(report.recent.end),yAxis:chosen.recent}]])]}}]});
    const resize=new ResizeObserver(()=>chart.resize());resize.observe(ref.current);
    return ()=>{resize.disconnect();chart.dispose()};
  },[term,report,metric,chosen]);
  return <section className="chart-section detail-block">
    <div className="block-head"><h3><span className="mono">04</span>年度证据</h3>
      <label className="select-pill"><span>指标</span><select value={metric} onChange={e=>setMetric(e.target.value as MetricKey)} aria-label="年度曲线指标">{term.metrics.map(m=><option value={m.key} key={m.key}>{m.name}</option>)}</select></label></div>
    {report.is_demo&&<DemoNotice/>}
    <div className="chart" ref={ref} role="img" aria-label={`${term.name}${chosen?.name}年度曲线`}/>
    <p className="chart-legend"><span><i className="key key-past" aria-hidden="true"/>历史 {report.baseline.start}—{report.baseline.end} 及其均值</span><span><i className="key key-now" aria-hidden="true"/>近期 {report.recent.start}—{report.recent.end} 及其均值</span><span>缺失或无效年度留空，不补零。</span></p>
    <details className="annual-details"><summary>年度数值与实际节气窗口</summary><div className="table-scroll"><table><caption>{term.name} · {chosen?.name}（{chosen?.unit}）{report.is_demo?` · ${DEMO_NOTE}`:''}</caption><thead><tr><th>年份</th><th>窗口起止</th><th>数值</th><th>有效性</th></tr></thead><tbody>{term.annual.map(a=><tr key={a.year}><td>{a.year}</td><td>{a.start} — {a.end}</td><td>{number(a[metric])}</td><td>{a.valid?'有效':a.reason||'无效'}</td></tr>)}</tbody></table></div></details>
  </section>;
}
