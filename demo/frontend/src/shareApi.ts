import { ApiError } from './api';
import snapshot from './shareSnapshot';
import type { Action, Tributes } from './types';

// Share build only: answers the same API paths from the embedded snapshot.
// Tributes keep the local service's rules (one per experience, city, term and action;
// idempotency keys never double count) but live in this browser's storage.
const STORE='jieqi-share-tributes-v1';
type Row={city:string;experience:string;term:string;action:Action};
type Store={rows:Row[];keys:Record<string,number>};

function load():Store {
  const raw=localStorage.getItem(STORE);
  if(!raw)return {rows:[],keys:{}};
  const value=JSON.parse(raw);
  return value&&Array.isArray(value.rows)&&value.keys&&typeof value.keys==='object'?value:{rows:[],keys:{}};
}
function counts(store:Store,city:string,experience:string|null):Tributes {
  const result:Tributes={total:0,light:0,flower:0,terms:{},recorded:[]};
  for(const row of store.rows){
    if(row.city!==city)continue;
    result.total++;result[row.action]++;
    const term=result.terms[row.term]??={light:0,flower:0};term[row.action]++;
    if(experience&&row.experience===experience)result.recorded.push({term_id:row.term,action:row.action});
  }
  return result;
}

export async function shareRequest<T>(path:string,options:RequestInit={}):Promise<T> {
  await new Promise(resolve=>setTimeout(resolve,0));
  if(options.signal?.aborted)throw new DOMException('请求已取消','AbortError');
  const data=snapshot!;
  const url=new URL(path,'https://share.invalid');
  const [kind,rawId,leaf]=url.pathname.split('/').filter(Boolean);
  const copy=<V,>(value:V):V=>structuredClone(value);
  if(kind==='cities'&&!rawId)return copy(data.cities) as T;
  if(kind==='methodology'){
    const method=data.methodology[rawId];
    if(!method)throw new ApiError('unknown_method','未收录该方法版本。',404);
    return copy(method) as T;
  }
  if(kind==='cities'){
    const id=decodeURIComponent(rawId),report=data.reports[id];
    const city=id==='demo'?data.cities.demo:data.cities.cities.find(c=>c.id===id);
    if(!report)throw new ApiError('not_connected',`${city?.name??id}尚未收录到分享版。分享版只包含导出时已校验的真实报告。`,404);
    if(leaf==='report')return copy(report) as T;
    if(leaf==='tributes'){
      const writing=(options.method||'GET').toUpperCase()==='POST';
      try{
        const store=load();
        if(!writing)return counts(store,id,url.searchParams.get('experience_id')) as T;
        const body=JSON.parse(String(options.body)) as {experience_id:string;term_id:string;action:Action;idempotency_key:string};
        if(!report.terms.some(t=>t.id===body.term_id))throw new ApiError('unknown_term','报告中不存在该节气，纪念未记录。',404);
        const same=(r:Row)=>r.city===id&&r.experience===body.experience_id&&r.term===body.term_id&&r.action===body.action;
        let recordedNow=false;
        const prior=store.keys[body.idempotency_key];
        if(prior!==undefined){
          if(!store.rows[prior]||!same(store.rows[prior]))throw new ApiError('idempotency_conflict','该请求标识已用于不同操作，本次未记录。请刷新后重试。',409);
        }else{
          let index=store.rows.findIndex(same);
          if(index<0){store.rows.push({city:id,experience:body.experience_id,term:body.term_id,action:body.action});index=store.rows.length-1;recordedNow=true}
          store.keys[body.idempotency_key]=index;
          localStorage.setItem(STORE,JSON.stringify(store));
        }
        return {...counts(store,id,body.experience_id),recorded_now:recordedNow} as T;
      }catch(e){
        if(e instanceof ApiError)throw e;
        throw new ApiError('storage_failed',writing
          ?'纪念未能保存在这个浏览器里：本地存储不可用（可能是无痕模式或站点数据被禁用）。不会显示成功。'
          :'无法读取这个浏览器里的纪念记录：本地存储不可用（可能是无痕模式或站点数据被禁用）。',503);
      }
    }
  }
  throw new ApiError('http_error','分享版不包含这项内容。',404);
}
