/* The Delve — the board, rendered.
 *
 * This file owns NO game state. `S` is whatever the server last said. Actions
 * are posted as intent; the server decides whether they are legal and returns
 * the new board. A long poll on /events means a change is on screen the moment
 * it happens. localStorage holds preferences only — sound, drawer height.
 */
const SEV = {high:'#ff6b6b', med:'#e8b44a', low:'#5ad8e0'};
const SEVL = {high:'CRITICAL', med:'MAJOR', low:'MINOR'};
const esc = s => String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');

let S = null;                 // the board, straight from the server
let cur = null, sel = null, pins = [], pi = -1, roaming = false;
let lastSeen = -1, lastLog = 0, lastTurn = null;
let PEND = [];                // your messages, shown before the server confirms
let TYPING = new Set();       // who is expected to answer
let typingAt = 0;

const P   = () => Object.fromEntries((S.party||[]).map(p => [p.id, p]));
const me  = () => (S.party||[]).find(p => p.id === 'hand') || {ap:0, apmax:5};
const mon = id => (S.monsters||[]).find(m => String(m.id) === String(id));
const alive = m => m && (m.st === 'lurking' || m.st === 'wounded');
const verdictOf = m => (S.verdicts||{})[String(m.id)];
const liveM = () => (S.monsters||[]).filter(m => alive(m) && (verdictOf(m)||{}).v !== 'banished');
const cornered = m => m && m.hp <= 0 && alive(m);
const myFight = () => (S.monsters||[]).find(m => (S.eng||{})[String(m.id)] === 'hand' && alive(m));
const myTurn = () => S && S.turn === 'hand';
const boutsOf = id => (S.bouts||{})[String(id)] || [];
const signersOf = id => (S.sign||{})[String(id)] || {};

/* ===================== transport ===================== */
async function pullState() {
  const r = await fetch('/state', {cache:'no-store'});
  S = await r.json();
  lastSeen = S.version;
  netOk();
  renderAll();
}
async function events() {
  for (;;) {
    try {
      const r = await fetch('/events?since=' + lastSeen, {cache:'no-store'});
      const b = await r.json();
      netOk();
      if (b && !b.idle && b.version > lastSeen) { S = b; lastSeen = b.version; renderAll(); }
    } catch (e) {
      netBad('Lost the table server. Nothing you do is reaching her.');
      await new Promise(r => setTimeout(r, 2000));
    }
  }
}
async function act(kind, payload) {
  const body = Object.assign({kind}, payload || {});
  try {
    const r = await fetch('/act', {method:'POST', headers:{'Content-Type':'application/json'},
                                   body: JSON.stringify(body)});
    const j = await r.json();
    if (j.refused) { S = j.board; lastSeen = S.version; renderAll(); refuse(j.refused); return false; }
    S = j.board; lastSeen = S.version; renderAll();
    netOk('sent ' + kind);
    return true;
  } catch (e) { netBad('Send failed (' + e.message + '). Your ' + kind + ' did not reach her.'); return false; }
}
function netOk(msg) {
  // the pill reflects the connection, not whether there was a message to show
  conn.textContent = '● table live'; conn.className = 'pill wt';
  const n = document.getElementById('net'); if (!n) return;
  if (!msg) { n.className = 'netbar'; n.innerHTML = ''; return; }
  n.className = 'netbar ok'; n.innerHTML = '✅ ' + esc(msg) + ' — SnarkGirl has it';
  clearTimeout(netOk._t); netOk._t = setTimeout(() => { n.className = 'netbar'; n.innerHTML=''; }, 3000); }
function netBad(msg) { const n = document.getElementById('net'); if (n) {
    n.className = 'netbar bad'; n.innerHTML = '⛔ <b>' + esc(msg) + '</b>'; }
  conn.textContent = '○ server down'; conn.className = 'pill off'; }
function refuse(msg) { const n = document.getElementById('net');
  if (n) { n.className = 'netbar bad'; n.innerHTML = '🚫 <b>' + esc(msg) + '</b>';
           clearTimeout(refuse._t); refuse._t = setTimeout(() => { n.className='netbar'; n.innerHTML=''; }, 6000); }
  T('🚫 ' + msg); beep('hit'); }

/* ===================== sound ===================== */
let SFX = localStorage.getItem('delve_sfx') !== '0', AC = null;
const ac = () => { if (!AC) { try { AC = new (window.AudioContext||window.webkitAudioContext)(); } catch(e){} } return AC; };
function tone(f,t0,dur,vol,type){ const c=ac(); if(!c) return;
  const o=c.createOscillator(), g=c.createGain();
  o.type=type||'sine'; o.frequency.setValueAtTime(f,c.currentTime+t0);
  g.gain.setValueAtTime(0,c.currentTime+t0);
  g.gain.linearRampToValueAtTime(vol,c.currentTime+t0+0.012);
  g.gain.exponentialRampToValueAtTime(0.0001,c.currentTime+t0+dur);
  o.connect(g); g.connect(c.destination); o.start(c.currentTime+t0); o.stop(c.currentTime+t0+dur+0.02); }
function beep(k){ if(!SFX) return; const c=ac(); if(!c) return; if(c.state==='suspended') c.resume();
  if(k==='banter'){tone(587.33,0,.16,.07);tone(880,.075,.22,.055);}
  else if(k==='turn'){tone(659.25,0,.13,.07);tone(987.77,.09,.13,.07);tone(1318.5,.18,.3,.06);}
  else if(k==='kill'){tone(146.83,0,.42,.13,'triangle');tone(98,.05,.55,.1,'triangle');}
  else if(k==='flee'){tone(392,0,.2,.05);tone(261.63,.12,.42,.045);}
  else if(k==='hit'){tone(196,0,.1,.09,'square');tone(130.81,.05,.16,.06,'square');}
  else if(k==='loot'){tone(1046.5,0,.12,.06);tone(1396.9,.08,.12,.06);tone(1760,.16,.34,.05);} }
function toggleSfx(){ SFX=!SFX; localStorage.setItem('delve_sfx', SFX?'1':'0');
  const b=document.getElementById('sfxb'); if(b) b.textContent = SFX?'🔊':'🔇';
  if(SFX) beep('banter'); T(SFX?'🔊 Sound on.':'🔇 Muted.'); }

/* ===================== refs: monsters, people, #file:line ===================== */
const WHO = {oracle:'oracle',ranger:'ranger',delver:'delver',sg:'sg',snarkgirl:'sg',dm:'sg',all:'all',party:'all',everyone:'all'};
const nameOf = k => k==='sg' ? {ic:'🕯️',n:'SnarkGirl',col:'#ff6b9d'}
                  : k==='all' ? {ic:'👥',n:'everyone',col:'#9b90b4'} : (P()[k]||{ic:'?',n:k,col:'#888'});
const shortOf = f => f.split('/').pop();
const fileByShort = s => { const r=(S.rooms||[]).find(x=>x.short.toLowerCase()===s.toLowerCase()); return r?r.f:null; };
function idxOfLine(file,n){ const F=(S.files||{})[file]; if(!F) return null;
  for(let i=0;i<F.lines.length;i++) if(String(F.lines[i].n)===String(n)) return i; return null; }
