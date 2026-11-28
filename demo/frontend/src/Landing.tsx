import { useMemo, type MouseEvent as ReactMouseEvent } from 'react';
import { ART_NOTE } from './types';
import { todaySlot } from './shared';
import { useCountUp } from './motion';
import { SHARE, SNAPSHOT_DATE } from './share';
import { Ruler } from './Ruler';

function Stat({value,label,delay,accent=false}:{value:number|null;label:string;delay:number;accent?:boolean}) {
  const shown=useCountUp(value??0,900,delay);
  return <div className={accent?'stat stat-accent':'stat'}><dt>{label}</dt><dd>{value==null?'—':shown}</dd></div>;
}

export function Landing({readyCount,cityCount,onEnter}:{readyCount:number|null;cityCount:number;onEnter:(e:ReactMouseEvent<HTMLButtonElement>)=>void}) {
  const today=useMemo(()=>todaySlot(),[]);
  return <main className="landing">
    <section className="hero">
      <p className="mono eyebrow hero-eyebrow"><span>二十四节气</span><span>地方气候档案</span><span>1961—2025</span></p>
      <h1 className="hero-title"><span className="line"><span>查查你家乡，</span></span><span className="line"><span>死了几个节气<i className="seal">。</i></span></span></h1>
      <div className="hero-aside">
        <p>日历上的节气依然准时。<br/>我们纪念的，是家乡正在改变的季节模样。</p>
        <button className="pill-button pill-dark enter-button" onClick={onEnter}>查我的家乡<span className="pill-arrow" aria-hidden="true">↗</span></button>
      </div>
    </section>
    <section className="hero-ruler">
      <div className="ruler-caption mono"><span>七十二候 · 刻度</span><span>移动指针，读一年的节气</span></div>
      <Ruler rest={today}/>
    </section>
    <dl className="hero-stats">
      <Stat value={24} label="节气档案" delay={500}/>
      <Stat value={cityCount||34} label="城市入口" delay={600}/>
      <Stat value={readyCount} label="真实报告已校验" delay={700} accent/>
      <Stat value={65} label="年逐年证据" delay={800}/>
    </dl>
    <footer className="landing-foot"><p>{ART_NOTE}</p><span className="mono">{SHARE?`分享版 · 数据快照 ${SNAPSHOT_DATE} · 单文件离线可读`:'本机运行 · 离线可读'}</span></footer>
  </main>;
}
