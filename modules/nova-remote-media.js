/* Owner-only media discovery using the existing storage relay. */
(()=>{
 const items=[]; let pending=null, queue=Promise.resolve();
 const reads=new Map(), cache=new Map(); let cacheBytes=0; const maxCache=32*1024*1024;
 const hiddenKey='novaRemoteMediaHiddenV1';
 let hidden=new Set();try{hidden=new Set(JSON.parse(localStorage.getItem(hiddenKey)||'[]'))}catch(e){}
 function job(parts,op='browse',data=''){
  const run=async()=>{let r;const deadline=Date.now()+135000;do{r=await NovaSecurity.request('/storage/transfer',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({parts,op,data})});if(r.status!==409)break;status('NOVA Lab storage busy — waiting to '+op+' '+parts.join(' / '));await new Promise(resolve=>setTimeout(resolve,2500));}while(Date.now()<deadline);if(!r.ok)throw Error('Storage HTTP '+r.status);const {id}=await r.json();for(let i=0;i<110;i++){await new Promise(r=>setTimeout(r,1000));r=await NovaSecurity.request('/storage/result/'+encodeURIComponent(id));if(!r.ok)throw Error('Storage HTTP '+r.status);const {result}=await r.json();if(result){if(result.error)throw Error(result.error);return result;}}throw Error('NOVA Lab did not respond');};
  const guarded=()=>navigator.locks?navigator.locks.request('nova-storage-media',run):run();
  const p=queue.then(guarded);queue=p.catch(()=>{});return p;
 }
 const audio=/\.(mp3|wav|ogg|m4a|aac|flac|opus|webm)$/i;
 const video=/\.(mp4|webm|ogv|mov|m4v)$/i;
 function status(message){let el=document.getElementById('novaRemoteScanStatus');const list=document.getElementById('library');if(!el&&list){el=document.createElement('div');el.id='novaRemoteScanStatus';el.setAttribute('role','status');list.before(el);}if(el)el.textContent=message;}
 async function refresh(){if(pending)return pending;if(!window.NovaSecurity?.isOwner()){status('Sign in as owner to scan NOVA Lab');return;}pending=(async()=>{const errors=[];for(const [folder,type,pattern] of [['Music','music',audio],['Videos','video',video]]){const dirs=[[folder]],seen=new Set(),found=new Map();while(dirs.length){const parts=dirs.shift();const dir=JSON.stringify(parts);if(seen.has(dir))continue;seen.add(dir);status('Scanning '+parts.join(' / ')+' — '+found.size+' '+type+' files');try{const {rows}=await job(parts);if(!Array.isArray(rows))throw Error('Invalid folder response');for(const row of rows){const path=[...parts,row.name];if(row.folder){dirs.push(path);continue;}if(!pattern.test(row.name))continue;const key='remote:'+JSON.stringify(path);if(!hidden.has(key))found.set(key,{key,type,name:row.name,parts:path,size:row.size,remote:true});}const merged=new Map(items.map(x=>[x.key,x]));for(const [key,item] of found)merged.set(key,item);items.splice(0,items.length,...merged.values());window.dispatchEvent(new Event('nova:library-updated'));}catch(e){errors.push(parts.join('/')+': '+e.message);if(parts.length===1)break;}}if(!errors.some(e=>e.startsWith(folder))){for(let i=items.length-1;i>=0;i--)if(items[i].type===type&&!found.has(items[i].key))items.splice(i,1);window.dispatchEvent(new Event('nova:library-updated'));}}status(items.length+' remote media files'+(errors.length?' — '+errors.join('; '):' — scan complete'));if(errors.length)throw Error(errors.join('; '));})().finally(()=>pending=null);return pending;}
 async function fetchAudio(item){if(item.size>8*1024*1024)throw Error('This file exceeds the existing 8 MiB relay limit');const r=await job(item.parts,'read');return new Blob([Uint8Array.from(atob(r.data),c=>c.charCodeAt(0))],{type:({mp3:"audio/mpeg",wav:"audio/wav",ogg:"audio/ogg",m4a:"audio/mp4",flac:"audio/flac",aac:"audio/aac",opus:"audio/ogg",mp4:"video/mp4",webm:item.type==="video"?"video/webm":"audio/webm"})[item.name.split(".").pop().toLowerCase()]||"application/octet-stream"});}
 async function getBlob(item){
  if(!window.NovaSecurity?.isOwner())throw Error('Sign in as owner');
  const key=JSON.stringify([item.key,item.size]);
  if(cache.has(key)){const blob=cache.get(key);cache.delete(key);cache.set(key,blob);return blob;}
  let p=reads.get(key);
  if(!p){p=fetchAudio(item).then(blob=>{if(item.type==='music'&&blob.size<=maxCache){cache.set(key,blob);cacheBytes+=blob.size;while(cacheBytes>maxCache){const oldest=cache.keys().next().value;cacheBytes-=cache.get(oldest).size;cache.delete(oldest);}}return blob;}).finally(()=>reads.delete(key));reads.set(key,p);}
  return p;
 }
 async function load(item){return URL.createObjectURL(await getBlob(item));}
 function preload(item){if(item?.remote&&item.type==='music'&&item.size<=8*1024*1024&&!pending&&!reads.size)return getBlob(item).catch(()=>{});}
 function remove(keys){for(const k of keys)if(k.startsWith('remote:'))hidden.add(k);localStorage.setItem(hiddenKey,JSON.stringify([...hidden]));for(let i=items.length-1;i>=0;i--)if(hidden.has(items[i].key))items.splice(i,1);}
 window.NovaRemoteMedia={items,refresh,load,remove,preload};
})();