function chipMentions(t){ return esc(t).replace(/@([a-z]+)/gi,(m,w)=>{ const k=WHO[w.toLowerCase()];
  if(!k) return m; const p=nameOf(k);
  return `<span class="ment" style="background:${p.col}22;color:${p.col}">@${p.n}</span>`; }); }
function chipRefs(html){ return html.replace(/#([A-Za-z0-9._-]+)(?::(\d+))?/g,(m,f,n)=>{
  const full=fileByShort(f); if(!full) return m;
  return `<span class="fref" onclick="gotoRef('${full}',${n||'null'})">#${f}${n?':'+n:''}</span>`; }); }
function linkify(t){ return chipRefs(String(t).replace(/\[\[(m|p|file):([^|\]]+)\|([^\]]+)\]\]/g,(x,k,id,lbl)=>{
  let col='#5ad8e0';
  if(k==='m'){ const m=mon(id); col = m ? (alive(m)?SEV[m.sev]:'#8a8a8a') : '#888'; }
  if(k==='p') col=(P()[id]||{}).col||'#888';
  return `<span class="ref r-${k}" style="color:${col}" data-k="${k}" data-id="${esc(id)}"
    onmouseenter="tipOn(event)" onmousemove="tipMove(event)" onmouseleave="tipOff()"
    onclick="refGo('${k}','${esc(id)}')">${lbl}</span>`; })); }
function gotoRef(file,n){ go(file); if(n!=null){ const i=idxOfLine(file,n);
  if(i!==null) setTimeout(()=>flash(i),120); else T('Line '+n+' is not in this diff.'); } }
function refGo(k,id){ tipOff();
  if(k==='m'){ const m=mon(id); if(!m) return; pane('mon'); sel=m.id; board(); go(m.file,m.id);
    setTimeout(()=>{const c=document.querySelector('#board .fc.sel'); if(c)c.scrollIntoView({block:'center'});},60); }
  else if(k==='p') sheet(id); else go(id); }
const hpbar = (m,w) => `<span class="hpb" style="width:${w||70}px"><i style="width:${m.max?Math.round(m.hp/m.max*100):0}%;background:${alive(m)?SEV[m.sev]:'#666'}"></i></span>`;
const stLabel = m => m.st==='slain'?'SLAIN' : m.st==='fled'?'FLED' : cornered(m)?'CORNERED' : (SEVL[m.sev]||'');

function tipOn(e){ const el=e.currentTarget, k=el.dataset.k, id=el.dataset.id; let h='';
  if(k==='m'){ const m=mon(id); if(!m) return; const p=P()[m.by]||{ic:'?',n:m.by,col:'#888'};
    const col=alive(m)?SEV[m.sev]:'#8a8a8a';
    h=`<div class="th2"><span class="sv2" style="background:${col}22;color:${col}">${stLabel(m)}</span>
       <span class="ti">${esc(m.name)}</span></div>
       <div class="wy" style="color:#ece6f5;font-weight:600;margin-bottom:6px">${esc(m.ttl)}</div>
       <div class="mt" style="margin:0 0 7px">${hpbar(m,96)}<span>${m.hp}/${m.max} HP</span>
        <span style="color:${p.col}">· ${p.ic} drawn by ${p.n}</span></div>
       <div class="wy">${esc(m.why)}</div><div class="ev2">${esc(m.ev)}</div>
       ${m.hand?'<div class="go2" style="color:#ff9f45">✋ immune to reading — only a live run damages it</div>':''}
       <div class="go2">click to open it in the code</div>`; }
  else if(k==='p'){ const p=P()[id]; if(!p) return;
    const n=(S.monsters||[]).filter(x=>x.by===id&&alive(x)).length;
    h=`<div class="th2"><span style="font-size:19px">${p.ic}</span>
       <span class="ti" style="color:${p.col}">${p.n}<span style="font-weight:400;font-size:10px;color:#6a5f84"> · ${p.tag}</span></span></div>
       <div class="wy">${esc(p.blurb)}</div>
       <div class="ev2">${(p.stats||[]).map(s=>s[0]+' '+s[1]).join('   ')}</div>
       <div class="mt"><span>⚡ ${p.ap}/${p.apmax}</span><span>· 🎲 ${esc(p.roll||'')}</span><span>· ${n} standing</span></div>
       <div class="go2">click for their sheet</div>`; }
  else { const r=(S.rooms||[]).find(x=>x.f===id); if(!r) return;
    h=`<div class="th2"><span class="ti">▣ ${r.short}</span></div>
       <div class="wy">+${r.adds} / -${r.dels}${r.n?` · ${r.n} monster${r.n===1?'':'s'} here`:' · clear'}</div>
       <div class="go2">click to open</div>`; }
  tip.innerHTML=h; tip.classList.add('on'); tipMove(e); }
function tipMove(e){ const w=tip.offsetWidth, hh=tip.offsetHeight;
  let x=e.clientX+16, y=e.clientY+16;
  if(x+w>innerWidth-10) x=e.clientX-w-16; if(y+hh>innerHeight-10) y=e.clientY-hh-16;
  tip.style.left=Math.max(8,x)+'px'; tip.style.top=Math.max(8,y)+'px'; }
function tipOff(){ tip.classList.remove('on'); }

/* ===================== rooms & code ===================== */
function rooms(){
  tabs.innerHTML=(S.rooms||[]).map(r=>`<div class="tab" data-f="${r.f}" onclick="go('${r.f}')">${r.short}${r.n?`<span class="b">${r.n}</span>`:''}</div>`).join('');
  if(!cur && S.rooms && S.rooms.length) cur = S.rooms[0].f;
}
function go(f,fid){ if(!f) return; cur=f;
  document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('on',t.dataset.f===f));
  const F=(S.files||{})[f], R=(S.rooms||[]).find(r=>r.f===f)||{adds:0,dels:0,n:0};
  vp.textContent=f; vs.textContent=`+${R.adds} / -${R.dels}  ·  ${R.n} monster${R.n===1?'':'s'}`;
  if(!F){ code.innerHTML='<div style="padding:30px;color:#6a5f84">Not part of this diff.</div>'; return; }
  pins=[]; (S.monsters||[]).filter(x=>x.file===f&&x.line!=null).forEach(x=>pins.push(x.line));
  pins.sort((a,b)=>a-b); pi=-1;
  code.innerHTML=F.lines.map((L,i)=>`<div class="lw"><div class="ln ${L.t}" id="L${i}" data-i="${i}">
    <span class="g"></span><span class="n"><span class="plus" onclick="event.stopPropagation();compose(${i},${i})" title="raise an issue on this line">+</span>${L.n}</span>
    <span class="c">${esc(L.c)||' '}</span></div><div class="th" id="T${i}"></div></div>`).join('');
  wireDrag(); anno();
  if(fid!==undefined){ const m=mon(fid); if(m&&m.line!=null) flash(m.line); } }
function flash(i){ const el=document.getElementById('L'+i); if(!el) return;
  el.scrollIntoView({block:'center',behavior:'smooth'});
  el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); }
function jumpPin(d){ if(!pins.length){T('Nothing in this room.');return}
  pi=(pi+d+pins.length)%pins.length; flash(pins[pi]); }

