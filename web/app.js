const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const statuses = ['Open','In progress','Blocked','Ready for review','Closed'];
let snapshot = null, selectedId = null, activeFilter = 'all', reviewer = 'Portfolio reviewer', preview = null, importText = '';

function clock() { return $('#clock').value + ':00+00:00'; }
function message(text, good = false) {
  ['#message', '#recordMessage'].forEach((selector) => {
    const element = $(selector);
    if (element) { element.textContent=text; element.className=good?'success':'error'; element.hidden=!text; }
  });
}
async function api(path,payload) {
  const response=await fetch(path,payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{});
  const data=await response.json();
  if(!response.ok) throw new Error(data.error||'The request could not be completed.');
  return data;
}
function showView(view) {
  document.querySelectorAll('[data-panel]').forEach((el)=>el.hidden=el.dataset.panel!==view);
  document.querySelectorAll('[data-view]').forEach((el)=>el.classList.toggle('active',el.dataset.view===view));
  if(view==='audit') loadAudit();
}
function statusClass(value) { return value==='Closed'?'closed':value==='Blocked'?'blocked':''; }

function renderQueue() {
  if(!snapshot) return;
  const search=$('#search').value.toLowerCase(),site=$('#site').value;
  const rows=snapshot.orders.filter((item)=>(!site||item.site===site)&&(!search||[item.id,item.title,item.asset,item.owner].join(' ').toLowerCase().includes(search))&&(activeFilter==='all'||activeFilter==='attention'&&item.flags.length||activeFilter==='closed'&&item.status==='Closed'));
  $('#recordCount').textContent=`(${rows.length})`;
  $('#records').innerHTML=rows.length?rows.map((item)=>`<tr class="${item.id===selectedId?'record-selected':''}"><td><button class="record-title" data-record="${escapeHtml(item.id)}"><span class="record-id">${escapeHtml(item.id)} · ${escapeHtml(item.asset)}</span>${escapeHtml(item.title)}</button><div class="record-sub">${escapeHtml(item.site)}</div></td><td>${escapeHtml(item.owner||'Unassigned')}<br><span class="status ${statusClass(item.status)}">${escapeHtml(item.status)}</span></td><td>${item.flags.length?item.flags.map((flag)=>`<span class="flag">${escapeHtml(flag.title)}</span>`).join(''):'<span class="clear-label">No flags</span>'}</td></tr>`).join(''):'<tr><td colspan="3">No records match these filters.</td></tr>';
  document.querySelectorAll('[data-record]').forEach((button)=>button.addEventListener('click',()=>selectRecord(button.dataset.record)));
}

