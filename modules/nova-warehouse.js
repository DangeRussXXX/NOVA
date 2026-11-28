/* NOVA Warehouse — isolated Stage 1 interface. */
(() => {
  'use strict';
  window.novaCreateWarehouse = function () {
    const panel = document.createElement('div');
    panel.className = 'novaRightPanel';
    panel.innerHTML = `<div class="panelHeader">NOVA WAREHOUSE</div>
      <div class="panelBody" style="padding:12px;color:#f9f000;overflow:auto">
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px">
      <button class="control" data-mode="upload">UPLOAD</button><button class="control" data-mode="text">TEXT INPUT</button><button class="control" data-mode="voice">VOICE COMMAND</button><button class="control" data-mode="photo">PHOTO</button></div>
      <div data-entry hidden></div><p data-status role="status"></p>
      <h3>IN STOCK</h3><input data-search placeholder="Search parts..." aria-label="Search parts" style="width:100%;box-sizing:border-box;padding:8px;margin-bottom:8px">
      <div data-count></div><div data-stock style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;margin-top:10px"></div>
      </div>`;
    const entry=panel.querySelector('[data-entry]'), status=panel.querySelector('[data-status]'), stock=panel.querySelector('[data-stock]');
    const say=t=>status.textContent=t;
    const pending={upload:'Spreadsheet import',text:'Text entry',voice:'Voice commands',photo:'Photo identification'};
    panel.querySelectorAll('[data-mode]').forEach(b=>b.addEventListener('click',()=>{
      entry.hidden=false;entry.replaceChildren();
      const heading=panel.ownerDocument.createElement('strong');heading.textContent=pending[b.dataset.mode];entry.append(heading);
      const note=panel.ownerDocument.createElement('p');note.textContent='This input method will be connected to the Warehouse database in a later stage. No inventory changes are saved yet.';entry.append(note);
      say('Database not connected.');
    }));
    panel.querySelector('[data-count]').textContent='Inventory database not connected';
    stock.textContent='No inventory loaded.';
    panel.querySelector('[data-search]').addEventListener('input',()=>{stock.textContent='No inventory loaded.';});
    return panel;
  };
})();