function anno(){
  code.querySelectorAll('.th').forEach(t=>[...t.children].forEach(c=>{ if(!c.classList.contains('cmp')) c.remove(); }));
  const fb=code.querySelector('.filebar'); if(fb) fb.remove();
  (S.monsters||[]).filter(m=>m.file===cur&&m.line!=null).forEach(m=>{
    const host=document.getElementById('T'+m.line); if(!host) return;
    const p=P()[m.by]||{ic:'?',n:m.by,col:'#888'}, col=alive(m)?SEV[m.sev]:'#8a8a8a', vd=verdictOf(m);
    const d=document.createElement('div');
    d.className='fnote '+m.st+' '+(vd?vd.v+' ':'')+(sel===m.id?'open':'');
    d.style.borderLeftColor=col;
    d.onclick=e=>{ if(e.target.tagName!=='BUTTON') d.classList.toggle('open'); };
    const sg=signersOf(m.id);
    d.innerHTML=`<div class="r1"><div class="av" style="background:${p.col}1a">${p.ic}</div>
      <div class="ttl"><span class="mn" style="color:${col}">${esc(m.name)}</span> — ${esc(m.ttl)}</div>
      ${vd?`<div class="vch ${vd.v==='banished'?'s':'d'}">${vd.v==='banished'?'BANISHED':'SET ASIDE'}</div>`:''}
      <div class="sv" style="background:${col}22;color:${col}">${stLabel(m)}</div></div>
      <div class="meta">${hpbar(m)}<span>${m.hp}/${m.max} HP</span>
       <span style="color:${p.col}">· drawn by ${p.n}</span>
       ${(S.eng||{})[String(m.id)]&&alive(m)?`<span style="color:#ff6b6b">· ⚔️ engaged by ${nameOf(S.eng[String(m.id)]).n}</span>`:''}
       ${m.hand?'<span style="color:#ff9f45">· ✋ only a live run damages it</span>':''}
       ${m.st==='slain'?`<span style="color:#7ddb8f">· 💀 ${Object.keys(sg).length} signed</span>`:''}
       ${m.st==='fled'?'<span style="color:#9b90b4">· 🌫️ no kill, no loss</span>':''}
       <span style="opacity:.6">· click to expand</span></div>
      <div class="body"><div class="why">${esc(m.why)}</div><div class="ev">${esc(m.ev)}</div>
      ${bouts(m,col)}
      <div class="btns">${btns(m)}</div></div>`;
    host.appendChild(d);
    const ln=document.getElementById('L'+m.line);
    if(ln){ const g=ln.querySelector('.g');
      g.textContent = alive(m) ? (cornered(m)?'⚖️':'👾') : (m.st==='slain'?'💀':'🌫️');
      g.style.background=col+'22'; } });
  const loose=(S.monsters||[]).filter(m=>m.file===cur&&m.line==null);
  if(loose.length){ const b=document.createElement('div'); b.className='filebar';
    b.innerHTML=loose.map(m=>`<b>${(P()[m.by]||{ic:''}).ic} ${esc(m.name)}</b> — ${esc(m.ttl)}`).join('<br>')+
      `<br><span style="opacity:.6">(about code this PR didn't change, so it has no line in the diff)</span>`;
    code.insertBefore(b, code.firstChild); } }
function bouts(m,col){ const h=boutsOf(m.id); if(!h.length) return '';
  return `<div class="bouts inl">`+h.map(b=>{
    const who = b.by==='hand' ? {ic:'✋',n:'You',col:'#ff9f45'} : (P()[b.by]||{ic:'👾',n:'',col:col});
    return `<div class="bt ${b.by==='hand'?'you':'party'}"><b style="color:${who.col}">${who.ic} ${who.n}</b> ${esc(b.claim)}</div>
     ${b.defence?`<div class="bt mon" style="border-color:${col}55"><b style="color:${col}">👾 ${esc(m.name)}</b> ${esc(b.defence)}
       <span class="res ${b.dmg>0?'hit':'miss'}">${b.dmg>0?'−'+b.dmg+' HP':'held'}</span></div>`
      :`<div class="bt pend2">👾 composing an answer…</div>`}`; }).join('')+`</div>`; }
function btns(m){ const vd=verdictOf(m), mine=(S.eng||{})[String(m.id)]==='hand';
  if(!alive(m)) return `<button onclick="event.stopPropagation();askAbout(${m.id})">💬 ask about it</button>`;
  if(cornered(m)) return `<button class="callb" onclick="event.stopPropagation();callPanel(${m.id})">⚖️ call it — is this really a bug?</button>`;
  if(mine) return `<button onclick="event.stopPropagation();openAttack(${m.id})">🗡️ press the argument <i>1 AP</i></button>
    <button onclick="event.stopPropagation();act('flee',{monster:${m.id}})">🏳️ flee <i>1 AP</i></button>`;
  return `<button onclick="event.stopPropagation();act('engage',{monster:${m.id}})">⚔️ engage <i>2 AP · ends turn</i></button>
    <button onclick="event.stopPropagation();askAbout(${m.id})">💬 ask</button>`; }

/* ===================== monsters pane ===================== */
function board(){
  const up=liveM(); bc.textContent=up.length+' up';
  const ban=(S.monsters||[]).filter(m=>(verdictOf(m)||{}).v==='banished');
  const order=[...(S.monsters||[])].filter(m=>(verdictOf(m)||{}).v!=='banished')
    .sort((a,b)=>(alive(b)-alive(a))||(a.hp-b.hp));
  document.getElementById('board').innerHTML = order.map(m=>{
    const p=P()[m.by]||{ic:'?',n:m.by,col:'#888'}, col=alive(m)?SEV[m.sev]:'#8a8a8a', vd=verdictOf(m);
    const sg=Object.keys(signersOf(m.id)).length;
    return `<div class="fc ${m.st} ${sel===m.id?'sel':''}" style="border-left-color:${col}" onclick="refGo('m',${m.id})">
      <div class="r1"><span class="sev" style="background:${col}"></span>
      <span class="ttl"><span class="mn" style="color:${col}">${esc(m.name)}</span><br><span class="sub">${esc(m.ttl)}</span></span></div>
      <div class="r2">${hpbar(m,56)}<span>${m.hp}/${m.max}</span>
      <span class="chip" style="background:${p.col}22;color:${p.col}">${p.ic}</span>
      ${cornered(m)?'<span class="chip corn">⚖️ cornered</span>':''}
      ${(S.eng||{})[String(m.id)]?'<span class="chip" style="background:#3a1a1a;color:#ff8f8f">⚔️ engaged</span>':''}
      ${m.hand?'<span class="chip" style="background:#3a2d15;color:#e8b44a">✋only you</span>':''}
      ${m.st==='slain'?`<span class="chip" style="background:#1d3326;color:#7ddb8f">💀 ${sg} signed</span>`:''}
      ${m.st==='fled'?'<span class="chip" style="background:#262033;color:#9b90b4">🌫️ fled · no loss</span>':''}
      ${vd?`<span class="vch d">SET ASIDE</span>`:''}</div></div>`; }).join('')
    + (ban.length?`<div class="banbox" onclick="this.classList.toggle('open')">
        🔥 <b>${ban.length} banished</b> — not worth fixing<span style="float:right;opacity:.6">show</span>
        <div class="banlist">${ban.map(m=>`<div>${esc(m.name)} — <i>${esc((verdictOf(m)||{}).note||'no reason given')}</i></div>`).join('')}</div></div>`:''); }