function renderSnapshot(data) {
  snapshot=data;
  if(data.principal)reviewer=data.principal;
  const d=data.dashboard;
  $('#rollups').innerHTML='<table><thead><tr><th>Site</th><th>Orders</th><th>Unresolved</th><th>Overdue</th><th>Blocked</th><th>Reviewers</th></tr></thead><tbody>'+d.sites.map(r=>'<tr>'+[r.site,r.total,r.unresolved,r.overdue,r.blocked,r.reviewers].map(v=>'<td>'+escapeHtml(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table><h3>Closed records by last update (UTC)</h3>'+d.closures.map(r=>'<div>'+r.day+' <meter min="0" max="'+Math.max(...d.closures.map(x=>x.total))+'" value="'+r.total+'"></meter> '+r.total+'</div>').join('');

  const summary=data.summary;
  const cards=[['Active records',summary.active,'Open, blocked or awaiting review'],['Need attention',summary.flagged,'Records with an explainable flag'],['Missing owner',summary.missing_owner,'Someone needs the next action'],['Application audit',data.audit.valid?'Verified':'Check failed',`${data.audit.checked} saved events checked`]];
  $('#metrics').innerHTML=cards.map(([label,value,sub])=>`<section class="metric"><div class="metric-label">${escapeHtml(label)}</div><div class="metric-value ${typeof value==='string'?'audit-ok':''}">${escapeHtml(value)}</div><div class="metric-sub">${escapeHtml(sub)}</div></section>`).join('');
  const selectedSite=$('#site').value;
  $('#site').innerHTML='<option value="">All demo sites</option>'+[...new Set(data.orders.map((item)=>item.site))].sort().map((site)=>`<option value="${escapeHtml(site)}">${escapeHtml(site)}</option>`).join('');
  $('#site').value=selectedSite;
  $('#handoverExport').href=`/api/export?format=markdown&as_of=${encodeURIComponent(clock())}`;
  $('#csvExport').href=`/api/export?as_of=${encodeURIComponent(clock())}`;
  renderQueue();
  if(!selectedId&&data.orders.length) selectedId=data.orders[0].id;
  if(selectedId) renderDetail(data.orders.find((item)=>item.id===selectedId));
}

async function selectRecord(id) {
  selectedId=id;
  renderQueue();
  renderDetail(snapshot.orders.find((item)=>item.id===id));
  if (window.innerWidth <= 1000) $('#detail').scrollIntoView({block:'start'});
}

function renderDetail(item) {
  if(!item) { $('#detail').innerHTML='<p class="empty">Choose a record to inspect.</p>'; return; }
  $('#detail').innerHTML=`<p class="eyebrow">${escapeHtml(item.id)} / VERSION ${item.version}</p><h2>${escapeHtml(item.title)}</h2><p class="small muted">${escapeHtml(item.site)} · ${escapeHtml(item.asset)}</p><div class="detail-flags ${item.flags.length?'':'detail-clean'}">${item.flags.length?item.flags.map((flag)=>`<p><strong>${escapeHtml(flag.title)}</strong><br>${escapeHtml(flag.detail)}</p>`).join(''):'No documentation flags at the selected analysis time.'}</div><form id="recordForm"><div class="field"><label for="owner">Owner or responsible team</label><input id="owner" name="owner" value="${escapeHtml(item.owner)}" maxlength="400"></div><div class="field-row"><div class="field"><label for="status">Status</label><select id="status" name="status">${statuses.map((status)=>`<option ${status===item.status?'selected':''}>${escapeHtml(status)}</option>`).join('')}</select></div><div class="field"><label for="priority">Priority</label><select id="priority" name="priority">${[1,2,3].map((value)=>`<option value="${value}" ${value===item.priority?'selected':''}>${value} · ${['High','Standard','Routine'][value-1]}</option>`).join('')}</select></div></div><div class="field"><label for="due">Due time, UTC</label><input id="due" name="due" type="datetime-local" value="${escapeHtml(item.due_at.slice(0,16))}" required></div><div class="field"><label for="evidence">Evidence reference</label><input id="evidence" name="evidence" value="${escapeHtml(item.evidence)}" maxlength="400" placeholder="Supporting record ID or link"><p class="help">Required when closing. A reference still needs human verification.</p></div><div class="field"><label for="note">Current record note</label><textarea id="note" name="note" maxlength="1200">${escapeHtml(item.note)}</textarea></div><div class="field"><label for="changeNote">Reason for this change</label><textarea id="changeNote" name="changeNote" maxlength="1200" placeholder="Required when reopening a closed record"></textarea></div><div class="field reviewer"><label for="reviewer">Recorded reviewer or team</label><input id="reviewer" name="reviewer" value="${escapeHtml(reviewer)}" required maxlength="100"><p class="help">Self-entered reviewer label for this local demonstration.</p></div><button class="button full spaced" type="submit">Save update</button><div id="recordMessage" role="status" aria-live="polite" hidden></div></form><details class="record-history"><summary>View this record’s history</summary><div id="recordHistory"><p class="muted small">Loading history…</p></div></details>`;
  if(snapshot.principal){
    $('#reviewer').readOnly=true;$('#reviewer').nextElementSibling.textContent='Account recorded by the server.';
    if(snapshot.principal==='employee')for(const id of ['status','priority','due'])$('#'+id).disabled=true;
  }
  $('#recordForm').addEventListener('submit',async(event)=>{
    event.preventDefault();
    const values=new FormData(event.target);
    reviewer=String(values.get('reviewer'));
    try {
      await api(`/api/orders/${encodeURIComponent(item.id)}`,{expected_version:item.version,actor:reviewer,as_of:clock(),change_note:String(values.get('changeNote')),patch:snapshot.principal==='employee'?{owner:values.get('owner'),evidence:values.get('evidence'),note:values.get('note')}:{owner:String(values.get('owner')),status:String(values.get('status')),priority:Number(values.get('priority')),due_at:String(values.get('due'))+':00+00:00',evidence:String(values.get('evidence')),note:String(values.get('note'))}});
      await load();message('Saved '+item.id+' with a new audit event.',true);
    } catch(error) { message(error.message); }
  });
  loadRecordHistory(item.id);
}

async function loadRecordHistory(id) {
  try {
    const data=await api('/api/history?id='+encodeURIComponent(id));
    if(id!==selectedId||!$('#recordHistory')) return;
    $('#recordHistory').innerHTML=data.events.map((event)=>{
      const changes=Object.keys(event.after).filter((key)=>!['version','updated_at'].includes(key)&&JSON.stringify(event.before[key])!==JSON.stringify(event.after[key]));
      return `<article class="history-entry"><strong>#${event.sequence} ${escapeHtml(event.action)}</strong><p>${escapeHtml(event.actor)}<br>${escapeHtml(event.effective_at)}</p>${event.change_note?`<p>${escapeHtml(event.change_note)}</p>`:''}<ul>${changes.slice(0,6).map((key)=>`<li>${escapeHtml(key)}: ${escapeHtml(event.before[key]??'—')} → ${escapeHtml(event.after[key])}</li>`).join('')}</ul><span class="audit-hash">${escapeHtml(event.event_hash.slice(0,22))}…</span></article>`;
    }).join('');
  } catch(error) { message(error.message); }
}

async function loadAudit() {
  try {
    const data=await api('/api/history');
    $('#auditSummary').textContent=`${data.events.length} saved events. Each entry retains the previous record, updated record and change note.`;
    $('#auditRows').innerHTML=data.events.map((event)=>`<tr><td>#${event.sequence}<br><strong>${escapeHtml(event.order_id)}</strong></td><td>${escapeHtml(event.action)}<br><span class="muted small">${escapeHtml(event.actor)}</span></td><td>${escapeHtml(event.effective_at)}</td><td>${escapeHtml(event.change_note)}</td><td><details><summary>Before / after</summary><pre>${escapeHtml(JSON.stringify({before:event.before,after:event.after},null,2))}</pre></details></td></tr>`).join('');
  } catch(error) { message(error.message); }
}

async function load() { renderSnapshot(await api('/api/snapshot?as_of='+encodeURIComponent(clock()))); }
document.querySelectorAll('[data-view]').forEach((button)=>button.addEventListener('click',()=>showView(button.dataset.view)));
$('.brand').addEventListener('click',(event)=>{event.preventDefault();showView('desk');window.scrollTo(0,0);});
const refresh=document.createElement('button');
refresh.className='text-button';refresh.textContent='Refresh records';refresh.id='refreshDesk';
refresh.addEventListener('click',()=>load().then(()=>message('Records refreshed.',true)).catch((error)=>message(error.message)));
$('.review-toolbar').append(refresh);
document.querySelectorAll('[data-filter]').forEach((button)=>button.addEventListener('click',()=>{activeFilter=button.dataset.filter;document.querySelectorAll('[data-filter]').forEach((el)=>el.classList.toggle('selected',el===button));renderQueue();}));
$('#search').addEventListener('input',renderQueue);
$('#site').addEventListener('change',renderQueue);
$('#clock').addEventListener('change',()=>load().catch((error)=>message(error.message)));
$('#refreshAudit').addEventListener('click',loadAudit);
$('#file').addEventListener('change',async(event)=>{
  const file=event.target.files[0]; if(!file) return;
  try {
    importText=await file.text();preview=await api('/api/import/preview',{csv:importText});
    $('#importName').textContent=file.name;
    $('#importResult').innerHTML=`<div class="import-summary"><strong>${preview.accepted.length} accepted</strong> · ${preview.rejected.length} quarantined<br><span class="small">SHA-256 ${escapeHtml(preview.sha256.slice(0,25))}…</span></div><div class="table-wrap"><table><thead><tr><th>Row / ID</th><th>Result</th></tr></thead><tbody>${preview.accepted.map((row)=>`<tr><td>${escapeHtml(row.id)}</td><td class="clear-label">Ready to save: ${escapeHtml(row.title)}</td></tr>`).join('')}${preview.rejected.map((row)=>`<tr><td>Row ${row.line}: ${escapeHtml(row.id)}</td><td>${escapeHtml(row.reason)}</td></tr>`).join('')}</tbody></table></div>`;
    $('#commitImport').disabled=!preview.accepted.length;message('');
  } catch(error) { preview=null;$('#commitImport').disabled=true;message(error.message); }
});
$('#commitImport').addEventListener('click',async()=>{
  if(!preview) return;
  try {
    const result=await api('/api/import/commit',{csv:importText,sha256:preview.sha256,actor:reviewer,as_of:clock()});
    $('#commitImport').disabled=true;preview=null;await load();message(`Saved ${result.inserted} records. ${result.rejected.length} rows remain quarantined.`,true);
  } catch(error) { message(error.message); }
});
load().catch((error)=>message(error.message));
