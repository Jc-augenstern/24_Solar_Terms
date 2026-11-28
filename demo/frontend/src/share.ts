import snapshot from './shareSnapshot';

export const SHARE=snapshot!==null;
export const SNAPSHOT_DATE=snapshot?.exported_at??'';
/** Hosted share pages run inside a frame that blocks page-started downloads. */
export const FRAMED=(()=>{try{return window.self!==window.top}catch{return true}})();