function renderBag(){
  const ks=Object.keys(S.items||{}); gc.textContent=ks.length||'';
  document.getElementById('bag').innerHTML = ks.length ? ks.map(k=>{ const it=S.items[k];
    return `<div class="item ${it.equipped?'eq':''}"><div class="ii">${it.ic||'🎁'}</div><div class="ib">
      <div class="iname">${esc(it.n)}${it.qty>1?' ×'+it.qty:''}${it.equipped?'<span class="eqt">EQUIPPED</span>':''}</div>
      <div class="iuse">${esc(it.use||'')}</div><div class="ifrom">dropped by ${esc(it.from||'?')}</div></div>
      ${it.kind==='accessory'?'':'<span class="iq">free to use</span>'}</div>`; }).join('')
    : `<div class="empty2">Pack is empty. Monsters drop loot when they are <b>slain</b> — not when they flee.</div>`; }

/* ===================== banter ===================== */
function dlgR(){
  const L=(S.log||[]).concat(PEND);
  dlg.innerHTML = L.map(e=>{
    const who = e.who==='hand' ? {ic:'✋',n:'You',col:'#ff9f45'} : nameOf(e.who);
    const body = e.kind==='turn'
      ? `<div class="tx">${linkify(e.one||e.text)}</div>
         ${e.one&&e.text?`<div class="tx it">“${esc(e.text)}”</div>`:''}`
      : `<div class="tx">${e.icon?e.icon+' ':''}${chipRefs(chipMentions(e.text||''))}</div>`;
    const tag = e.pending ? '<span class="sending"><i></i><i></i><i></i> sending</span>'
              : e.failed  ? '<span class="failed">did not send</span>'
              : e.to ? `<span class="rm"> → ${(Array.isArray(e.to)?e.to:[e.to]).map(k=>nameOf(k).n).join(', ')}</span>` : '';
    return `<div class="msg ${e.pending?'pending':''} ${e.failed?'failed':''}">
      <div class="av" style="background:${who.col}1a">${who.ic}</div><div class="bd">
      <div class="nm" style="color:${who.col}">${who.n}<span class="rm"> R${e.round}${e.room?' · '+esc(e.room):''}</span>${tag}</div>
      ${body}</div></div>`; }).join('')
    + [...TYPING].map(k=>{ const p=nameOf(k);
        return `<div class="msg typing"><div class="av" style="background:${p.col}1a">${p.ic}</div>
          <div class="bd"><div class="nm" style="color:${p.col}">${p.n}</div>
          <div class="bub"><i></i><i></i><i></i></div></div></div>`; }).join('');
  qn2.textContent = L.filter(e=>e.who==='hand').length || '';
  scrollBanter(); }
const scrollBanter = () => { const p=document.getElementById('p-banter');
  if(p) requestAnimationFrame(()=>{ p.scrollTop=p.scrollHeight; }); };
function pane(p){ document.querySelectorAll('.rt').forEach(b=>b.classList.toggle('on',b.dataset.p===p));
  document.querySelectorAll('.pane').forEach(d=>d.classList.toggle('on',d.id==='p-'+p)); }

/* ===================== the DM's turn, derived ===================== */
function buildDM(){
  const up=liveM().sort((a,b)=>a.hp-b.hp), fight=myFight(), ap=me().ap;
  const corn=up.filter(cornered);
  const weak=up.filter(m=>!(S.eng||{})[String(m.id)]&&!m.hand&&!cornered(m))[0];
  const handOnly=up.filter(m=>m.hand&&!cornered(m))[0];
  const ch=[];
  corn.forEach(m=>ch.push({ic:'⚖️',t:'Call it on '+m.name,ap:0,kind:'call',mon:m.id,
    d:`[[m:${m.id}|${esc(m.name)}]] has no defence left. That is <b>not</b> the same as being a real bug — somebody has to go on record. <b>Free</b>.`}));
  if(fight){
    ch.push({ic:'🗡️',t:'Fight '+fight.name,ap:1,k:fight.hand?'HAND':'',kind:'strike',mon:fight.id,
      d:`[[m:${fight.id}|${esc(fight.name)}]] is on ${fight.hp}/${fight.max} HP.`+(fight.hand?' Only a live run damages it.':' Press the attack.')});
    if(!fight.hand) ch.push({ic:'🙋',t:'Ask for help',ap:1,kind:'help',mon:fight.id,
      d:'Call a teammate. <b>They decide on their turn</b> whether to come. Asking is not ordering.'});
    ch.push({ic:'🏳️',t:'Flee',ap:1,kind:'flee',mon:fight.id,
      d:'Break off <b>without prejudice</b>. It keeps its HP for someone else. <b>No reward</b> — you just stop paying for it.'});
    ch.push({ic:'🔥',t:'Banish it',ap:1,kind:'banish',mon:fight.id,
      d:'<b>Not worth fixing</b> and you never want to see it again. <b>No reward</b> — housekeeping, not a kill.'});
  } else {
    if(weak) ch.push({ic:'⚔️',t:'Engage '+weak.name,ap:2,kind:'engage',mon:weak.id,
      d:`[[m:${weak.id}|${esc(weak.name)}]] is the weakest thing standing at ${weak.hp}/${weak.max}. Costs <b>2 AP</b> and <b>ends your turn</b>.`});
    if(handOnly&&(!weak||handOnly.id!==weak.id)) ch.push({ic:'⚔️',t:'Engage '+handOnly.name,ap:2,k:'HAND',kind:'engage',mon:handOnly.id,
      d:`[[m:${handOnly.id}|${esc(handOnly.name)}]] can only be hurt by you. 2 AP, ends your turn.`});
    ch.push({ic:'🔦',t:'Scout a room',ap:1,kind:'scout',
      d:'Read any file yourself, then hover a line and hit <b>+</b> to raise what you find.'});
  }
  ch.push({ic:'⚗️',t:'Run something',ap:1,k:'HAND',kind:'run',
    d:'Stop arguing and find out. <b>Nobody else at this table has hands</b> — reading cannot settle a build question.'});
  ch.push({ic:'🎒',t:'Use an item',ap:0,kind:'item',d:'Spend something from the pack. <b>Free</b>.'});

  const bits=[];
  const slain=(S.monsters||[]).filter(m=>m.st==='slain').length;
  const fled=(S.monsters||[]).filter(m=>m.st==='fled').length;
  if(corn.length) bits.push(`<em>${corn.length} cornered</em> — out of defences, waiting on somebody to say out loud that it is a real bug.`);
  bits.push(`<em>${slain} slain</em>, ${fled} put to flight, <em>${up.length} still standing</em>.`);
  if(fight) bits.push(`You are <em>in a fight</em>: [[m:${fight.id}|${esc(fight.name)}]] at ${fight.hp}/${fight.max}`
    + (fight.hand?` — and <em>nobody at this table can help you</em>.`:` — the others may join on their own turns.`));
  else if(weak) bits.push(`[[m:${weak.id}|${esc(weak.name)}]] is the softest target left at ${weak.hp} HP.`);
  bits.push(ap>0?`You have <em>${ap} AP</em>. Spend it how you like; I am not your manager.`
                :`You are <em>out of AP</em>. End the turn and let them move.`);
  return {nar:bits.join(' '), choices:ch,
          focus:[...new Set(up.slice(0,3).map(m=>m.file))]};
}
let DM={nar:'',choices:[],focus:[]};
function renderDM(){
  DM=buildDM(); const ap=me().ap, mine=myTurn();
  dmhead.innerHTML=`<div class="dmc"><div class="h"><div class="av">🕯️</div>
    <div><div class="nm">SnarkGirl</div><div class="tg2">dungeon master</div></div>
    <span style="flex:1"></span>
    <span class="apbar">${'◆'.repeat(ap)}${'◇'.repeat(Math.max(0,me().apmax-ap))} <b>${ap}</b>/${me().apmax} AP</span>
    <span class="tg2" style="color:var(--gold)">ROUND ${S.round}</span></div>
    <div class="nar">${linkify(DM.nar)}</div>
    <div class="fx">👁️ in play:${DM.focus.map(f=>`<b>${shortOf(f)}</b>`).join('')}</div></div>`;
  hotwrap.innerHTML=DM.choices.map((x,i)=>`<button class="opt ${ap<x.ap?'broke':''}" onclick="choose(${i})"
      onmouseenter="optTip(event,${i})" onmousemove="tipMove(event)" onmouseleave="tipOff()">
      <div class="top"><span class="num">${i+1}</span><span class="ic">${x.ic}</span>
      <span class="apc">${x.ap?'◆'.repeat(x.ap):'free'}</span>${x.k?`<span class="k">${x.k}</span>`:''}</div>
      <div class="t">${esc(x.t)}</div></button>`).join('')
    + `<button class="opt end" onclick="act('endturn',{})" onmouseenter="optTip(event,-1)"
        onmousemove="tipMove(event)" onmouseleave="tipOff()">
       <div class="top"><span class="num">${DM.choices.length+1}</span><span class="ic">🏁</span>
       <span class="apc" style="color:#6a5f84">free</span></div><div class="t">End my turn</div></button>`;
  hotwrap.classList.toggle('off',!mine);
  turnp.textContent=mine?'your turn':'party acting'; turnp.className='turnpill '+(mine?'you':'them');
  qi.placeholder=mine?'say something…  @someone  #file:line':'interject — steer her mid-turn…';
  const cb=qi.closest('.chatbox'); if(cb) cb.classList.toggle('steer',!mine);
  const sb=document.getElementById('sendb'); if(sb) sb.textContent=mine?'Say':'Steer';
  document.querySelectorAll('.por').forEach(el=>el.classList.toggle('now', mine ? el.dataset.id==='hand' : el.dataset.id!=='hand'));
  waiting(); applyFocus(!roaming);
}
function optTip(e,i){ const x = i<0
  ? {ic:'🏁',t:'End my turn',ap:0,d:`Hand it to them. You keep your ${me().ap} unspent AP and gain 1 next round.`}
  : DM.choices[i];
  tip.innerHTML=`<div class="th2"><span style="font-size:17px">${x.ic}</span><span class="ti">${esc(x.t)}</span>
    ${x.ap?`<span class="sv2" style="background:#3a2d15;color:#e8b44a">${x.ap} AP</span>`:'<span class="sv2" style="background:#1d3326;color:#7ddb8f">FREE</span>'}</div>
    <div class="wy">${linkify(x.d)}</div>
    <div class="go2">press ${i<0?DM.choices.length+1:i+1}${me().ap<(x.ap||0)?' · not enough AP':''}</div>`;
  tip.classList.add('on'); tipMove(e); }
