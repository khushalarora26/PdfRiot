import type {Settings} from './tools';
export type Output={name:string;data:ArrayBuffer;type:string};
export const stem=(name:string)=>name.replace(/\.[^.]+$/,'');
export function pageList(value:unknown,count:number,all=true):number[]{
 const raw=String(value??'').trim(); if(!raw)return all?Array.from({length:count},(_,i)=>i):[];
 const out:number[]=[]; for(const part of raw.split(',')){const m=part.trim().match(/^(\d+)(?:\s*-\s*(\d+))?$/);if(!m)throw Error('Use page numbers or ranges, e.g. 1,3-5.');const a=Number(m[1]),b=Number(m[2]??m[1]);if(a<1||b<a||b>count)throw Error(`Page range must be within 1–${count}.`);for(let i=a;i<=b;i++)if(!out.includes(i-1))out.push(i-1);}return out;
}
export const num=(o:Settings,k:string,f=0)=>{const v=Number(o[k]??f);if(!Number.isFinite(v))throw Error(`Invalid ${k}`);return v;};
export function crop(o:Settings,w:number,h:number){const l=num(o,'left')/100,t=num(o,'top')/100,r=num(o,'right')/100,b=num(o,'bottom')/100;if(Math.min(l,t,r,b)<0||l+r>=1||t+b>=1)throw Error('Crop margins must leave a visible area.');return {x:w*l,y:h*t,w:w*(1-l-r),h:h*(1-t-b)};}
export function output(name:string,bytes:Uint8Array,type:string):Output{return {name,data:Uint8Array.from(bytes).buffer,type};}
export function safeName(name:string){return name.replace(/[\\/\u0000-\u001f<>:"|?*]/g,'_').slice(0,180)||'file';}
export function mimeFor(name:string){const ext=name.split('.').pop()?.toLowerCase()||'';return ({pdf:'application/pdf',png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',webp:'image/webp',gif:'image/gif',ico:'image/x-icon',txt:'text/plain',zip:'application/zip',docx:'application/vnd.openxmlformats-officedocument.wordprocessingml.document',mp4:'video/mp4',webm:'video/webm',mov:'video/quicktime',mkv:'video/x-matroska',avi:'video/x-msvideo',mp3:'audio/mpeg',wav:'audio/wav',aac:'audio/aac',flac:'audio/flac'} as Record<string,string>)[ext]||'application/octet-stream';}
