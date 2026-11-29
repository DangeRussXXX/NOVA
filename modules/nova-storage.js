window.novaBrowseStorage=function(folder){
 const w=openNovaInfoScreen('NOVA LAB '+folder,'<div id="storageBrowser"></div>');if(!w)return;
 const doc=w.document,root=doc.getElementById('storageBrowser');let busy=false;const urls=[];
 w.addEventListener('unload',()=>urls.forEach(u=>w.URL.revokeObjectURL(u)));
 const limit=8*1024*1024;
 async function job(parts,op='browse',data=''){
  if(!window.NovaSecurity?.isOwner())throw Error('Owner sign-in required');
  let r=await NovaSecurity.request('/storage/transfer',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({parts,op,data})});if(!r.ok)throw Error('Storage request failed: HTTP '+r.status);const {id}=await r.json();
  for(let i=0;i<55;i++){await new Promise(resolve=>setTimeout(resolve,2000));if(w.closed)throw Error('Window closed');r=await NovaSecurity.request('/storage/result/'+encodeURIComponent(id));if(!r.ok)throw Error('HTTP '+r.status);const {result}=await r.json();if(!result)continue;if(result.error)throw Error(result.error);return result;}throw Error('NOVA Lab did not respond in time');
 }
 const types={pdf:'application/pdf',png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',gif:'image/gif',webp:'image/webp',mp3:'audio/mpeg',wav:'audio/wav',ogg:'audio/ogg',m4a:'audio/mp4',flac:'audio/flac',mp4:'video/mp4',webm:'video/webm',txt:'text/plain'};
 async function load(parts){
  if(busy)return;root.replaceChildren();const status=doc.createElement('p');root.append(status);status.textContent='Loading '+parts.join(' / ')+'…';
  const button=(parent,label,fn)=>{const b=doc.createElement('button');b.className='close';b.textContent=label;b.onclick=fn;parent.append(b);return b;};
  const run=async(fn)=>{if(busy)return;busy=true;try{await fn();}catch(e){status.textContent=e.message;}finally{busy=false;}};
  if(parts.length>1)button(root,'BACK',()=>load(parts.slice(0,-1)));button(root,'REFRESH',()=>load(parts));
  const input=doc.createElement('input');input.type='file';input.hidden=true;root.append(input);button(root,'UPLOAD',()=>{if(!busy)input.click();});
  input.onchange=async()=>{const f=input.files[0];if(!f||busy)return;let ok=false;await run(async()=>{if(f.size>limit)throw Error('Maximum file size: 8 MiB');status.textContent='Uploading '+f.name;const bytes=new Uint8Array(await f.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));await job([...parts,f.name],'upload',btoa(binary));ok=true;});if(ok)load(parts);};
  await run(async()=>{const result=await job(parts);status.textContent=parts.join(' / ')+' — '+result.rows.length+' entries · 8 MiB per file';
   for(const row of result.rows){const line=doc.createElement('div');line.style.padding='8px';root.append(line);if(row.folder){button(line,'📁 '+row.name,()=>load([...parts,row.name]));continue;}
    const ext=row.name.split('.').pop().toLowerCase(),type=types[ext]||'application/octet-stream';const name=doc.createElement('span');name.textContent=row.name+' · '+row.size.toLocaleString()+' bytes ';line.append(name);
    const retrieve=async(mode)=>run(async()=>{if(row.size>limit)throw Error('Maximum file size: 8 MiB');status.textContent='Retrieving '+row.name+'…';const r=await job([...parts,row.name],'read');const bytes=Uint8Array.from(atob(r.data),c=>c.charCodeAt(0));const file=new File([bytes],row.name,{type,lastModified:r.modified});
      if(mode==='music'){addMusicFiles([file],false,false);const idx=musicLibrary.findIndex(x=>x.file.name===file.name&&x.file.size===file.size&&x.file.lastModified===file.lastModified);if(idx>=0)playMusic(idx);}
      else if(type==='application/pdf'&&mode==='open'){
        // Chrome's PDF plugin can fail inside an about:blank popup iframe.
        // Use a top-level browser tab and an explicit user-activated link instead.
        const url=w.URL.createObjectURL(file);urls.push(url);
        const previous=line.querySelector('.nova-pdf-actions');if(previous)previous.remove();
        const actions=doc.createElement('div');actions.className='nova-pdf-actions';actions.style.padding='10px 0';
        const link=doc.createElement('a');link.href=url;link.target='_blank';link.rel='noopener noreferrer';link.className='close';link.textContent='VIEW PDF IN NEW TAB';actions.append(link);
        const save=doc.createElement('a');save.href=url;save.download=row.name;save.className='close';save.textContent='SAVE PDF';save.style.marginLeft='8px';actions.append(save);
        line.append(actions);status.textContent='PDF ready — select VIEW PDF IN NEW TAB';return;
      }
      else{const url=w.URL.createObjectURL(file);urls.push(url);if(mode==='download'||type==='application/octet-stream'){const a=doc.createElement('a');a.href=url;a.download=row.name;line.append(a);a.click();a.remove();}else{const el=doc.createElement(type.startsWith('image/')?'img':type.startsWith('video/')?'video':type.startsWith('audio/')?'audio':'iframe');el.src=url;el.style.maxWidth='100%';if(el.tagName==='IFRAME'){el.style.width='100%';el.style.height='65vh';if(type!=='application/pdf')el.setAttribute('sandbox','');}if(['AUDIO','VIDEO'].includes(el.tagName))el.controls=true;line.append(el);if(type==='application/pdf'){const link=doc.createElement('a');link.href=url;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Open PDF in new tab';link.style.display='block';line.append(link);}}}
      status.textContent='Ready: '+row.name;});
    button(line,'OPEN',()=>retrieve(type.startsWith('audio/')&&folder==='Music'?'music':'open'));button(line,'DOWNLOAD',()=>retrieve('download'));if(folder==='Music'&&type.startsWith('audio/'))button(line,'ADD / PLAY',()=>retrieve('music'));
   }
  });
 }load([folder]);
};