function choose(i){ const x=DM.choices[i]; if(!x) return;
  if(x.kind==='scout'){ roaming=true; applyFocus(false); T('🔦 Every room open. Hover a line and hit + to raise.'); return; }
  if(x.kind==='item'){ openPack(); return; }
  if(x.kind==='run'){ openRun(); return; }
  if(x.kind==='strike'){ openAttack(x.mon); return; }
  if(x.kind==='call'){ callPanel(x.mon); return; }
  if(x.kind==='help'){ askHelp(x.mon); return; }
  if(x.kind==='banish'){ const n=prompt('Banish — why is this not worth fixing?',''); if(n===null) return;
    act('banish',{monster:x.mon,note:n}); return; }
  act(x.kind,{monster:x.mon}); }
function applyFocus(on){ document.querySelectorAll('.tab').forEach(t=>{
  const f=DM.focus.includes(t.dataset.f); t.classList.toggle('dim',on&&!f); t.classList.toggle('fx',on&&f); }); }
function waiting(){ const w=document.getElementById('waitwrap'); if(!w) return;
  if(myTurn()){ w.innerHTML=''; return; }
  const steps=(S.progress||[]).slice(-5);
  const cu=steps.filter(s=>s.st==='run').slice(-1)[0];
  const who=cu?nameOf(cu.who):{ic:'🕯️',n:'SnarkGirl',col:'#ff6b9d'};
  w.innerHTML=`<div class="waiting"><div class="spin">
    <svg viewBox="0 0 42 42"><circle class="trk" cx="21" cy="21" r="18"/><circle class="arc" cx="21" cy="21" r="18"/></svg>
    <div class="av">${who.ic}</div></div>
    <div class="bd3"><div class="t3" style="color:${who.col}">${cu?esc(cu.t):'The party is moving'}<span class="dots"></span></div>
    ${steps.length?`<div class="steps">${steps.map(s=>`<div class="step ${s.st}"><span class="dot"></span>${esc(s.t)}</div>`).join('')}</div>`:''}
    </div></div>`; }

/* ===================== panels ===================== */
const LINES=[
 {ic:'❓',t:'Couldn’t this cause…',h:'Name the concrete failure.'},
 {ic:'🧩',t:'What happens when…',h:'Push an edge case at it.'},
 {ic:'🔗',t:'This also touches…',h:'Connect it to another room. Only you can.'},
 {ic:'📐',t:'The contract says…',h:'Hold it against its own docs or tests.'},
 {ic:'🙅',t:'Actually, I think it’s fine because…',h:'Argue the DEFENCE. If you are right it flees — free.'}];
function openAttack(id){ const m=mon(id); if(!m) return;
  const col=alive(m)?SEV[m.sev]:'#8a8a8a';
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:${col}1a;border-color:${col}55">👾</div>
    <div style="flex:1;min-width:0"><div class="nm" style="color:${col}">${esc(m.name)}</div>
    <div class="tg3">${esc(m.ttl)}</div></div>
    <div style="text-align:right"><div class="sv2" style="background:${col}22;color:${col};display:inline-block">${stLabel(m)}</div>
     <div style="margin-top:6px;display:flex;gap:6px;align-items:center;justify-content:flex-end">${hpbar(m,70)}<b style="color:${col}">${m.hp}/${m.max}</b></div></div></div>
   <div class="mbody"><b>Why it is here</b><p>${esc(m.why)}</p></div>
   <div class="mev">${esc(m.ev)}</div><div class="mfile">▣ ${esc(m.file)}${m.no?':'+m.no:''}</div>
   <div class="exh"><div class="exhl">The exchange so far</div>${bouts(m,col)||'<div class="bl" style="margin:0">Nothing has been said to it yet.</div>'}</div>
   <div class="exhl" style="margin-top:14px">Your move</div>
   <div class="atklines">${LINES.map((l,i)=>`<button class="atk" onclick="pickLine(${i})"><span>${l.ic}</span><b>${l.t}</b></button>`).join('')}</div>
   <textarea id="atk" class="atkbox" placeholder="…say it in your own words."></textarea>
   <div class="hintline">It answers in the author’s voice and argues honestly. If its defence holds, it <b>flees</b> — and that costs you nothing.</div>
   <div style="display:flex;gap:7px;margin-top:10px">
    <button class="cl" style="margin:0;background:var(--gold);color:#241a06;border:0;font-weight:700" onclick="sendAttack(${id})">Press it · 1 AP</button>
    <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">back off</button></div>`;
  ov.classList.add('on'); setTimeout(()=>document.getElementById('atk').focus(),60); }
