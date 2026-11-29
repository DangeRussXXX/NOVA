/* Owner-only media discovery using the existing storage relay. */
(()=>{
 const items=[]; let pending=null, queue=Promise.resolve();
 const hiddenKey='novaRemoteMediaHiddenV1';
 let hidden=new Set();try{hidden=new Set(JSON.parse(localStorage.getItem(hiddenKey)||'[]'))}catch(e){}
 function job(parts,op='browse',data=''){
  const run=async()=>{let r=await NovaSecurity.request('/storage/transfer',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({parts,op,data})});if(!r.ok)throw Error('Storage HTTP '+r.status);const {id}=await r.json();for(let i=0;i<55;i++){await new Promise(r=>setTimeout(r,2000));r=await NovaSecurity.request('/storage/result/'+encodeURIComponent(id));if(!r.ok)throw Error('Storage HTTP '+r.status);const {result}=await r.json();if(result){if(result.error)throw Error(result.error);return result;}}throw Error('NOVA Lab did not respond');};
  const p=queue.then(run);queue=p.catch(()=>{});return p;
 }
 const audio=/\.(mp3|wav|ogg|m4a|aac|flac|opus|webm)$/i;
 const video=/\.(mp4|webm|ogv|mov|m4v)$/i;
 async function refresh(){if(pending)return pending;if(!window.NovaSecurity?.isOwner())return;pending=(async()=>{const next=[];for(const [folder,type,pattern] of [['Music','music',audio],['Videos','video',video]]){const dirs=[[folder]];while(dirs.length){const parts=dirs.shift();const {rows}=await job(parts);for(const row of rows){const path=[...parts,row.name];if(row.folder){if(path.length<20)dirs.push(path);continue;}if(!pattern.test(row.name))continue;const key='remote:'+JSON.stringify(path);if(!hidden.has(key))next.push({key,type,name:row.name,parts:path,size:row.size,remote:true});}}}items.splice(0,items.length,...next);window.dispatchEvent(new Event('nova:library-updated'));})().finally(()=>pending=null);return pending;}
 async function load(item){if(item.size>8*1024*1024)throw Error('This file exceeds the existing 8 MiB relay limit');const r=await job(item.parts,'read');return URL.createObjectURL(new Blob([Uint8Array.from(atob(r.data),c=>c.charCodeAt(0))]));}
 function remove(keys){for(const k of keys)if(k.startsWith('remote:'))hidden.add(k);localStorage.setItem(hiddenKey,JSON.stringify([...hidden]));for(let i=items.length-1;i>=0;i--)if(hidden.has(items[i].key))items.splice(i,1);}
 window.NovaRemoteMedia={items,refresh,load,remove};
})();
