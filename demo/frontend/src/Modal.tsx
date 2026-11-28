import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { api } from './api';
import { ART_NOTE } from './types';
import { ErrorNotice, errorText } from './shared';
import { growFrom, type Origin } from './motion';

export function Modal({title,children,onClose,size='md',origin}:{title:string;children:ReactNode;onClose:()=>void;size?:'md'|'lg';origin?:Origin|null}) {
  const ref=useRef<HTMLDialogElement>(null),from=useRef(origin);
  useEffect(()=>{const d=ref.current!;d.showModal();growFrom(d,from.current);return ()=>d.close()},[]);
  return <dialog ref={ref} className={`modal modal-${size}`} aria-label={title}
    onCancel={e=>{e.preventDefault();onClose()}} onClick={e=>{if(e.target===ref.current)onClose()}}>
    <div className="modal-bar"><span className="mono">{title}</span><button className="round-button close-button" onClick={onClose} aria-label={`关闭${title}`}><span aria-hidden="true">×</span></button></div>
    {children}
  </dialog>;
}

export function MethodContent({version}:{version:string}) {
  const [data,setData]=useState<unknown>(null),[error,setError]=useState('');
  const load=useCallback(()=>{setError('');api(`/methodology/${version}`).then(setData).catch(e=>setError(errorText(e)))},[version]);
  useEffect(load,[load]);
  const rows:[string,ReactNode][]=[
    ['比较什么','历史 1961—1990 年与近期 1996—2025 年。固定 ERA5 再分析数据；不等同于气象站实测，不代表全市每个地点。'],
    ['如何划窗','逐年计算交节日期，以北京时间交节日开始，到下一节气前一日结束；采用完整日的近似，保留跨年窗口。'],
    ['三个指标','窗口日均温平均值（60%）、日降水量平均值（25%）、日最高温减日最低温的平均值（15%）。'],
    ['指数规则','d = |近期均值 − 历史均值| / max(历史样本标准差, 最小尺度)。最小尺度均为 0.5（温度 ℃、降水 mm/日）。D 为三项 d 的加权和，S = 100 / (1 + D)。'],
    ['艺术分档',<>S ≥ 70 健在；40 ≤ S &lt; 70 病危；S &lt; 40 已故。依据未舍入指数分档；临界显示值不会越过分档边界。<span className="band-scale" aria-hidden="true"><span className="band band-departed">已故 &lt; 40</span><span className="band band-critical">病危 40—70</span><span className="band band-alive">健在 ≥ 70</span></span></>],
    ['有效数据','任一核心变量有效日少于窗口的 90%，该年度无效；任一比较期有效年度少于 27 年，显示资料不足。缺失不填零。敏感性标记不等于统计置信度。'],
  ];
  return <div className="method">
    <p className="mono eyebrow">关于这份名册 · {version}</p>
    <h2>纪念旧候，<br/>不是宣告节气消失。</h2>
    <p className="method-lead">{ART_NOTE}</p>
    <p>评级对象是城市代表点在一个节气时段的历史气候画像。“旧候相似指数”是本作品的艺术规则，不是节气存亡概率或科学死亡标准。</p>
    <dl className="method-list">{rows.map(([k,v],i)=><div key={k}><dt><span className="mono">{String(i+1).padStart(2,'0')}</span>{k}</dt><dd>{v}</dd></div>)}</dl>
    {error?<ErrorNotice retry={load}>{error} 方法文件未能载入；以上为本版本固定说明。</ErrorNotice>
      :!data?<p className="muted" role="status">读取本地方法文件…</p>
      :<details className="method-raw"><summary>完整方法记录与来源</summary><pre className="json-block">{JSON.stringify(data,null,2)}</pre></details>}
  </div>;
}