function pickLine(i){ const t=document.getElementById('atk'); t.value=LINES[i].t.replace(/…$/,' ');
  document.getElementById('atk').focus(); }
async function sendAttack(id){ const v=document.getElementById('atk').value.trim();
  if(!v){T('Say something to it.');return} closeSheet();
  await act('strike',{monster:id,claim:v}); }
function askAbout(id){ const m=mon(id); qi.value='About '+m.name+' — '; pane('banter'); qi.focus(); }
function askHelp(id){ const m=mon(id);
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#17323a;border-color:var(--cy)">🙋</div>
    <div><div class="nm" style="color:var(--cy)">Call for help</div>
    <div class="tg3">against ${esc(m.name)} · 1 AP · they answer on their own turn</div></div></div>
   <div style="margin-top:14px">${(S.party||[]).filter(p=>p.id!=='hand').map(p=>
     `<button class="pick" onclick="act('help',{monster:${id},to:'${p.id}'});closeSheet()">
      <span class="pi">${p.ic}</span><span class="pb"><b style="color:${p.col}">${p.n}</b><i>${esc(p.blurb)}</i></span>
      <span class="pap">⚡${p.ap}</span></button>`).join('')}</div>
   <button class="cl" onclick="closeSheet()">never mind</button>`;
  ov.classList.add('on'); }
function callPanel(id){ const m=mon(id); const s=signersOf(id);
  const need=[...new Set([m.by,'hand','sg'])];
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#3a1a1a;border-color:#ff6b6b55">⚖️</div>
    <div><div class="nm" style="color:#ff6b6b">Call it on ${esc(m.name)}</div>
    <div class="tg3">it has no defence left — that is not the same as being a real bug</div></div></div>
   <div class="bl" style="margin-top:10px">${esc(m.ttl)}</div>
   <div class="signbox">${need.map(k=>{const p=nameOf(k);
     return `<div class="sg2 ${s[k]?'on':''}"><span class="si">${p.ic}</span>
      <span class="sn" style="color:${p.col}">${p.n}</span>
      <span class="ss">${s[k]?'✅ on record':'— not yet'}</span></div>`;}).join('')}</div>
   <div class="bl" style="font-size:11px;color:var(--dim2);margin-top:9px">
    Signing means: <b style="color:var(--ink)">this is a real bug and it ships broken</b>.
    Anyone can refuse. A monster nobody will sign for stays cornered — and that is a fine place for it to stay.</div>
   <div style="display:flex;gap:7px;margin-top:12px">
    ${s.hand?'':`<button class="cl" style="margin:0;background:#ff6b6b;color:#2a0d0d;border:0;font-weight:700"
      onclick="act('call',{monster:${id}});closeSheet()">✋ I am on record — it is real</button>`}
    <button class="cl" style="margin:0;flex:0 0 120px" onclick="closeSheet()">not yet</button></div>`;
  ov.classList.add('on'); }
function openPack(){ const ks=Object.keys(S.items||{}).filter(k=>S.items[k].kind!=='accessory');
  if(!ks.length){ T('🎒 Nothing usable in the pack.'); pane('bag'); return; }
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#3a2d15;border-color:#5c4820">🎒</div>
    <div><div class="nm" style="color:var(--gold)">The Pack</div>
    <div class="tg3">free action — you are on ${me().ap}/${me().apmax} AP</div></div></div>
   <div style="margin-top:14px">${ks.map(k=>{const it=S.items[k];
     return `<button class="pick" onclick="act('item',{item:'${k}'});closeSheet()">
      <span class="pi">${it.ic||'🎁'}</span><span class="pb"><b>${esc(it.n)}${it.qty>1?' ×'+it.qty:''}</b>
      <i>${esc(it.use||'')}</i></span><span class="pap">free</span></button>`;}).join('')}</div>
   <button class="cl" onclick="closeSheet()">never mind</button>`;
  ov.classList.add('on'); }
const RUNS=[
 {ic:'🏗️',t:'Build it the way prod does',cmd:'npm ci && npm run build',d:'Settles every build-path claim at once.'},
 {ic:'🧪',t:'Run the tests',cmd:'npm test',d:'Find out whether they run, or skip.'},
 {ic:'📦',t:'Ask the package manager',cmd:'npm ls <pkg>',d:'One command. No more arguing about it.'}];
function openRun(){ document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#3a2d15;border-color:#5c4820">⚗️</div>
    <div><div class="nm" style="color:var(--gold)">Run something</div>
    <div class="tg3">in the worktree · 1 AP · nobody else at this table has hands</div></div></div>
   <div class="bl" style="margin-top:10px">Reading can only tell you what the code <i>says</i>.
    You are the only one who can find out what it <b>does</b>.</div>
   <div style="margin-top:13px">${RUNS.map((r,i)=>`<button class="pick" onclick="document.getElementById('runbox').value=${JSON.stringify(r.cmd)}">
     <span class="pi">${r.ic}</span><span class="pb"><b>${r.t}</b><i>${r.d}</i>
     <code class="rcmd">${esc(r.cmd)}</code></span></button>`).join('')}</div>
   <textarea id="runbox" class="atkbox" style="min-height:52px" placeholder="…or type any command to run in the worktree"></textarea>
   <div class="hintline">It runs in the PR worktree, never in your own tree. Output comes back as evidence.</div>
   <div style="display:flex;gap:7px;margin-top:10px">
    <button class="cl" style="margin:0;background:var(--gold);color:#241a06;border:0;font-weight:700"
      onclick="const c=document.getElementById('runbox').value.trim(); if(c){act('run',{cmd:c});closeSheet()}">Run it · 1 AP</button>
    <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">never mind</button></div>`;
  ov.classList.add('on'); }
