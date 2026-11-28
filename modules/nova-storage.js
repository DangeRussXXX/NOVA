window.novaBrowseStorage=function(folder){
 const w=openNovaInfoScreen('NOVA LAB '+folder,'<div id="storageBrowser"></div>');if(!w)return;
 const doc=w.document, root=doc.getElementById('storageBrowser');let generation=0;
 async function load(parts){
  const g=++generation;root.replaceChildren();const status=doc.createElement('p');status.textContent=parts.join(' / ')+' — Loading…';root.append(status);
  const button=(label,fn)=>{const b=doc.createElement('button');b.className='close';b.textContent=label;b.onclick=fn;root.append(b);};
  if(parts.length>1)button('BACK',()=>load(parts.slice(0,-1)));button('REFRESH',()=>load(parts));
  try{
   if(!window.NovaSecurity?.isOwner())throw Error('Owner sign-in required');
   let r=await NovaSecurity.request('/storage/browse',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({parts})});if(!r.ok)throw Error('HTTP '+r.status);const {id}=await r.json();
   for(let i=0;i<28;i++){
    await new Promise(resolve=>setTimeout(resolve,2000));if(w.closed||g!==generation)return;
    r=await NovaSecurity.request('/storage/result/'+encodeURIComponent(id),{method:'GET'});if(!r.ok)throw Error('HTTP '+r.status);const {result}=await r.json();if(!result)continue;
    if(result.error)throw Error(result.error);status.textContent=parts.join(' / ')+' — '+result.rows.length+' entries (maximum 500)';
    for(const row of result.rows){const line=doc.createElement('div');line.style.padding='8px';if(row.folder){const b=doc.createElement('button');b.className='close';b.textContent='📁 '+row.name;b.onclick=()=>load([...parts,row.name]);line.append(b);}else line.textContent=row.name+' · '+row.size.toLocaleString()+' bytes';root.append(line);}return;
   }throw Error('NOVA Lab did not respond in time');
  }catch(e){if(g===generation)status.textContent=e.message;}
 }load([folder]);
};
