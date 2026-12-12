const state={runId:null,approvalId:null,eventSource:null};
const $=s=>document.querySelector(s);
const esc=v=>String(v??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

function setStatus(status){const el=$('#runStatus');el.textContent=status.replace('_',' ').toUpperCase();el.className='status-pill '+status;}
function renderTimeline(events){
  const box=$('#timeline');
  if(!events.length){box.className='timeline empty';box.innerHTML='<div class="empty-state"><span>◌</span><p>Waiting for the first event.</p></div>';return;}
  box.className='timeline';
  box.innerHTML=events.map(e=>'<div class="event"><small>'+esc(new Date(e.created_at).toLocaleTimeString())+' · '+esc(e.event_type)+'</small><strong>'+esc(e.message)+'</strong><p>'+esc(e.data?.tool||e.data?.approval_id||'audit event')+'</p></div>').join('');
}
function renderRun(payload){
  const run=payload.run||payload;
  setStatus(run.status);
  renderTimeline(payload.events||[]);
  $('#response').className=run.response?'response':'response-empty';
  $('#response').textContent=run.response||'Collecting evidence...';
  $('#evidenceCount').textContent=run.evidence?.length||0;
  $('#evidence').innerHTML=run.evidence?.length?run.evidence.map(item=>{
    const d=item.data||{};
    const summary=d.health?(d.health.status+' · '+d.health.error_rate*100+'% errors · '+d.health.p95_latency_ms+' ms p95'):d.run?(d.run.status+' · '+d.run.stage+' · '+(d.run.error||'no error')):d.incidents?(d.count+' matching incident(s)'):d.runbook?(d.runbook.title+' · '+(d.runbook.steps?.length||0)+' steps'):JSON.stringify(d);
    return '<div class="evidence-item"><strong>'+esc(item.source)+'</strong><p>'+esc(summary)+'</p></div>';
  }).join(''):'<div class="response-empty">No evidence yet.</div>';
  const approval=run.approval;
  state.approvalId=approval?.status==='pending'?approval.id:null;
  if(approval?.status==='pending'){
    $('#approvalPanel').classList.remove('hidden');$('#approvalTitle').textContent=approval.title;$('#approvalReason').textContent=approval.reason;$('#approvalArgs').textContent=JSON.stringify(approval.arguments,null,2);
  }else $('#approvalPanel').classList.add('hidden');
}
async function refreshOverview(){
  const data=await fetch('/api/overview').then(r=>r.json());
  $('#tools').innerHTML=data.tools.map(t=>'<div class="tool-item"><div><strong>'+esc(t.title)+'</strong><small>'+esc(t.description)+'</small></div><span class="tool-tag '+(t.read_only?'':'write')+'">'+(t.read_only?'READ ONLY':t.risk.toUpperCase())+'</span></div>').join('');
  $('#history').innerHTML=data.runs.length?data.runs.map(r=>'<div class="history-item"><button data-run="'+esc(r.id)+'"><span class="history-status">'+esc(r.status)+'</span><strong>'+esc(r.query.slice(0,70))+'</strong><small>'+esc(r.role)+' · '+esc(new Date(r.created_at).toLocaleString())+'</small></button></div>').join(''):'<div class="response-empty">No runs yet.</div>';
}
function watchRun(id){
  if(state.eventSource)state.eventSource.close();
  state.runId=id;state.eventSource=new EventSource('/api/runs/'+id+'/stream');
  state.eventSource.onmessage=e=>{const data=JSON.parse(e.data);renderRun(data);if(['complete','failed'].includes(data.run.status)){state.eventSource.close();refreshOverview();}};
  state.eventSource.onerror=()=>{if(state.eventSource)state.eventSource.close();};
}
async function startRun(){
  const query=$('#query').value.trim();if(query.length<3)return;
  $('#runBtn').disabled=true;setStatus('running');$('#response').textContent='Planning the investigation...';$('#response').className='response';
  const body={query,role:$('#role').value,failure_mode:$('#failureMode').value||null};
  const res=await fetch('/api/runs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await res.json();watchRun(data.run_id);setTimeout(()=>$('#runBtn').disabled=false,600);
}
async function decide(approved){
  if(!state.approvalId)return;
  const res=await fetch('/api/approvals/'+state.approvalId,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({approved})});
  renderRun({run:await res.json(),events:[]});refreshOverview();
}
$('#runBtn').addEventListener('click',startRun);
$('#query').addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='Enter')startRun();});
document.querySelectorAll('[data-scenario]').forEach(btn=>btn.addEventListener('click',()=>{$('#query').value=btn.dataset.scenario;$('#query').focus();}));
$('#approveBtn').addEventListener('click',()=>decide(true));$('#rejectBtn').addEventListener('click',()=>decide(false));
document.body.addEventListener('click',async e=>{const b=e.target.closest('[data-run]');if(!b)return;const d=await fetch('/api/runs/'+b.dataset.run).then(r=>r.json());renderRun(d);state.runId=b.dataset.run;});
$('#themeToggle').addEventListener('click',()=>document.body.classList.toggle('dark'));
refreshOverview();