function sheet(id){ const p=P()[id]; if(!p) return; const mx=20;
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:${p.col}1a;border-color:${p.col}55">${p.ic}</div>
   <div><div class="nm" style="color:${p.col}">${p.n}</div><div class="tg3">${p.tag}</div></div>
   <span style="flex:1"></span><span class="apbar">${'◆'.repeat(p.ap)}${'◇'.repeat(Math.max(0,p.apmax-p.ap))} <b>${p.ap}</b>/${p.apmax}</span></div>
   <div class="sg">${(p.stats||[]).map(s=>`<div><span class="k">${s[0]}</span>
    <span class="bar"><i style="width:${(+s[1]||0)/mx*100}%;background:${p.col}"></i></span>
    <span class="v" style="color:${p.col}">${s[1]}</span></div>`).join('')}</div>
   <div class="bl">${esc(p.blurb)}</div><div class="rl">🎲 ${esc(p.roll||'not yet rolled')}</div>
   <button class="cl" onclick="closeSheet()">close</button>`;
  ov.classList.add('on'); }
function closeSheet(){ ov.classList.remove('on'); }

/* ===================== raise from a line ===================== */
let dragA=null,dragB=null,dragging=false;
function wireDrag(){ code.querySelectorAll('.ln .n').forEach(n=>{
  const i=+n.parentElement.dataset.i;
  n.addEventListener('mousedown',e=>{ if(e.target.classList.contains('plus')) return;
    dragging=true; dragA=dragB=i; paintSel(); e.preventDefault(); });
  n.addEventListener('mouseenter',()=>{ if(dragging){ dragB=i; paintSel(); } }); }); }
document.addEventListener('mouseup',()=>{ if(!dragging) return; dragging=false;
  if(dragA!==null&&dragA!==dragB) compose(Math.min(dragA,dragB),Math.max(dragA,dragB)); });
function paintSel(){ const a=Math.min(dragA,dragB), b=Math.max(dragA,dragB);
  code.querySelectorAll('.ln').forEach(l=>{ const i=+l.dataset.i; l.classList.toggle('selr',i>=a&&i<=b); }); }
function clearSel(){ code.querySelectorAll('.ln').forEach(l=>l.classList.remove('selr')); dragA=dragB=null; }
function compose(a,b){ document.querySelectorAll('.cmp').forEach(c=>c.remove());
  dragA=a; dragB=b; paintSel();
  const F=S.files[cur]; let ln=F.lines[a].n;
  if(ln===''||ln==null){ for(let i=a;i>=0;i--){ if(F.lines[i].n!==''){ ln=F.lines[i].n; break; } } }
  const el=document.createElement('div'); el.className='cmp';
  el.innerHTML=`<div class="hd">👾 raise an issue at <b>${shortOf(cur)}:${ln}</b>
    <span style="color:var(--gold);margin-left:auto">1 AP</span></div>
   <textarea id="cq" placeholder="Couldn't this cause…? Say what you think is wrong here."></textarea>
   <div class="cmhint">SnarkGirl rules on whether anything is actually there — a monster, nothing at all,
    or <i>something else you did not expect</i>. The party sees it and decides for themselves.</div>
   <div class="ft"><button class="pri" onclick="postRaise(${a},${b},'${ln}')">Raise it · 1 AP</button>
   <button onclick="killCmp()">Cancel</button></div>`;
  document.getElementById('T'+b).appendChild(el);
  const t=document.getElementById('cq'); t.focus();
  t.addEventListener('keydown',e=>{ if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)) postRaise(a,b,ln);
                                    if(e.key==='Escape') killCmp(); }); }
function killCmp(){ document.querySelectorAll('.cmp').forEach(c=>c.remove()); clearSel(); }
async function postRaise(a,b,ln){ const v=document.getElementById('cq').value.trim();
  if(!v){T('Say something first.');return}
  const F=S.files[cur], snip=F.lines.slice(a,b+1).map(l=>l.c).join('\n');
  killCmp();
  await act('raise',{file:cur,line:ln,claim:v,snip}); }

/* ===================== chat ===================== */
let mAct=-1;
function mentionsIn(t){ const out=[]; const re=/@([a-z]+)/gi; let m;
  while((m=re.exec(t))){ const k=WHO[m[1].toLowerCase()]; if(k&&!out.includes(k)) out.push(k); }
  return out.length?out:['all']; }
function refUI(){ const v=qi.value,pos=qi.selectionStart,before=v.slice(0,pos);
  const m=/#([A-Za-z0-9._-]*)$/.exec(before), box=document.getElementById('mbox');
  if(!m){ if(!/@([a-z]*)$/i.test(before)) box.classList.remove('on'); return false; }
  const q=m[1].toLowerCase(), opts=(S.rooms||[]).filter(r=>r.short.toLowerCase().includes(q)).slice(0,7);
  if(!opts.length){ box.classList.remove('on'); return true; }
  if(mAct<0||mAct>=opts.length) mAct=0;
  box.innerHTML=opts.map((o,i)=>`<button class="mopt ${i===mAct?'on':''}" onmousedown="event.preventDefault();pickRef('${o.short}')">
    <span>▣</span>${o.short}<span class="mo2">+${o.adds}${o.n?' · '+o.n+' up':''}</span></button>`).join('')
    +'<div class="mhint">↵ or Tab to pick · then type the line number</div>';
  box.classList.add('on'); box.dataset.opts=opts.map(o=>o.short).join(','); box.dataset.mode='ref'; return true; }
function mentionUI(){ if(refUI()) return;
  const v=qi.value,pos=qi.selectionStart,before=v.slice(0,pos);
  const m=/@([a-z]*)$/i.exec(before), box=document.getElementById('mbox');
  if(!m){ box.classList.remove('on'); mAct=-1; return; }
  const q=m[1].toLowerCase();
  const opts=[['all','👥','everyone'],...(S.party||[]).filter(p=>p.id!=='hand').map(p=>[p.id,p.ic,p.n]),['sg','🕯️','SnarkGirl']]
    .filter(o=>o[2].toLowerCase().replace('the ','').startsWith(q)||o[0].startsWith(q));
  if(!opts.length){ box.classList.remove('on'); return; }
  if(mAct<0||mAct>=opts.length) mAct=0;
  box.innerHTML=opts.map((o,i)=>`<button class="mopt ${i===mAct?'on':''}" onmousedown="event.preventDefault();pickMention('${o[0]}')">
    <span>${o[1]}</span>${o[2]}</button>`).join('')+'<div class="mhint">↵ or Tab to pick · ↑↓ to move</div>';
  box.classList.add('on'); box.dataset.opts=opts.map(o=>o[0]).join(','); box.dataset.mode='ment'; }
function pickMention(k){ const v=qi.value,pos=qi.selectionStart;
  const before=v.slice(0,pos).replace(/@([a-z]*)$/i,'@'+k+' ');
  qi.value=before+v.slice(pos); qi.focus(); qi.setSelectionRange(before.length,before.length);
  document.getElementById('mbox').classList.remove('on'); mAct=-1; }
function pickRef(s){ const v=qi.value,pos=qi.selectionStart;
  const before=v.slice(0,pos).replace(/#([A-Za-z0-9._-]*)$/,'#'+s+':');
  qi.value=before+v.slice(pos); qi.focus(); qi.setSelectionRange(before.length,before.length);
  document.getElementById('mbox').classList.remove('on'); mAct=-1; }
function mentionKey(e){ const box=document.getElementById('mbox');
  if(!box.classList.contains('on')) return false;
  const opts=(box.dataset.opts||'').split(',').filter(Boolean);
  if(e.key==='ArrowDown'){ mAct=(mAct+1)%opts.length; mentionUI(); return true; }
  if(e.key==='ArrowUp'){ mAct=(mAct-1+opts.length)%opts.length; mentionUI(); return true; }
  if(e.key==='Tab'||e.key==='Enter'){ box.dataset.mode==='ref'?pickRef(opts[Math.max(0,mAct)]):pickMention(opts[Math.max(0,mAct)]); return true; }
  if(e.key==='Escape'){ box.classList.remove('on'); return true; }
  return false; }
async function send(){ const v=qi.value.trim(); if(!v) return;
  const refs=[]; v.replace(/#([A-Za-z0-9._-]+)(?::(\d+))?/g,(m0,f,n)=>{ const full=fileByShort(f);
    if(full){ const i=n?idxOfLine(full,+n):null;
      refs.push({file:full,line:n?+n:null,
                 snip:i!==null?S.files[full].lines.slice(Math.max(0,i-1),i+4).map(l=>(l.n||'   ')+'  '+l.c).join('\n'):''}); }
    return m0; });
  const to = mentionsIn(v);
  qi.value=''; document.getElementById('mbox').classList.remove('on');
  pane('banter');

  // show it immediately - the server confirming is not the user's problem
  const mine = {who:'hand', text:v, round:S.round, to, pending:true, key:Date.now()};
  PEND.push(mine); dlgR(); scrollBanter();

  // and say who owes an answer
  const who = to.includes('all') ? (S.party||[]).filter(p=>p.id!=='hand').map(p=>p.id).concat('sg')
                                 : to.slice();
  TYPING = new Set(who); typingAt = Date.now(); dlgR();

  const ok = await act(myTurn()?'say':'steer',{text:v,to,refs});
  mine.pending = false;
  mine.failed = !ok;
  if (ok) { PEND = PEND.filter(x => x !== mine); }   // the board now carries it
  else { TYPING.clear(); }
  dlgR(); scrollBanter(); }

/* ===================== combat beats ===================== */
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function playBeat(e){
  const m=mon(e.monster); if(!m) return;
  pane('mon'); sel=m.id; board(); go(m.file,m.id); await sleep(240);
  const kind=e.beat;
  fx.classList.add('on'); fx.innerHTML=`<div class="vig ${kind}"></div>`;
  beep(kind);
  if(e.dmg){ document.querySelector('.app').classList.add('shake');
    setTimeout(()=>document.querySelector('.app').classList.remove('shake'),400); }
  await sleep(200);
  const col = kind==='kill'?'#ff6b6b' : kind==='flee'?'#9b90b4' : '#e8b44a';
  const word = kind==='kill'?'SLAIN' : kind==='flee'?'FLED' : 'HIT';
  const who=nameOf(e.who);
  const sub = kind==='kill' ? `${who.ic} ${who.n} lands the killing blow · ${Object.keys(signersOf(m.id)).length} signed`
            : kind==='flee' ? 'It was never there. No kill, <b style="color:#7ddb8f">no loss</b> — the room is just empty now.'
            : `${who.ic} ${who.n} draws blood`;
  fx.innerHTML+=`<div class="beat"><div class="mname" style="color:${col}">${esc(m.name)}</div>
    <div class="sub2">${sub}</div><div class="stamp" style="color:${col}">${word}</div></div>`;
  const loot = e.loot && (S.items||{})[e.loot];
  if(kind==='kill' && loot){
    fx.innerHTML+=`<div class="lootcard"><div class="li">${loot.ic||'🎁'}</div><div>
      <div class="lt">loot dropped</div><div class="ln2">${esc(loot.n)}</div>
      <div class="lu">${esc(loot.use||'')}</div></div></div>`;
    setTimeout(()=>{ beep('loot'); const t=document.querySelector('.rt[data-p="bag"]');
      if(t){ t.classList.add('pop'); setTimeout(()=>t.classList.remove('pop'),600); } },1500); }
  await sleep(kind==='kill'&&loot?3200:2200);
  fx.classList.remove('on'); fx.innerHTML=''; renderAll(); }

/* ===================== render ===================== */
function renderAll(){
  if(!S) return;
  hp.textContent=`#${S.pr.number} ${S.pr.title} · @${S.pr.author} · +${S.pr.adds}/-${S.pr.dels}`;
  const wt=document.getElementById('wt'); if(wt&&S.pr.sha) wt.textContent='worktree @'+S.pr.sha;
  rail(); rooms(); if(!cur&&S.rooms&&S.rooms.length) cur=S.rooms[0].f;
  if(cur) go(cur); board(); renderBag(); dlgR(); renderDM();
  // new log lines and combat beats arriving from the table
  const L=S.log||[];
  if(L.length>lastLog){
    const fresh=L.slice(lastLog); lastLog=L.length;
    fresh.forEach(e=>{ if(e.who && e.who!=='hand') TYPING.delete(e.who); });
    if(fresh.some(e=>e.who!=='hand')) beep('banter');
    const b=fresh.find(e=>e.beat); if(b) playBeat(b); }
  if(lastTurn==='party'&&S.turn==='hand') beep('turn');
  lastTurn=S.turn; }
function rail(){ rail_el.innerHTML=(S.party||[]).map((p,i)=>{
  const n=(S.monsters||[]).filter(m=>m.by===p.id&&alive(m)).length;
  return (i===3?'<div class="railsep"></div>':'')+
   `<div class="por" data-id="${p.id}" style="background:${p.col}1a" onclick="sheet('${p.id}')" title="${p.n}">
    ${p.ic}${n?`<span class="cnt">${n}</span>`:''}
    <span class="apd" style="color:${p.col}">${'◆'.repeat(p.ap)}${'◇'.repeat(Math.max(0,p.apmax-p.ap))}</span>
    <span class="n" style="color:${p.col}">${p.n}</span></div>`; }).join(''); }

let TT; function T(m){ to.textContent=m; to.classList.add('on');
  clearTimeout(TT); TT=setTimeout(()=>to.classList.remove('on'),2800); }

document.addEventListener('keydown',e=>{
  if(/^(INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
  if(e.key==='Escape') closeSheet();
  if(!myTurn()) return;
  const n=+e.key; if(n>=1&&n<=DM.choices.length+1){ n===DM.choices.length+1?act('endturn',{}):choose(n-1); } });

(function(){ let dy=0,h0=0,on=false;
  const BH=k=>document.documentElement.style.setProperty('--bh',k+'px');
  const sv=+(localStorage.getItem('delve_bh')||0); if(sv) BH(sv);
  grab.addEventListener('mousedown',e=>{ on=true; dy=e.clientY;
    h0=document.querySelector('.bot').getBoundingClientRect().height;
    document.body.style.userSelect='none'; e.preventDefault(); });
  document.addEventListener('mousemove',e=>{ if(!on) return;
    BH(Math.max(300,Math.min(innerHeight-200,h0+(dy-e.clientY)))); });
  document.addEventListener('mouseup',()=>{ if(!on) return; on=false; document.body.style.userSelect='';
    localStorage.setItem('delve_bh',Math.round(document.querySelector('.bot').getBoundingClientRect().height)); });
  grab.addEventListener('dblclick',()=>{ BH(360); localStorage.removeItem('delve_bh'); }); })();

document.addEventListener('pointerdown',()=>{ const c=ac(); if(c&&c.state==='suspended') c.resume(); },{once:true});
setInterval(()=>{ if(TYPING.size && Date.now()-typingAt > 180000){ TYPING.clear(); dlgR(); } }, 5000);
pullState().then(events);
