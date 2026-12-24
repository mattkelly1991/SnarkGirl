/* The Delve — the board, rendered.
 *
 * This file owns NO game state. `S` is whatever the server last said. Actions
 * are posted as intent; the server decides whether they are legal and returns
 * the new board. A long poll on /events means a change is on screen the moment
 * it happens. localStorage holds preferences only — sound, drawer height.
 */
const SEV = {high:'#ff6b6b', med:'#e8b44a', low:'#5ad8e0'};
const SEVL = {high:'CRITICAL', med:'MAJOR', low:'MINOR'};
const esc = s => String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
                                   .replace(/"/g,'&quot;').replace(/'/g,'&#39;');
// a value inside an inline handler. File names come from whoever opened the PR.
const jsq = v => esc(JSON.stringify(v));

let S = null;                 // the board, straight from the server
let cur = null, sel = null, pins = [], pi = -1;
let lastSeen = -1, lastLog = null, lastTurn = null;
let PEND = [];                // your messages, shown before the server confirms
let down = false;             // did the last poll fail
let shown = null;             // which file's code is on screen
let OPEN = new Set();         // findings the reader has expanded
let BEATS = [], playing = false;   // fights waiting to be shown
let lastNews = 0;             // when the table last said something

const P   = () => Object.fromEntries((S.party||[]).map(p => [p.id, p]));
const me  = () => (S.party||[]).find(p => p.id === 'hand') || {ap:0, apmax:5};
const mon = id => (S.monsters||[]).find(m => String(m.id) === String(id));
const alive = m => m && (m.st === 'lurking' || m.st === 'wounded');
const verdictOf = m => (S.verdicts||{})[String(m.id)];
const liveM = () => (S.monsters||[]).filter(m => alive(m) && (verdictOf(m)||{}).v !== 'banished');
const cornered = m => m && m.hp <= 0 && alive(m);
const heldBy = m => { const w=(S.eng||{})[String(m.id)]; return alive(m) && w && w!=='hand' ? w : null; };   // the teammate it has hold of
const auto = () => !!(S && S.auto && S.status === 'open');
const myTurn = () => S && S.turn === 'hand' && S.status === 'open' && !S.auto;
const isDown = p => !!p && (!!p.home || p.hp !== undefined && p.hp <= 0);
const crewOf = () => (S.party||[]).filter(p => p.id !== 'hand' && !p.home);
const lastStand = () => isDown(me()) || (crewOf().length > 0 && crewOf().every(isDown));
const hearts = p => p.hp===undefined ? '' : `<span class="hearts ${p.hp<=p.hpmax/3?'low':''}" title="${p.hp} of ${p.hpmax} HP">♥ <b>${p.hp}</b>/${p.hpmax}</span>`;
const boutsOf = id => (S.bouts||{})[String(id)] || [];
const signersOf = id => (S.sign||{})[String(id)] || {};

/* ===================== transport ===================== */
async function pullState() {
  const r = await fetch('state', {cache:'no-store'});
  S = await r.json();
  lastSeen = S.version;
  netOk();
  renderAll();
}
function take(b) {              // never let a slow response rewind the board
  if (!b || b.version < lastSeen) return;
  S = b; lastSeen = b.version; renderAll();
}
async function events() {
  for (;;) {
    try {
      const r = await fetch('events?since=' + lastSeen, {cache:'no-store'});
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const b = await r.json();
      if (down) { down = false; await pullState(); continue; }   // may be a different board now
      if (!b.idle) take(b);
      else { S.listening = b.listening; S.quiet = b.quiet; S.call = b.call; S.typing = b.typing; presence(); dlgR(); renderDM(); }
    } catch (e) {
      down = true;
      netBad('Lost the table server. Nothing you do is reaching her.');
      await new Promise(r => setTimeout(r, 2000));
    }
  }
}
async function act(kind, payload) {
  const body = Object.assign({kind}, payload || {});
  try {
    const r = await fetch('act', {method:'POST', headers:{'Content-Type':'application/json'},
                                   body: JSON.stringify(body)});
    const j = await r.json();
    if (!j.board) throw new Error(j.error || 'HTTP ' + r.status);
    take(j.board);
    if (j.refused) { refuse(j.refused); return false; }
    netOk();
    return true;
  } catch (e) { netBad('Send failed (' + e.message + '). Your ' + kind + ' did not reach her.'); return false; }
}
/* She only listens between moves. Off the line for a bit is thinking; for five
   minutes, or never on it at all, is gone. The poll refreshes this every 25s. */
let quietSince = 0;
function presence() {
  if (down || !S) return;
  const quiet = S.status === 'open' && myTurn() && !S.listening;
  if (!quiet) quietSince = 0; else if (!quietSince) quietSince = Date.now();
  const off = quiet && Date.now() - quietSince > 30000, away = off && S.quiet > 300 && !(S.call&&(S.call.on||S.call.auto));
  if (S.stage === 'tavern') return;
  live(away ? 'off' : off && S.status === 'open' ? 'busy' : '',
    S.status !== 'open' ? 'This delve is finished' : away ? 'SnarkGirl is away' : off ? 'SnarkGirl is thinking' : 'Table live',
    away ? `Tell her: "resume the delve for #${S.pr.number}"` : `Worktree at ${S.pr.sha}`); }
/* One dot in the corner. It only speaks up by itself when something is wrong. */
function live(cls, what, more){ conn.className = 'live ' + cls; const t = [what, more].filter(Boolean).join(String.fromCharCode(10));
  if (connt.textContent !== t) connt.textContent = t; }
function netOk() {
  presence();
  const n = document.getElementById('net'); n.className = 'netbar'; n.innerHTML = ''; }
function netBad(msg) { const n = document.getElementById('net'); if (n) {
    n.className = 'netbar bad'; n.innerHTML = '⛔ <b>' + esc(msg) + '</b>'; }
  live('off', 'The table server is down'); }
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
const ALIAS = {sg:'sg',snarkgirl:'sg',dm:'sg',all:'all',everyone:'all'};
const whoIs = w => ALIAS[w] || ((S.party||[]).some(p=>p.id===w&&w!=='hand') ? w : null);
const nameOf = k => k==='sg' ? {ic:'🕯️',n:'SnarkGirl',col:'#ff6b9d'}
                  : k==='all' ? {ic:'👥',n:'everyone',col:'#9b90b4'} : k==='any' ? {ic:'👥',n:'A teammate',col:'#9b90b4'} : (P()[k]||{ic:'?',n:k,col:'#888'});
const shortOf = f => f.split('/').pop();
const fileByShort = s => { const r=(S.rooms||[]).find(x=>x.short.toLowerCase()===s.toLowerCase()); return r?r.f:null; };
function idxOfLine(file,n){ const F=(S.files||{})[file]; if(!F) return null;
  for(let i=0;i<F.lines.length;i++) if(String(F.lines[i].n)===String(n)) return i; return null; }
function chipMentions(t){ return esc(t).replace(/@([a-z]+)/gi,(m,w)=>{ const k=whoIs(w.toLowerCase());
  if(!k) return m; const p=nameOf(k);
  return `<span class="ment" style="background:${p.col}22;color:${p.col}">@${p.n}</span>`; }); }
const ticks = html => html.replace(/`([^`\n]+)`/g, '<code>$1</code>');
const links = html => html.replace(/https:\/\/[^\s<]+[^\s<.,;:!?)]/g, u => `<a href="${u}" target="_blank" rel="noopener">${u}</a>`);
function chipRefs(html){ return html.replace(/#([A-Za-z0-9._-]+)(?::(\d+))?/g,(m,f,n)=>{
  const full=fileByShort(f); if(!full) return m;
  return `<span class="fref" onclick="gotoRef(${jsq(full)},${n||'null'})">#${f}${n?':'+n:''}</span>`; }); }
function linkify(t){ return chipRefs(String(t).replace(/\[\[(m|p|file):([^|\]]+)\|([^\]]+)\]\]/g,(x,k,id,lbl)=>{
  let col='#5ad8e0';
  if(k==='m'){ const m=mon(id); col = m ? (alive(m)?SEV[m.sev]:'#8a8a8a') : '#888'; }
  if(k==='p') col=(P()[id]||{}).col||'#888';
  return `<span class="ref r-${k}" style="color:${col}" data-k="${k}" data-id="${esc(id)}"
    onmouseenter="tipOn(event)" onmousemove="tipMove(event)" onmouseleave="tipOff()"
    onclick="refGo('${k}',${jsq(id)})">${lbl}</span>`; })); }
function gotoRef(file,n){ go(file); if(n!=null){ const i=idxOfLine(file,n);
  if(i!==null) setTimeout(()=>flash(i),120); else T('Line '+n+' is not in this diff.'); } }
function refGo(k,id){ tipOff();
  if(k==='m'){ const m=mon(id); if(!m) return; sel=m.id; board(); go(m.file,m.id);
    setTimeout(()=>{const c=document.querySelector('#board .fc.sel'); if(c)c.scrollIntoView({block:'center'});},60); }
  else if(k==='p') sheet(id); else go(id); }
const hpbar = (m,w) => `<span class="hpb" style="width:${w||70}px"><i style="width:${m.max?Math.round(m.hp/m.max*100):0}%;background:${alive(m)?SEV[m.sev]:'#666'}"></i></span>`;
const spectre = m => m.st==='fled' && (m.caught||{}).paid!==undefined;
const caughtBy = m => !m.caught ? '' : spectre(m) ? `👻 was never real` : `🗡️ attacked ${nameOf(m.caught.who).n}`;
const stLabel = m => m.st==='slain'?'SLAIN' : m.st==='fled'?(spectre(m)?'SPECTRE':'FLED') : cornered(m)?'CORNERED' : (SEVL[m.sev]||'');

function tipOn(e){ const el=e.currentTarget, k=el.dataset.k, id=el.dataset.id; let h='';
  if(k==='m'){ const m=mon(id); if(!m) return; const p=P()[m.by]||nameOf(m.by);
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
       <div class="mt"><span>⚡ ${p.ap}/${p.apmax}</span><span>· ${hearts(p)}</span><span>· ${n} standing</span></div>
       <div class="go2">click for their sheet</div>`; }
  else { const r=(S.rooms||[]).find(x=>x.f===id); if(!r) return;
    h=`<div class="th2"><span class="ti">▣ ${esc(r.short)}</span></div>
       <div class="wy">+${r.adds} / -${r.dels}${r.n?` · ${r.n} monster${r.n===1?'':'s'} here`:' · clear'}</div>
       <div class="go2">click to open</div>`; }
  tip.innerHTML=h; tip.classList.add('on'); tipMove(e); }
function tipMove(e){ const w=tip.offsetWidth, hh=tip.offsetHeight;
  let x=e.clientX+16, y=e.clientY+16;
  if(x+w>innerWidth-10) x=e.clientX-w-16; if(y+hh>innerHeight-10) y=e.clientY-hh-16;
  tip.style.left=Math.max(8,x)+'px'; tip.style.top=Math.max(8,y)+'px'; }
function tipOff(){ tip.classList.remove('on'); }

/* ===================== rooms & code ===================== */
const sinceIn = f => ((S.visit||{}).changed||[]).includes(f);
function rooms(){
  if((!cur || !(S.files||{})[cur] && !(S.monsters||[]).some(m=>m.file===cur)) && (S.rooms||[]).length) cur=S.rooms[0].f;
  tabs.innerHTML=(S.rooms||[]).map(r=>`<div class="tab ${r.f===cur?'on':''} ${sinceIn(r.f)?'moved':''}" data-f="${esc(r.f)}" onclick="go(${jsq(r.f)})">${esc(r.short)}${r.n?`<span class="b">${r.n}</span>`:''}</div>`).join('');
}
/* Rebuilding the code on every board update would throw away a half-written
   issue and the reader's place, so an update only redraws the findings. */
function go(f,fid){ if(!f) return; cur=f;
  document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('on',t.dataset.f===f));
  const F=(S.files||{})[f], R=(S.rooms||[]).find(r=>r.f===f)||{adds:0,dels:0,n:0};
  vp.textContent=vp.title=f; vs.textContent=F?`+${R.adds} / -${R.dels}  ·  ${R.n} monster${R.n===1?'':'s'}${sinceIn(f)?'  ·  changed since last time':''}`:'not part of this diff';
  if(shown!==f){ shown=f; pi=-1; dragA=dragB=null;
    code.innerHTML='<div id="Ttop"></div>'+(F?F.lines.map((L,i)=>`<div class="lw"><div class="ln ${L.t} ${L.since?'since':''}" ${L.since?'title="New since your last review"':''} id="L${i}" data-i="${i}">
    <span class="g"></span><span class="n"><span class="plus" onclick="event.stopPropagation();compose(${i},${i})" title="raise an issue on this line">+</span>${L.n}</span>
    <span class="c">${esc(L.c)||' '}</span></div><div class="th" id="T${i}"></div></div>`).join('')
    :'<div style="padding:30px;color:#6a5f84">This PR did not touch this file. The finding above is about what the change does to it.</div>');
    code.scrollTop=0; wireDrag(); }
  pins=(S.monsters||[]).filter(x=>x.file===f&&x.line!=null).map(x=>x.line).sort((a,b)=>a-b);
  anno();
  if(fid!==undefined){ const m=mon(fid); if(!m) return; OPEN.add(m.id); anno();
    if(m.line!=null) flash(m.line);
    const n=code.querySelector(`.fnote[data-m="${m.id}"]`); if(n) n.scrollIntoView({block:'center',behavior:'smooth'}); } }
function flash(i){ const el=document.getElementById('L'+i); if(!el) return;
  el.scrollIntoView({block:'center',behavior:'smooth'});
  el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); }
function jumpPin(d){ if(!pins.length){T('Nothing in this room.');return}
  pi=(pi+d+pins.length)%pins.length; flash(pins[pi]); }

const ring = ic => `<span class="ring"><svg viewBox="0 0 42 42" aria-hidden="true"><circle class="trk" cx="21" cy="21" r="18"/><circle class="arc" cx="21" cy="21" r="18"/></svg><span>${ic}</span></span>`;
const secs = at => { const s=Math.max(0,Math.floor(Date.now()/1000-at)); return Math.floor(s/60)+':'+String(s%60).padStart(2,'0'); };
const clock = at => `<time class="clk" data-at="${+at}">${secs(at)}</time>`;
const sgDoing = () => { const x=(S.progress||[]).filter(p=>p.who==='sg').pop(); return x&&x.st==='run'?x.t:''; };
/* ---- chests: old review comments nobody resolved */
const CH = {treasure:['🎁','already fixed','#e8b44a'],spectre:['👻','never true','#b9a6ff'],mimic:['🧰','still applies','#ff8f8f'],
            moot:['✅','not a problem now','#7ddb8f'],empty:['✅','not a problem now','#7ddb8f'],scroll:['📜','yours to decide','#5ad8e0']};
const chmd = t => ticks(esc(t)).replace(/\*\*(.+?)\*\*/g,'<b>$1</b>');
const inside = c => c.is==='spectre' ? `false positive, ${c.who} was wrong` : CH[c.is][1];
/* who tends to be right: only what has been opened counts */
const tally3 = () => { const by={}; (S.chests||[]).filter(c=>c.state==='open'&&['spectre','treasure','mimic'].includes(c.is)).forEach(c=>{ const x=by[c.who]=by[c.who]||[0,0]; x[c.is==='spectre'?1:0]++; });
  return Object.entries(by).map(([w,[r,n]])=>`<b>${esc(w)}</b> ${[r&&r+' right',n&&n+' wrong'].filter(Boolean).join(', ')}`).join(' · '); };
const chests = () => (S.chests||[]).filter(c=>c.state!=='gone' && c.is!=='mimic');          // a mimic is on the board as a monster
const canResolve = c => c.state==='open' && !c.resolved && (['treasure','spectre','moot','empty'].includes(c.is) || c.is==='scroll'&&c.choice==='drop');
function chestCard(c){ const k=c.state==='open'?CH[c.is]:null, first=c.said[0], name=w=>esc(nameOf(w).n);
  const state = k ? (c.is==='scroll'&&c.choice ? (c.choice==='keep'?'you still want it':'you let it go') : esc(inside(c)))
    : c.state==='claimed' ? `${name(c.opener)} has an answer, and somebody else is checking it blind` : c.sent ? `${name(c.sent)} will open it` : 'sealed';
  return `<div class="r1"><div class="av" style="background:#2c2412">${k?k[0]:'🧰'}</div>
     <div class="ttl"><span class="mn" style="color:${k?k[2]:'#e8b44a'}">${esc(c.who)}</span> ${c.ours?'asked for this':'left this '+esc(c.when)} <span class="chst">${state}${c.said_fixed&&c.state!=='open'?', and they marked it resolved':''}${c.resolved?' · ✅ resolved on GitHub':''}</span>
      <div class="chq">${chmd(first.text.length>420?first.text.slice(0,420)+'…':first.text)}</div>
      ${c.said.slice(1).map(x=>`<div class="chq"><b>${esc(x.who)}</b> ${chmd(x.text.slice(0,300))}</div>`).join('')}
      ${c.proof&&k?`<div class="why">${k?k[0]:'🗝️'} ${esc(c.proof)}${c.seconded?` <i>${name(c.second)}: ${esc(c.seconded)}</i>`:''}</div>`:''}
      ${(c.tried||[]).map(t=>`<div class="why" style="opacity:.75">🔒 ${t.no?`${name(t.who)} said ${esc(t.is)}, ${name(t.no)} said ${esc(t.said||'no')}`:name(t.who)+' could not tell'}: ${esc(t.why)}</div>`).join('')}
      <div class="btns">${c.state==='sealed'&&!c.sent?actBtn('🗝️ send someone',1,`sendTo(${c.id})`,'go'):''}
       ${c.state==='open'&&c.is==='scroll'&&!c.choice?actBtn('📜 still want it',0,`act('scroll',{chest:${c.id},pick:'keep'})`)+actBtn('let it go',0,`act('scroll',{chest:${c.id},pick:'drop'})`):''}
       <a href="${esc(c.url)}" target="_blank" rel="noopener">on GitHub</a></div></div></div>`; }
function sendTo(id){ const c=S.chests.find(x=>x.id===id);
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#2c2412;border-color:#5c4820">🗝️</div>
    <div><div class="nm" style="color:var(--gold)">Who opens it?</div>
    <div class="tg3">${esc(c.who)} on ${esc(c.file.split('/').pop())} · 1 AP · they check it on their turn</div></div></div>
   <div class="hintline" style="margin-top:10px">Already fixed, it is treasure. Never true, a spectre. If it still applies it is a mimic, and it bites.</div>
   <div style="margin-top:10px">${crewOf().filter(p=>!isDown(p)).map(p=>
     `<button class="pick" onclick="closeSheet();act('unlock',{chest:${id},to:'${p.id}'})"><span class="pi">${p.ic}</span>
      <span class="pb"><b style="color:${p.col}">${p.n}</b><i>${esc(p.blurb)}</i></span><span class="pap">⚡${p.ap} ${hearts(p)}</span></button>`).join('')}</div>
   <button class="cl" onclick="closeSheet()">never mind</button>`;
  ov.classList.add('on'); }
function openResolve(){ const L=(S.chests||[]).filter(canResolve), picks=openResolve.p=new Set();
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#1d3326;border-color:#2d4a3a">✅</div>
    <div><div class="nm" style="color:var(--gr)">Old comments that are settled</div><div class="tg3">tick the ones to resolve on GitHub, as you</div></div></div>
   <div style="margin-top:12px;max-height:50vh;overflow-y:auto">${L.map(c=>`<label class="fr"><input type="checkbox" onchange="this.checked?openResolve.p.add(${c.id}):openResolve.p.delete(${c.id});rgo.disabled=!openResolve.p.size;rgo.textContent='Resolve '+(openResolve.p.size||'')+' on GitHub'">
     <span>${CH[c.is][0]} <b>${esc(c.who)}</b> on ${esc(c.file.split('/').pop())}${c.no?':'+c.no:''}, ${c.is==='scroll'?'you let it go':esc(inside(c))}. <a href="${esc(c.url)}" target="_blank" rel="noopener">open it</a>
      <span class="chq">${esc(c.said[0].text.slice(0,200))}</span>${c.proof?`<span class="chq">${esc(c.proof)}</span>`:''}</span></label>`).join('')||'<div class="bl">Nothing left to resolve.</div>'}</div>
   <div class="netbar" id="rerr"></div>
   <div style="display:flex;gap:7px;margin-top:12px"><button class="cl" id="rgo" style="margin:0" disabled onclick="resolveThem()">Resolve on GitHub</button>
    <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">not now</button></div>`;
  ov.classList.add('on'); }
async function resolveThem(){ rgo.disabled=true; rgo.textContent='Resolving…';
  const x=await send1('resolve',{chests:[...openResolve.p]}); if(x.board) take(x.board);
  const bad=x.refused?[x.refused]:x.wrong||[]; if(!bad.length){ closeSheet(); T('✅ Resolved.'); return; }
  openResolve(); rerr.className='netbar bad'; rerr.textContent='🚫 '+bad.join(' '); }
function anno(){
  code.querySelectorAll('.fnote,.judging').forEach(n=>n.remove());
  (S.open||[]).filter(o=>o.kind==='raise'&&o.file===cur).forEach(o=>{
    const host=document.getElementById('T'+o.idx)||document.getElementById('Ttop'); if(!host) return;
    const d=document.createElement('div'); d.className='judging'; d.setAttribute('role','status');
    d.innerHTML=`${ring('🕯️')}<div><b>${esc(sgDoing()||'SnarkGirl is looking at this')}</b> ${clock(o.at)}
      <div class="jq">“${esc(o.text)}”</div></div>`;
    host.appendChild(d); });
  code.querySelectorAll('.ln .g').forEach(g=>{ g.textContent=''; g.style.background=''; });
  chests().filter(c=>c.file===cur).forEach(c=>{
    const host=document.getElementById(c.line!=null?'T'+c.line:'Ttop'); if(!host) return;
    const d=document.createElement('div'); d.className='fnote chest open '+(c.state==='open'&&c.is!=='scroll'?'fled':''); d.innerHTML=chestCard(c); host.appendChild(d);
    const ln=document.getElementById('L'+c.line); if(ln){ const g=ln.querySelector('.g'); g.textContent=c.state==='open'?CH[c.is][0]:'🧰'; g.style.background='#e8b44a22'; } });
  (S.monsters||[]).filter(m=>m.file===cur).forEach(m=>{
    // no line in the diff: it goes on top of the room rather than nowhere
    const host=document.getElementById(m.line!=null?'T'+m.line:'Ttop'); if(!host) return;
    const p=P()[m.by]||nameOf(m.by), col=alive(m)?SEV[m.sev]:'#8a8a8a', vd=verdictOf(m);
    const d=document.createElement('div');
    d.className='fnote '+m.st+' '+(vd?vd.v+' ':'')+(OPEN.has(m.id)?'open':'');
    d.dataset.m=m.id; d.style.borderLeftColor=col;
    d.onclick=e=>{ if(e.target.closest('button')) return;
      d.classList.toggle('open') ? OPEN.add(m.id) : OPEN.delete(m.id); };
    const sg=signersOf(m.id);
    d.innerHTML=`<div class="r1"><div class="av" style="background:${p.col}1a">${p.ic}</div>
      <div class="ttl"><span class="mn" style="color:${col}">${esc(m.name)}</span> — ${esc(m.ttl)}</div>
      ${vd?`<div class="vch ${vd.v==='banished'?'s':'d'}">${vd.v==='banished'?'BANISHED':'SET ASIDE'}</div>`:''}
      <div class="sv" style="background:${col}22;color:${col}">${stLabel(m)}</div></div>
      <div class="meta">${hpbar(m)}<span>${m.hp}/${m.max} HP</span>
       <span style="color:${p.col}">· drawn by ${p.n}</span>
       ${m.line==null?'<span>· no line in this diff</span>':''}
       ${m.chest!=null?`<span style="color:#e8b44a">· 🧰 ${esc(((S.chests||[]).find(c=>c.id===m.chest)||{}).who||'somebody')} said so first</span>`:''}
       ${heldBy(m)?`<span style="color:#ff6b6b">· ⚔️ fighting ${nameOf(heldBy(m)).n}</span>`:''}
       ${m.hand?'<span style="color:#ff9f45">· ✋ only a live run damages it</span>':''}
       ${m.st==='slain'?`<span style="color:#7ddb8f">· 💀 ${Object.keys(sg).length} signed</span>`:''}
       ${m.caught?`<span style="color:${spectre(m)?'#b9a6ff':'#ff7d92'}">· ${caughtBy(m)}</span>`:''}
       ${m.st==='fled'&&!spectre(m)?'<span style="color:#9b90b4">· 🌫️ no kill, no reward</span>':''}
       <span style="opacity:.6">· click to expand</span></div>
      <div class="body"><div class="why">${esc(m.why)}</div><div class="ev">${esc(m.ev)}</div>
      ${m.cleared?`<div class="why">🌫️ ${esc(m.cleared)}</div>`:''}
      ${m.later?`<div class="why amd">⏭️ ${m.later.v==='fixed'?`Fixed later, in #${m.later.pr}`:'Still there at the top of the stack'}: ${esc(m.later.why)}</div>`:''}${amended(m)}${voice(m)}${tests(m)}${takes(m)}${bouts(m,col)}
      <div class="btns">${btns(m)}</div></div>`;
    host.appendChild(d);
    const ln=document.getElementById('L'+m.line);
    if(ln){ const g=ln.querySelector('.g');
      g.textContent = alive(m) ? (cornered(m)?'⚖️':'👾') : (m.st==='slain'?'💀':'🌫️');
      g.style.background=col+'22'; } }); }
function bouts(m,col){ const h=boutsOf(m.id); if(!h.length) return '';
  return `<div class="bouts inl">`+h.map(b=>{
    const who = b.by==='hand' ? {ic:'✋',n:'You',col:'#ff9f45'} : nameOf(b.by);
    if(b.withdrawn) return `<div class="bt party" style="opacity:.65"><b style="color:${who.col}">${who.ic} ${who.n}</b> <s>${esc(b.claim)}</s><br>↩️ Withdrawn: ${esc(b.withdrawn)}</div>`;
    return `<div class="bt ${b.by==='hand'?'you':'party'}" ${b.claim?'':'hidden'}><b style="color:${who.col}">${who.ic} ${who.n}</b> ${esc(b.claim)}</div>
     ${b.defence===''?'':b.defence?`<div class="bt mon" style="border-color:${col}55"><b style="color:${col}">👾 ${esc(m.name)}</b> ${esc(b.defence)}
       <span class="res ${b.dmg>0?'hit':'miss'}">${b.dmg>0?'−'+b.dmg+' HP':'held'}</span>${b.bite?`<span class="res bit" title="What this exchange cost ${b.by==='hand'?'you':who.n}">hit back −${b.bite} ♥</span>`:''}</div>`
      :b.draft?`<div class="bt mon" style="border-color:${col}55"><b style="color:${col}">👾 ${esc(m.name)}</b> ${esc(b.draft)} <span class="res miss">SnarkGirl is weighing it</span></div>`
      :`<div class="bt pend2">👾 composing an answer…</div>`}`; }).join('')+`</div>`; }
/* Every button that spends a turn is built here, so "not now" looks the same
   everywhere: greyed out, with the reason on hover. The server still decides. */
function actBtn(label, cost, js, cls){
  const why = S.status!=='open' ? 'This delve is finished.'
            : auto() ? 'SnarkGirl is playing your turns. Turn Auto off to take over.'
            : !myTurn() ? 'The party is acting. Your turn is next.'
            : lastStand()&&cost ? 'This is the last stand. Call it, banish it, heal somebody, or finish.'
            : me().ap<cost ? `Costs ${cost} AP and you have ${me().ap}.` : '';
  return `<button class="${cls||''}" ${why?`disabled title="${why}"`:''} onclick="event.stopPropagation();${js}">${label}
    <i>${cost?cost+' AP':'free'}</i></button>`; }
function btns(m){
  const ask=`<button onclick="event.stopPropagation();askAbout(${m.id})">💬 ask</button>`;
  if((verdictOf(m)||{}).v==='banished') return '';
  if(!alive(m)) return ask;
  const out=[];
  if(cornered(m)) out.push(signersOf(m.id).hand ? `<span class="onrec">${signersOf(m.id).hand==='auto'?'🤖 signed for you on auto':'✋ you are on record'}</span>`
                                                : actBtn('⚖️ call it: is this really a bug?',0,`callPanel(${m.id})`,'callb'));
  if(m.hand&&!cornered(m)) out.push(actBtn('⚗️ run something at it',1,'openRun()','go'));
  if(!lastStand()){
    out.push(actBtn('🪙 add my 2 cents',1,`openWeigh(${m.id})`,cornered(m)||m.hand?'':'go'));
    if(!testOn(m)) out.push(actBtn((m.wants||[]).length?`🧪 test it, like ${m.wants.map(w=>nameOf(w).n).join(' and ')} said`:'🧪 test it, ends your turn',1,`openTest(${m.id})`,(m.wants||[]).length?'go':''));
    if(!lookOn(m)) out.push(actBtn('📖 look it up',1,`openLook(${m.id})`)); }
  out.push(actBtn('🔥 banish',0,`banish(${m.id})`));
  return out.join('')+ask; }
const amended = m => (m.amended||[]).map(a=>{ const was=[a.was.ttl,a.was.why,a.was.cleared].filter(Boolean).join(' ');
  return `<div class="why amd">${Object.keys(a.was).length?'✏️ Reworded':'✔️ Stands as written'}: ${esc(a.because)}${was?`<br><s>${esc(was)}</s>`:''}</div>`; }).join('');
const testOn = m => (S.open||[]).find(o=>o.kind==='test'&&String(o.monster)===String(m.id));
const TV2 = {real:['It happened','#ff8f8f'],false:['It did not happen','#7ddb8f'],unclear:['Not settled','#e8b44a']};
const lookOn = m => (S.open||[]).find(o=>o.kind==='lookup'&&String(o.monster)===String(m.id));
const LV2 = {backs:['The docs back it up','#8fc7ff'],against:['The docs say otherwise','#ff8f8f'],silent:['The docs do not say','#e8b44a']};
const srcLink = u => !u ? '' : /^https?:\/\/[^\s<>]+$/.test(u) ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">${esc(u.replace(/^https?:\/\/(www\.)?/,'').slice(0,70))}</a>` : `<code>${esc(u)}</code>`;
/* What an agent of its own had to say for the code. Once it is answered, the exchange shows it instead. */
const waking = m => alive(m) && m.waking && Date.now()/1000-m.waking < 420;
const voice = m => waking(m) ? `<div class="judging" role="status">${ring('👾')}<div><b>Working on its defence</b> ${clock(m.waking)}</div></div>`
  : m.voice&&(m.voice.gives_up||!m.voice.used) ? `<div class="tst" style="--c:${m.voice.gives_up?'#9b90b4':SEV[m.sev]}"><b>${m.voice.gives_up?'🏳️ It gives up.':'👾 In its defence:'}</b> ${esc(m.voice.case)}</div>` : '';
const looks = m => { const o=lookOn(m);
  return (m.looks||[]).map(d=>`<div class="tst" style="--c:${LV2[d.verdict][1]}"><b>📖 ${LV2[d.verdict][0]}</b> ${esc(d.what)}
      ${d.quote?`<blockquote>${esc(d.quote)}</blockquote>`:''}${d.src?`<div class="srcl">${srcLink(d.src)}</div>`:''}</div>`).join('')
    +(o&&o.parked?`<div class="tst" style="--c:#e8b44a"><b>📖 Waiting for the SnarkGirl in your terminal.</b> ${esc(o.parked)}</div>`:o?`<div class="judging" role="status">${ring('📖')}<div><b>${esc(sgDoing()||'Looking it up')}</b> ${clock(o.at)}</div></div>`:''); };
const tests = m => { const o=testOn(m);
  return looks(m)+(m.tests||[]).map(t=>`<div class="tst" style="--c:${TV2[t.verdict][1]}"><b>🧪 ${TV2[t.verdict][0]}</b> ${esc(t.how)}
      ${(t.shots||[]).length?`<div class="shots">${t.shots.map(f=>`<a href="shots/${esc(f)}" target="_blank"><img src="shots/${esc(f)}" alt="Screenshot from the test"></a>`).join('')}</div>`:''}
      ${t.cmd||t.out?`<details onclick="event.stopPropagation()"><summary>What was run</summary><pre>${esc([t.cmd&&'> '+t.cmd,t.out].filter(Boolean).join('\n\n'))}</pre></details>`:''}</div>`).join('')
    +(o&&o.parked?`<div class="tst" style="--c:#e8b44a"><b>🧪 Waiting for the SnarkGirl in your terminal.</b> ${esc(o.parked)}</div>`:o?`<div class="judging" role="status">${ring('🧪')}<div><b>${esc(sgDoing()||'Setting up the test')}</b> ${clock(o.at)}</div></div>`:''); };
function openTest(id){ const m=mon(id); document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#12302a;border-color:#2f6a56">🧪</div>
    <div><div class="nm" style="color:#7ddb8f">Test it for real</div><div class="tg3">${esc(m.name)} · 1 AP</div></div></div>
   <div class="bl" style="margin-top:10px">${esc(m.ttl)}</div>
   ${m.settle?`<div class="bl" style="margin-top:8px;color:var(--dim)"><b>${(m.wants||[]).length?esc(m.wants.map(w=>nameOf(w).n).join(' and '))+' would do this:':'One way to find out:'}</b> ${esc(m.settle)}</div>`:''}
   <textarea id="how" class="atkbox" placeholder="Leave it to SnarkGirl, or say how: open it in a browser, write a quick script, run the tests…"></textarea>
   <div class="hintline">She picks the quickest way your machine allows: a script, a test, or the real app in a browser. This runs the PR author’s code here, in a throwaway copy. If it needs a VPN or a sign-in, she asks you first. <b>This ends your turn.</b> The party explores while it runs, and you get the result before your next one.</div>
   <div style="display:flex;gap:7px;margin-top:10px">
    <button class="cl" style="margin:0;background:#7ddb8f;color:#0b2213;border:0;font-weight:700" onclick="const h=document.getElementById('how').value.trim();closeSheet();act('test',{monster:${id},how:h})">Test it · 1 AP</button>
    <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">never mind</button></div>`;
  ov.classList.add('on'); setTimeout(()=>document.getElementById('how').focus(),60); }
function banish(id){ const n=prompt('Banish: why is this not worth fixing?',''); if(n===null) return;
  act('banish',{monster:id,note:n}); }
const STANCE={back:['👍','backs it','#7ddb8f'],refute:['🛑','disagrees','#ff8f8f'],build:['🧩','adds','#5ad8e0'],test:['🧪','says test it','#e8b44a']};
const takes = m => (m.takes||[]).length ? `<div class="takes">`+m.takes.map(t=>{ const p=nameOf(t.who), x=STANCE[t.stance];
  return `<div class="tk"><b style="color:${p.col}">${p.ic} ${p.n}</b> <span style="color:${x[2]}">${x[0]} ${x[1]}</span> ${esc(t.text)}</div>`; }).join('')+`</div>` : '';
const takeChips = m => (m.takes||[]).map(t=>`<span class="chip" title="${esc(nameOf(t.who).n+': '+t.text)}"
  style="background:${STANCE[t.stance][2]}22;color:${STANCE[t.stance][2]}">${nameOf(t.who).ic}${STANCE[t.stance][0]}</span>`).join('');

const fileIn = f => !!(S.files||{})[f];
/* ===================== monsters pane ===================== */
function board(){
  const up=liveM(); bc.textContent=up.length+' up';
  const ban=(S.monsters||[]).filter(m=>(verdictOf(m)||{}).v==='banished');
  const order=[...(S.monsters||[])].filter(m=>(verdictOf(m)||{}).v!=='banished')
    .sort((a,b)=>(alive(b)-alive(a))||(a.hp-b.hp));
  document.getElementById('board').innerHTML = knownBefore()+order.map(m=>{
    const p=P()[m.by]||nameOf(m.by), col=alive(m)?SEV[m.sev]:'#8a8a8a', vd=verdictOf(m);
    const sg=Object.keys(signersOf(m.id)).length;
    return `<div class="fc ${m.st} ${sel===m.id?'sel':''}" style="border-left-color:${col}" onclick="refGo('m',${m.id})">
      <div class="r1"><span class="sev" style="background:${col}"></span>
      <span class="ttl"><span class="mn" style="color:${col}">${esc(m.name)}</span><br><span class="sub">${esc(m.ttl)}</span></span></div>
      <div class="r2">${hpbar(m,56)}<span>${m.hp}/${m.max}</span>
      <span class="chip" style="background:${p.col}22;color:${p.col}">${p.ic}</span>
      ${cornered(m)?'<span class="chip corn">⚖️ cornered</span>':''}
      ${heldBy(m)?`<span class="chip" style="background:#3a1a1a;color:#ff8f8f">⚔️ fighting ${nameOf(heldBy(m)).n}</span>`:''}
      ${m.hand?'<span class="chip" style="background:#3a2d15;color:#e8b44a">✋only you</span>':''}
      ${m.st==='slain'?`<span class="chip" style="background:#1d3326;color:#7ddb8f">💀 ${sg} signed</span>`:''}
      ${m.st==='fled'?'<span class="chip" style="background:#262033;color:#9b90b4">🌫️ fled</span>':''}${m.caught?`<span class="chip" style="background:#2b1a24;color:${spectre(m)?'#b9a6ff':'#ff7d92'}">${caughtBy(m)}</span>`:''}
      ${waking(m)?`<span class="chip" style="background:#2a1a33;color:#d9a6ff">👾 building its case ${clock(m.waking)}</span>`:m.voice?`<span class="chip" style="background:#2a1a33;color:#d9a6ff">👾 ${m.voice.gives_up?'gave up':m.voice.used?'fought back':'has a defence'}</span>`:''}
      ${testOn(m)?`<span class="chip" style="background:#12302a;color:#7ddb8f">🧪 ${testOn(m).parked?'test parked':'testing '+clock(testOn(m).at)}</span>`:(m.tests||[]).length?`<span class="chip" style="background:#12302a;color:${TV2[m.tests.at(-1).verdict][1]}">🧪 ${TV2[m.tests.at(-1).verdict][0].toLowerCase()}</span>`:''}${lookOn(m)?`<span class="chip" style="background:#14283a;color:#8fc7ff">📖 ${lookOn(m).parked?'look-up parked':'looking it up '+clock(lookOn(m).at)}</span>`:(m.looks||[]).length?`<span class="chip" style="background:#14283a;color:#8fc7ff">📖 ${LV2[m.looks.at(-1).verdict][0].toLowerCase()}</span>`:''}${takeChips(m)}${vd?`<span class="vch d">SET ASIDE</span>`:''}</div>
      ${sel===m.id||cornered(m)||lastStand()&&alive(m)?`<div class="btns">${btns(m)}</div>`:''}</div>`; }).join('')
    + (chests().length?`<div class="exhl" style="margin:16px 0 6px">🧰 Old review comments (${chests().length})</div>${tally3()?`<div class="hintline" style="margin:0 0 6px">So far: ${tally3()}</div>`:''}`
        +(chests().some(canResolve)?`<button class="replay" onclick="openResolve()">✅ ${chests().filter(canResolve).length} settled. Resolve on GitHub…</button>`:'')
        +chests().map(c=>`<div class="fc chest" style="border-left-color:${c.state==='open'?CH[c.is][2]:'#e8b44a'}" onclick="if(!event.target.closest('button,a')&&fileIn(${jsq(c.file)}))go(${jsq(c.file)})">${chestCard(c)}
          <div class="mfile">▣ ${esc(c.file.split('/').pop())}${c.no?':'+c.no:''}</div></div>`).join(''):'')
    + (ban.length?`<div class="banbox" onclick="this.classList.toggle('open')">
        🔥 <b>${ban.length} banished</b> — not worth fixing<span style="float:right;opacity:.6">show</span>
        <div class="banlist">${ban.map(m=>`<div>${verdictOf(m).auto?'<span title="SnarkGirl did this for you on Auto">🤖</span> ':''}${esc(m.name)} — <i>${esc((verdictOf(m)||{}).note||'no reason given')}</i></div>`).join('')}</div></div>`:''); }

function useOn(k){ const it=S.items[k];
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#1d1811;border-color:#4a3a1e">${it.ic||'🎁'}</div>
    <div><div class="nm" style="color:var(--gold)">${esc(it.n)}</div><div class="tg3">${esc(it.use||'')}</div></div></div>
   <div class="exhl" style="margin-top:14px">${it.armor?'Who wears it?':'Who gets it?'}</div>
   <div>${[me(),...crewOf()].filter(p=>it.armor?it.worn!==p.id:it.ap&&p.ap<p.apmax||p.hp<p.hpmax).map(p=>
     `<button class="pick" onclick="closeSheet();act('item',{item:${jsq(k)},to:'${p.id}'})"><span class="pi">${p.ic}</span>
      <span class="pb"><b style="color:${p.col}">${p.n}</b><i>${isDown(p)?'Down. This gets them back in the fight.':esc(p.tag)}</i></span><span class="pap">${it.ap?`⚡${p.ap}/${p.apmax} `:''}${hearts(p)}</span></button>`).join('')
     ||'<div class="bl">Nobody needs it right now. Keep it.</div>'}</div>
   <button class="cl" onclick="closeSheet()">never mind</button>`;
  ov.classList.add('on'); }
function renderBag(){
  const ks=Object.keys(S.items||{}); gc.textContent=ks.length||'';
  document.getElementById('bag').innerHTML = ks.length ? ks.map(k=>{ const it=S.items[k];
    return `<div class="item ${it.equipped?'eq':''}"><div class="ii">${it.ic||'🎁'}</div><div class="ib">
      <div class="iname">${esc(it.n)}${it.qty>1?' ×'+it.qty:''}${it.equipped?'<span class="eqt">EQUIPPED</span>':''}</div>
      <div class="iuse">${esc(it.use||'')}</div><div class="ifrom">dropped by ${esc(it.from||'?')}</div></div>
      ${it.kind==='accessory'?it.armor?actBtn(`🛡️ ${it.worn==='hand'?'on you':'on '+nameOf(it.worn).n}`,0,`useOn(${jsq(k)})`,'use'):'<span class="iq">always on</span>'
        :actBtn('Use',0,(it.hp||it.ap)&&me().hp!==undefined?`useOn(${jsq(k)})`:`act('item',{item:${jsq(k)}})`,'use')}</div>`; }).join('')
    : `<div class="empty2">Pack is empty. Monsters drop loot when they are <b>slain</b> — not when they flee.</div>`; }

/* ===================== banter ===================== */
/* Dots mean an answer really is being written. SnarkGirl hears everything said to
   the table; a teammate hears what is said to them by name, and the server says
   who is answering. If that fails, `later` says when they will. */
const toSG = e => (e.to||[]).some(k=>k==='all'||k==='sg');
const sgOwes = () => { if((S.call&&S.call.stuck)||S.status!=='open') return false;
  if((S.open||[]).some(o=>!o.parked) || PEND.some(e=>e.pending&&toSG(e))) return true;
  const L=S.log||[], i=L.findLastIndex(e=>e.who==='hand'&&e.msg&&toSG(e));
  return i>=0 && !L.slice(i+1).some(e=>e.who==='sg'); };
const testAsk = e => { const m=mon(e.test); if(!m) return '';
  if(testOn(m)) return `<div class="offers"><span>🧪 ${testOn(m).parked?'waiting for your terminal':'testing now'}</span></div>`;
  if(!alive(m)||!(m.wants||[]).length) return '';
  return `<div class="offers">${actBtn('🧪 Test it',1,`openTest(${m.id})`)}</div>`; };
const wanted = () => (S.log||[]).filter(e=>e.req&&e.req.ok==null&&(S.items||{})[e.req.item]);
const reqAsk = e => { const r=e.req, it=(S.items||{})[r.item];
  if(r.ok!=null) return `<div class="offers"><span class="${r.ok?'yes':''}">${r.ok?'✓ you said yes':'you said no'}</span></div>`;
  if(!it) return '<div class="offers"><span>it is gone now</span></div>';
  if(S.status!=='open') return '';
  const say=ok=>`this.closest('.offers').classList.add('sent');act('grant',{req:${r.id},ok:${ok}})`;
  return `<div class="offers"><button onclick="${say(true)}">${it.ic||'🎁'} Go ahead</button><button onclick="${say(false)}">Keep it</button></div>`; };
const later = e => (S.mail||[]).filter(x=>x.id===e.msg&&!(S.typing||[]).includes(x.to)).map(x=>{ const p=nameOf(x.to);
  const when = isDown(P()[x.to]) ? 'is back at the tavern, and did not answer' : S.turn==='hand' ? 'will answer once you end your turn'
    : S.phase==='huddle' ? 'is in the huddle, and will answer before your turn' : 'is out exploring, and will answer at the huddle';
  return `<div class="later" style="--c:${p.col}">${p.ic} ${p.n} ${when}.</div>`; }).join('');
function dlgR(){
  const L=(S.log||[]).concat(PEND), box=dlg;
  const follow = dlgR.stick!==false, at = box.scrollTop;      // scrolled up to read? Then stay there
  dlg.innerHTML = L.map(e=>{
    const foe = e.who==='foe' && mon(e.monster);
    const who = e.who==='hand' ? {ic:'✋',n:'You',col:'#ff9f45'} : foe ? {ic:'👾',n:esc(foe.name),col:SEV[foe.sev]} : nameOf(e.who);
    const body = e.kind==='turn'
      ? `<div class="tx">${links(ticks(linkify(esc(e.one||e.text))))}</div>
         ${e.one&&e.text?`<div class="tx it">“${links(ticks(linkify(esc(e.text))))}”</div>`:''}`
      : `<div class="tx">${e.icon?e.icon+' ':''}${links(ticks(chipRefs(chipMentions(e.text||''))))}${e.src?` <span class="srcl">${srcLink(e.src)}</span>`:''}</div>`;
    const ask = e.offers ? `<div class="offers">${e.offers.map((t,i)=> e.chosen==null
        ? `<button onclick="this.closest('.offers').classList.add('sent');act('choose',{offer:${e.offer},pick:${i}})">${esc(t)}</button>`
        : `<span class="${i===e.chosen?'yes':''}">${i===e.chosen?'✓ ':''}${esc(t)}</span>`).join('')}</div>` : '';
    const doc = e.doc ? `<details class="doc" ${e.chosen==null?'open':''}><summary>Read it</summary><pre>${esc(e.doc)}</pre></details>` : '';
    const tag = e.pending ? '<span class="sending"><i></i><i></i><i></i> sending</span>'
              : e.failed  ? '<span class="failed">did not send</span>'
              : e.to ? `<span class="rm"> → ${(Array.isArray(e.to)?e.to:[e.to]).map(k=>nameOf(k).n).join(', ')}</span>` : '';
    return `<div class="msg ${e.pending?'pending':''} ${e.failed?'failed':''}">
      <div class="av" style="background:${who.col}1a">${who.ic}</div><div class="bd">
      <div class="nm" style="color:${who.col}">${who.n}${e.auto?'<span class="autot" title="SnarkGirl played this for you">🤖 auto</span>':''}<span class="rm"> R${e.round}${e.room?' · '+esc(e.room):''}</span>${tag}</div>
      ${body}${e.msg?later(e):''}${doc}${ask}${e.test?testAsk(e):''}${e.req?reqAsk(e):''}</div></div>`; }).join('')
    + [...(S.typing||[]),...(sgOwes()?['sg']:[])].map(k=>{ const p=nameOf(k);
        return `<div class="msg typing"><div class="av" style="background:${p.col}1a">${p.ic}</div>
          <div class="bd"><div class="nm" style="color:${p.col}">${p.n}</div>
          <div class="bub"><i></i><i></i><i></i></div></div></div>`; }).join('');
  if(document.getElementById('p-banter').classList.contains('on')||dlgR.read===undefined) dlgR.read=(S.log||[]).length;
  qn2.textContent = Math.max(0,(S.log||[]).length-dlgR.read) || '';
  if(follow) scrollBanter(); else box.scrollTop=at; }
const scrollBanter = () => requestAnimationFrame(()=>{ dlg.scrollTop=dlg.scrollHeight; });
function pane(p){ document.querySelectorAll('.rt').forEach(b=>b.classList.toggle('on',b.dataset.p===p));
  document.querySelectorAll('.pane').forEach(d=>d.classList.toggle('on',d.id==='p-'+p));
  if(p==='banter'&&S){ dlgR(); scrollBanter(); } }

/* ===================== the strip: narration, or who is doing what ===================== */
const ref = m => `[[m:${m.id}|${esc(m.name)}]]`;
const dark = () => { const seen=new Set([...(S.visited||[]),...(S.monsters||[]).map(m=>m.file)]);
  return (S.rooms||[]).filter(r=>!seen.has(r.f)); };
const caveClear = () => (S.monsters||[]).length>0 && !liveM().length && !dark().length;
const LV = p => { const h=(S.heroes||{})[p.id]; return h ? `<div class="xpr"><b style="color:${p.col}">Level ${h.lv}</b> ${esc(h.rank)}
   <span class="xpb"><i style="width:${(h.xp-h.floor)/(h.next-h.floor)*100}%;background:${p.col}"></i></span> ${h.xp}/${h.next} EXP</div>` : ''; };
function spoils(){ const x=(S.ending||{}).xp||{}, who=(S.party||[]).filter(p=>x[p.id]); if(!who.length) return '';
  return `<div class="xpg">${who.map(p=>{ const g=x[p.id];
    return `<button onclick="tally('${p.id}')" style="--c:${p.col}">${p.ic} ${p.n} <b>+${g.got} EXP</b>${g.lv>g.was?` <span class="lvup">level ${g.lv}!</span>`:''}</button>`; }).join('')}</div>`; }
function tally(id){ const p=P()[id], g=S.ending.xp[id];
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:${p.col}1a;border-color:${p.col}55">${p.ic}</div>
    <div><div class="nm" style="color:${p.col}">${p.n}</div><div class="tg3">+${g.got} EXP in this delve</div></div></div>
   ${LV(p)}<div style="margin-top:12px">${g.why.map(([n,t])=>`<div class="bl" style="margin:5px 0"><b style="color:var(--gold)">+${n}</b> ${esc(t)}</div>`).join('')}</div>
   <button class="cl" onclick="closeSheet()">close</button>`;
  ov.classList.add('on'); }
/* ---- the campaign this delve is part of */
const trail = () => { const t=S.trail; return !t ? '' : t.parts.length>8 ? ` <span class="trail">${S.campaign.n} of ${t.parts.length}</span>` : `<div class="trail">${t.parts.map((p,i)=>{
    const tip=`${p.finale?'The finale':'#'+p.number} ${p.title}`, on=p.link===location.pathname, l=p.finale?'🐲':i+1;
    return (i?'<i></i>':'')+(p.link&&!on?`<a class="${p.state}" href="${esc(p.link)}" title="${esc(tip)}">${l}</a>`:`<span class="${on?'here':p.state}" title="${esc(tip)}">${l}</span>`); }).join('')}</div>`; };
function onward(){ const t=S.trail; if(!t) return '';
  if(t.over) return '<div style="margin-top:8px"><em>The campaign is over.</em> You took the whole stack.</div>';
  const p=t.parts.find(x=>x.now), n=p.finale?'the finale: the whole stack at once':`#${p.number} ${esc(p.title)}`;
  return p.link===location.pathname ? '' : `<div style="margin-top:8px">Next is ${n}. ${p.link?`<a href="${esc(p.link)}">Go on</a>`
    :`<button class="tg" id="onb" onclick="goOn()">Open the next chapter</button>`}</div>`; }
async function goOn(){ onb.disabled=true; onb.textContent='Digging the way through…';
  const x=await send1('/next',{id:S.trail.id}); if(x.link){ location.href=x.link; return; }
  refuse(x.refused||'That did not work.'); renderDM(); }
const LASTK = {cleared:'cleared',dropped:'you let it go',open:'found, never posted'};
function lastTime(){ const v=S.visit; if(!v) return '';
  return `<div class="hintline" style="margin:0 0 6px">🔁 Visit ${v.n}. ${v.before.url?`<a href="${esc(v.before.url)}" target="_blank" rel="noopener">Your last review</a>`:'Your last review'} was at ${esc(v.before.sha)}. ${v.changed.length?`${v.changed.length} file${v.changed.length>1?'s have':' has'} changed since.`:'The PR itself has not changed.'}</div>`
    +(v.known.length?`<details class="kn"><summary>📜 ${v.known.length} known from last time</summary>${v.known.map(k=>`<div><b style="color:${SEV[k.sev]}">${esc(k.name)}</b> ${esc(k.ttl)}
      <span class="mfile">${LASTK[k.kind]} · ${esc(k.file.split('/').pop())}${k.again?' · its code has changed':''}</span></div>`).join('')}</details>`:''); }
function knownBefore(){ const k=(S.campaign||{}).known||[]; if(!k.length) return lastTime();
  return lastTime()+`<details class="kn"><summary>📜 ${k.length} known from earlier chapters</summary>${k.map(f=>`<div><b style="color:${SEV[f.sev]}">${esc(f.name)}</b> ${esc(f.ttl)}
    <span class="mfile">#${f.pr} · ${esc(f.file.split('/').pop())}${f.no?':'+f.no:''}${f.told?' · in its review':f.st==='slain'?' · confirmed, not posted':' · left open, not posted'}${(f.later||{}).v==='fixed'?` · fixed in #${f.later.pr}`:''}</span></div>`).join('')}</details>`; }
function epilogue(){ const e=S.ending||{};
  return `<div class="av">🏁</div><div class="nar"><em>This delve is finished.</em>
    ${e.url?`<a href="${esc(e.url)}" target="_blank" rel="noopener">Open the review on GitHub</a> · `:''}Saved to <code>${esc(e.md)}</code>${spoils()}${chests().some(canResolve)?`<div style="margin-top:8px"><button class="tg" onclick="openResolve()">✅ Resolve settled comments on GitHub…</button></div>`:''}${onward()}</div>
    <button class="tg" onclick="reopen()">keep playing</button>`; }
async function reopen(){ await send1('/reopen',{id:location.pathname.split('/')[2]}); }
function narrate(){
  const up=liveM().sort((a,b)=>a.hp-b.hp), corn=up.filter(cornered);
  const weak=up.filter(m=>!cornered(m)&&!testOn(m)&&!lookOn(m))[0];
  const n=st=>(S.monsters||[]).filter(m=>m.st===st).length;
  const waitingOnYou=corn.filter(m=>!signersOf(m.id).hand), bits=[];
  if(lastStand()) return `<em class="ls">This is the last stand.</em> ${isDown(me())?'You are out of HP.':'Everyone beside you is down.'} `
    +(waitingOnYou.length?`${waitingOnYou.map(ref).join(', ')} ${waitingOnYou.length>1?'are':'is'} cornered: <em>call it</em> if it is a real bug. `:'')
    +(up.length?'Banish what is not worth telling the author. Anything else you can add to the review as a question. Then finish.':'Nothing is left standing. Time to finish.')
    +(Object.values(S.items||{}).some(i=>i.hp)?' Or drink something, and fight on.':'')
    +`<span class="tally">${n('slain')} slain · ${n('fled')} fled · ${up.length} standing</span>`;
  const soon=up.filter(m=>me().hp!==undefined&&!cornered(m)&&!testOn(m)&&S.round+1-(m.moved||S.round)>=2);
  if(soon.length) bits.push(`${soon.slice(0,3).map(ref).join(', ')}${soon.length>3?` and ${soon.length-3} more`:''} ${soon.length>1?'have':'has'} been left alone too long, and will <em>attack</em> when you end your turn.`);
  if(waitingOnYou.length) bits.push(`${waitingOnYou.map(ref).join(', ')} ${waitingOnYou.length>1?'are':'is'} <em>cornered</em> and waiting on your word.`);
  if(weak) bits.push(me().ap>=1 ? `What do you make of ${ref(weak)}? Add your 2 cents, have it tested, or have it looked up.`
                                : `No AP left. Banish what is not worth it, or end your turn.`);
  if(wanted().length) bits.push(`${wanted().map(e=>`${nameOf(e.who).n} is asking for <em>${esc(S.items[e.req.item].n)}</em>`).join(', ')}: see Banter.`);
  if(caveClear()) bits.push('<em>The '+(S.place?esc(S.place.n):'cave')+' is clear.</em> Nothing is standing and every room has been entered. Finish whenever you like.');
  else if(!up.length) bits.push('Nothing is standing. Go read something and raise what you find, or finish here.');
  bits.push(`<span class="tally">${n('slain')} slain · ${n('fled')} fled · ${up.length} standing</span>`);
  return bits.join(' '); }
/* Nobody on the line and nothing written for a while: say so, rather than
   animating at a player who is waiting on a session that has ended. */
const stalled = () => !!(S.call && S.call.stuck) && !S.call.on;
async function callHer(standin){ document.querySelectorAll('.callher').forEach(b=>b.disabled=true);
  const x=await send1('call',{standin:!!standin}); if(x.board) take(x.board); if(x.refused) refuse(x.refused); renderDM(); }
/* First her own window, where she still knows everything. A stand-in only when the player asks for one. */
function gone(){ const c=S.call||{}, w=c.window||'terminal';
  return `<div class="ph stall" role="alert"><div><b>${c.why?'The stand-in dropped out.':'SnarkGirl has gone quiet.'}</b>
    ${c.why?`<code>${esc(c.why)}</code>`:c.said?esc(c.said):c.reach?`She is in your ${w}, and something is waiting for her.`:`Type anything in your ${w}, like “go on”, and she picks up where she was.`}
    ${c.can?`<span class="hintline">A stand-in is a new ${c.can==='claude'?'Claude Code':'Copilot'} session in the background, on your account. She knows the board, but not what you talked about, and she cannot run tests.</span>`:''}</div>
    <div class="callb">${c.reach?`<button class="callher" onclick="callHer()">🕯️ Wake her up</button>`:''}
    ${c.can?`<button class="callher alt" onclick="callHer(true)">Use a stand-in</button>`:''}</div></div>`; }
function lanes(){
  const P0=S.phase==='look'
    ? ['SnarkGirl takes a look','Everyone is back. Now she checks what somebody read and found nothing in.']
    : S.phase==='huddle'
    ? ['The huddle','Everyone has heard everyone. Now they argue about it.']
    : ['The party has scattered','All at once, and nobody can see what the others found yet.'];
  const lane=p=>{ const mine=(S.progress||[]).filter(x=>x.who===p.id), last=mine[mine.length-1], prev=mine[mine.length-2];
    const run=last&&last.st==='run', back=last&&!run;
    if(isDown(p)) return `<div class="lane fallen" style="--c:${p.col}"><span class="ring"><span>💔</span></span><div><b>${p.n}</b><span class="now2">back at the tavern</span></div></div>`;
    return `<div class="lane ${run?'run':back?'done':''}" style="--c:${p.col}">${run&&!renderDM.stall?ring(p.ic):`<span class="ring"><span>${p.ic}</span></span>`}
      <div><b>${p.n}</b> ${run?clock(mine[0].at)+(p.limit?` <span class="clk2">of ${Math.floor(p.limit/60)}:${String(Math.round(p.limit%60)).padStart(2,'0')}</span>`:''):''}<span class="now2">${last?esc(last.t)+(back?' ✓':''):'packing their bag'}</span>
      ${run&&prev?`<span class="was">✓ ${esc(prev.t)}</span>`:''}</div></div>`; };
  const crew=(S.party||[]).filter(p=>p.id!=='hand'), out=new Set((S.progress||[]).filter(x=>x.st==='run').map(x=>x.who));
  const working=crew.filter(p=>out.has(p.id)).length;
  const head=renderDM.stall
    ? gone()
    : `<div class="ph"><b>${P0[0]}</b> ${esc(sgDoing())||P0[1]} ${working?`<span class="cntw">${working} of ${crew.length} still working</span>`:''}</div><div class="sweep" aria-hidden="true"><i></i></div>`;
  if(S.phase==='look') return head+`<div class="lanes"><div class="lane run" style="--c:#ff6b9d">${renderDM.stall?'<span class="ring"><span>🕯️</span></span>':ring('🕯️')}
      <div><b>SnarkGirl</b><span class="now2">${esc(sgDoing()||'Looking for what somebody walked past')}</span></div></div></div>`;
  return head+`<div class="lanes">${crew.map(lane).join('')}</div>`; }
const herTurn = () => `${ring('🕯️')}<div class="nar"><em>SnarkGirl is taking your turn.</em> ${esc(sgDoing()||'Thinking about your next move')}<span class="dots"></span></div>`;
function toggleAuto(){ if(auto()){ act('auto',{on:false}); return; }
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#2b2440;border-color:#6b5a9e">🤖</div>
    <div><div class="nm">Auto</div><div class="tg3">sit back and watch</div></div></div>
   <div class="bl" style="margin-top:12px"><b>SnarkGirl plays your turns.</b> She weighs in, looks things up, tests them for real, signs, and banishes what is not worth your time, using your AP and your items. Everything she does in your seat is marked 🤖, and Finish shows you what she signed before you post.</div>
   <div class="bl" style="margin-top:9px"><b>She will not</b> finish the delve, post a review, file anything, or touch a shared or live system. Tests run the PR author’s code on this machine, in a throwaway copy.</div>
   <div class="bl" style="margin-top:9px;color:var(--dim)">It stays on until you turn it off, or until the delve is over: every monster slain, banished or fled. Finish shows you what she decided, and you can change any of it.</div>
   <div style="display:flex;gap:7px;margin-top:14px">
    <button class="cl" style="margin:0;background:var(--gold);color:#241a06;border:0;font-weight:700" onclick="closeSheet();act('auto',{on:true})">Let her play</button>
    <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">never mind</button></div>`;
  ov.classList.add('on'); }
function renderDM(){
  const mine=myTurn(), m=me(), over=S.status==='finished';
  document.body.classList.toggle('theirs',!mine);
  document.body.classList.toggle('over',over);
  renderDM.stall=stalled();
  dmhead.innerHTML=mine ? (renderDM.stall?gone():'')+`<div class="av">🕯️</div><div class="nar">${linkify(narrate())}</div>` : over ? epilogue() : auto()&&S.turn==='hand' ? (renderDM.stall?gone():'')+herTurn() : lanes();
  autob.hidden=over; autob.setAttribute('aria-checked',auto()); autob.classList.toggle('on',auto()); document.body.classList.toggle('auto',auto());
  apbar.innerHTML=`${m.hp===undefined?'':hearts(m)+' · '}${'◆'.repeat(m.ap)}${'◇'.repeat(Math.max(0,m.apmax-m.ap))} <b>${m.ap}</b>/${m.apmax} AP · R${S.round}`;
  finb.hidden=over; finb.classList.toggle('glow',mine&&(caveClear()||lastStand())); presence();
  turnp.textContent=over?'finished':mine?'your turn':auto()&&S.turn==='hand'?'your turn, on auto':S.phase==='huddle'?'party huddle':S.phase==='look'?'SnarkGirl’s look':'party acting';
  turnp.className='turnpill '+(mine?'you':'them');
  endb.disabled=!mine||lastStand(); endb.hidden=over; endb.textContent=mine?(lastStand()?'🕯️ Last stand':'⏭️ End turn'):auto()?'🤖 On auto':'⏳ Not your turn';
  endb.title=mine?`You keep your ${m.ap} AP and gain 1 next round.`:'You can still steer from Banter.';
  runb.disabled=!mine||m.ap<1||lastStand(); runb.title=mine?'Run a command in the PR worktree. Only you can.':'The party is acting. Your turn is next.';
  document.querySelectorAll('.needturn').forEach(b=>{ b.disabled=!mine||lastStand(); });
  qi.placeholder=mine?'say something…  @someone  #file:line':'interject, steer her mid-turn…';
  const cb=qi.closest('.chatbox'); if(cb) cb.classList.toggle('steer',!mine);
  sendb.textContent=mine?'Say':'Steer';
  document.querySelectorAll('.por').forEach(el=>el.classList.toggle('now', mine ? el.dataset.id==='hand' : el.dataset.id!=='hand')); }

/* ===================== panels ===================== */
const LINES=[
 {ic:'❓',t:'Couldn’t this cause…',h:'Name the concrete failure.'},
 {ic:'🧩',t:'What happens when…',h:'Push an edge case at it.'},
 {ic:'🔗',t:'This also touches…',h:'Connect it to another room. Only you can.'},
 {ic:'📐',t:'The contract says…',h:'Hold it against its own docs or tests.'},
 {ic:'🙅',t:'Actually, I think it’s fine because…',h:'If you are right, it flees.'}];
function openWeigh(id){ const m=mon(id); if(!m) return;
  const col=alive(m)?SEV[m.sev]:'#8a8a8a';
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:${col}1a;border-color:${col}55">👾</div>
    <div style="flex:1;min-width:0"><div class="nm" style="color:${col}">${esc(m.name)}</div>
    <div class="tg3">${esc(m.ttl)}</div></div>
    <div style="text-align:right"><div class="sv2" style="background:${col}22;color:${col};display:inline-block">${stLabel(m)}</div>
     <div style="margin-top:6px;display:flex;gap:6px;align-items:center;justify-content:flex-end">${hpbar(m,70)}<b style="color:${col}">${m.hp}/${m.max}</b></div></div></div>
   <div class="mbody"><b>Why it is here</b><p>${esc(m.why)}</p></div>
   <div class="mev">${esc(m.ev)}</div><div class="mfile">▣ ${esc(m.file)}${m.no?':'+m.no:''}</div>
   ${voice(m)}<div class="exh"><div class="exhl">The exchange so far</div>${bouts(m,col)||'<div class="bl" style="margin:0">Nothing has been said to it yet.</div>'}</div>
   <div class="exhl" style="margin-top:14px">What do you think?</div>
   <div class="atklines">${LINES.map((l,i)=>`<button class="atk" onclick="pickLine(${i})"><span>${l.ic}</span><b>${l.t}</b></button>`).join('')}</div>
   <textarea id="atk" class="atkbox" placeholder="…say it in your own words."></textarea>
   <div class="hintline">For it or against it, both help. It answers back, SnarkGirl scores both sides on what they can show, and the party hears it too. ${me().hp>1?'A good answer costs you 1 HP, never more.':me().hp===undefined?'':'It cannot take your last HP.'} You can go on with your turn.</div>
   <div style="display:flex;gap:7px;margin-top:10px">
    <button class="cl" style="margin:0;background:var(--gold);color:#241a06;border:0;font-weight:700" onclick="sendWeigh(${id})">Say it · 1 AP</button>
    <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">never mind</button></div>`;
  ov.classList.add('on'); setTimeout(()=>document.getElementById('atk').focus(),60); }
function openLook(id){ const m=mon(id); document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#14283a;border-color:#2f5a86">📖</div>
    <div><div class="nm" style="color:#8fc7ff">Look it up</div><div class="tg3">${esc(m.name)} · 1 AP</div></div></div>
   <div class="bl" style="margin-top:10px">${esc(m.ttl)}</div>
   <textarea id="how" class="atkbox" placeholder="Leave it to SnarkGirl, or say what to look up: is this method safe to call twice?"></textarea>
   <div class="hintline">She finds the official docs for the version this repo uses, and puts the page and the sentence on the card. It is not a verdict yet: the docs say how it is meant to work, and a test shows what it does. You can go on with your turn while she reads.</div>
   <div style="display:flex;gap:7px;margin-top:10px">
    <button class="cl" style="margin:0;background:#8fc7ff;color:#0b1a2b;border:0;font-weight:700" onclick="const h=document.getElementById('how').value.trim();closeSheet();act('lookup',{monster:${id},how:h})">Look it up · 1 AP</button>
    <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">never mind</button></div>`;
  ov.classList.add('on'); setTimeout(()=>document.getElementById('how').focus(),60); }
function pickLine(i){ const t=document.getElementById('atk'); t.value=LINES[i].t.replace(/…$/,' ');
  document.getElementById('atk').focus(); }
async function sendWeigh(id){ const v=document.getElementById('atk').value.trim();
  if(!v){T('Say what you think first.');return}
  if(await act('weigh',{monster:id,claim:v})) closeSheet(); }
function askAbout(id){ const m=mon(id); qi.value='About '+m.name+' — '; pane('banter'); qi.focus(); }
function callPanel(id){ const m=mon(id); const s=signersOf(id);
  const up=crewOf().filter(p=>!isDown(p)), by=!s[m.by]&&isDown(P()[m.by]) ? ((up.find(p=>s[p.id])||up[0]||{}).id) : m.by;   // somebody stands in for them
  const need=[...new Set([m.by==='sg'?(crewOf().find(p=>s[p.id])||{id:up.length?'any':''}).id:by,'hand','sg'].filter(Boolean))];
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
function openRun(){ const R=S.runs||[]; document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:#3a2d15;border-color:#5c4820">⚗️</div>
    <div><div class="nm" style="color:var(--gold)">Run something</div>
    <div class="tg3">in the worktree · 1 AP · nobody else at this table has hands</div></div></div>
   <div class="bl" style="margin-top:10px">Reading can only tell you what the code <i>says</i>.
    You are the only one who can find out what it <b>does</b>.</div>
   <div style="margin-top:13px">${R.map((r,i)=>`<button class="pick" onclick="pickRun(${i})">
     <span class="pi">${r.ic}</span><span class="pb"><b>${esc(r.t)}</b><i>${esc(r.d)}</i>
     <code class="rcmd">${esc(r.cmd)}</code></span></button>`).join('')}</div>
   <textarea id="runbox" class="atkbox" style="min-height:52px" placeholder="${R.length?'…or type':'Type'} any command to run in the worktree"></textarea>
   <div class="hintline">It runs in the PR worktree, never in your own tree. This executes the PR author’s code on your machine.</div>
   <div style="display:flex;gap:7px;margin-top:10px">
    <button class="cl" style="margin:0;background:var(--gold);color:#241a06;border:0;font-weight:700" onclick="sendRun()">Run it · 1 AP</button>
    <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">never mind</button></div>`;
  ov.classList.add('on'); }
function pickRun(i){ const t=document.getElementById('runbox'); t.value=S.runs[i].cmd; t.focus(); }
function sendRun(){ const c=document.getElementById('runbox').value.trim();
  if(!c){ T('Type a command first.'); return; } closeSheet(); act('run',{cmd:c}); }
/* ===================== the ending ===================== */
let FIN=null;
/* What she would do. Finish opens ticked this way, as in ending.default_picks, and it goes quiet when the finding has changed since. */
const adviceOn = ref => { const a=(S.advice||{})[ref]; if(!a) return null;
  if(String(ref)[0]==='c') return a;
  const m=mon(ref); return a.on===(cornered(m)?'cornered':alive(m)?'up':m.st) ? a : null; };
const adv = ref => { const a=adviceOn(ref); return !a||a.v==='yours' ? '' :
  `<span class="adv ${a.v}"><b>🕯️ ${a.v==='keep'?'Definitely keep':'Leave it out'}</b> ${esc(a.why)}</span>`; };
const herWay = (ref,otherwise) => { const a=adviceOn(ref); return !a||a.v==='yours' ? otherwise : a.v==='keep'; };
function adviceBar(refs){ const n=v=>refs.filter(r=>(adviceOn(r)||{}).v===v).length, k=n('keep'), s=n('skip');
  if(!refs.length) return '';
  if(k+s) return `<div class="advb"><span>🕯️ Ticked the way SnarkGirl would do it: ${k} in, ${s} out. Change any of them.${refs.length>k+s?' No mark means it is your call.':''}</span></div>`;
  return refs.some(adviceOn)||S.status!=='open' ? '' : `<div class="advb"><span>🕯️ SnarkGirl has not said what she would keep.</span><button class="tg" onclick="askPicks()">Ask her</button></div>`; }
function askPicks(){ closeSheet(); act('say',{to:['sg'],text:'Before I finish, which ones would you definitely keep in the review, and which would you leave out?'}); }
async function send1(url,body){ try{
    const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const x=await r.json(); if(x.error) throw new Error(x.error); return x;
  }catch(e){ return {refused:'That did not go through ('+e.message+').'}; } }
const allFixed = g => { const o=(S.chests||[]).filter(c=>c.ours); return !!S.visit&&o.length>0&&o.every(c=>c.state==='open'&&c.is!=='mimic')&&!g.slain.length&&!g.corn.length&&!g.up.length; };
const FP = () => (S.chests||[]).filter(c=>c.state==='open'&&c.is==='spectre'&&!c.carried);
async function openFinish(){
  const g={slain:[],corn:[],up:[],fled:[]};
  (S.monsters||[]).forEach(m=>{ if((verdictOf(m)||{}).v==='banished') return; if(m.st==='slain') g.slain.push(m); else if(m.st==='fled'){ if(!FP().some(c=>c.id===m.chest)) g.fled.push(m); }
    else (cornered(m)?g.corn:g.up).push(m); });
  FIN={picks:new Set([...[...g.slain,...g.corn,...g.up,...g.fled].filter(m=>herWay(m.id,m.st==='slain'||m.st==='fled')).map(m=>m.id),...FP().map(c=>'c'+c.id).filter(r=>herWay(r,true))]),tab:'review',busy:false};
  const row=m=>`<label class="fr"><input type="checkbox" data-ref="${m.id}" ${FIN.picks.has(m.id)?'checked':''}
      onchange="this.checked?FIN.picks.add(${m.id}):FIN.picks.delete(${m.id});preview()">
    <span>${m.st==='fled'?'':`<b style="color:${SEV[m.sev]}">${SEVL[m.sev]}</b> `}${esc(m.ttl)}${m.st!=='fled'&&signersOf(m.id).hand==='auto'?' <span class="autot">🤖 signed on auto, have a look</span>':''}${adv(m.id)}<span class="dbt" id="dbt${m.id}"></span></span></label>`;
  const part=(t,ms,h)=>ms.length?`<div class="exhl">${t} (${ms.length})</div><div class="hintline" style="margin:0 0 4px">${h}</div>${ms.map(row).join('')}`:'';
  const d=dark(), posted=S.ending&&S.ending.url;
  document.getElementById('sheet').innerHTML=`<div class="fin">
   <div class="h"><div class="av" style="background:#3a2d15;border-color:#5c4820">🏁</div>
    <div><div class="nm" style="color:var(--gold)">Finish the delve</div>
    <div class="tg3">pick what goes in the review, read it, then save it or post it</div></div></div>
   <div class="fcols"><div class="fpick">
     ${adviceBar([...g.slain,...g.corn,...g.up,...g.fled].map(m=>String(m.id)).concat(FP().map(c=>'c'+c.id)))}
     ${part('💀 Confirmed',g.slain,'Signed by everyone. These are findings.')}
     ${part('⚖️ Cornered',g.corn,'Not everyone signed. If you tick one, it goes in as a question.')}
     ${part('👾 Still standing',g.up,'Nobody settled these. If you tick one, it goes in as a question.')}
     ${part('🌫️ Checked and cleared',g.fled,'Not bugs. The review lists what was checked, and why it is fine.')}
     ${FP().length?`<div class="exhl">👻 False positives caught (${FP().length})</div><div class="hintline" style="margin:0 0 4px">Other reviews that were wrong. The review tells the author there is nothing to fix.</div>
       ${FP().map(c=>`<label class="fr"><input type="checkbox" data-ref="c${c.id}" ${FIN.picks.has('c'+c.id)?'checked':''} onchange="this.checked?FIN.picks.add('c${c.id}'):FIN.picks.delete('c${c.id}');preview()">
        <span><b>${esc(c.who)}</b> on ${esc(c.file.split('/').pop())}${c.no?':'+c.no:''}<span class="chq">${esc(c.said[0].text.slice(0,160))}</span>${adv('c'+c.id)}</span></label>`).join('')}`:''}
     ${!g.slain.length&&!g.corn.length&&!g.up.length?'<div class="hintline">No findings. The review will say what was checked.</div>':''}
     ${d.length?`<div class="hintline">🌑 ${d.length} file${d.length>1?'s':''} nobody entered. The review names ${d.length>1?'them':'it'}.</div>`:''}
     ${chests().some(canResolve)?`<button class="replay" style="margin-top:10px" onclick="openResolve()">✅ ${chests().filter(canResolve).length} settled. Resolve on GitHub…</button>`:''}
     ${chests().some(c=>c.state!=='open')?`<div class="hintline">🧰 Never opened: ${chests().filter(c=>c.state!=='open').map(c=>`${esc(c.who)} on <a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.file.split('/').pop())}</a>`).join(', ')}. The review does not mention them.</div>`:''}
     ${allFixed(g)?'<div class="dbar" style="background:#152219;border-color:var(--gr);color:var(--gr)"><span>✅ Everything you asked for last time is settled, and nothing new is standing. Ready to approve?</span></div>':''}
     <div class="exhl" style="margin-top:12px">In your words</div>
     <textarea id="fnotebox" class="atkbox" placeholder="Optional. Goes at the top." oninput="clearTimeout(FIN.t);FIN.t=setTimeout(preview,350)"></textarea>
   </div><div class="fprev">
     <div class="ftabs"><button class="tg on" data-t="review" onclick="finTab('review')">PR review</button>
       <button class="tg" data-t="md" onclick="finTab('md')">Markdown file</button></div>
     <div id="fout"></div></div></div>
   <div id="fdbt"></div>
   <div class="netbar" id="ferr"></div>
   <div class="fact">
     <button class="cl" onclick="closeSheet()">not yet</button><span style="flex:1"></span>
     <button class="cl" id="fsave" onclick="finish(null)">📄 Save markdown only</button>
     ${posted?`<span class="hintline">Already posted to the PR.</span>`:`
     <select id="fev"><option value="COMMENT">Comment</option><option value="REQUEST_CHANGES">Request changes</option><option value="APPROVE">Approve</option></select>
     <button class="cl go" id="fpost" onclick="finish(fev.value)">💬 Post to #${S.pr.number} as you</button>`}</div></div>`;
  ov.classList.add('on'); preview(); }
function finTab(t){ FIN.tab=t; document.querySelectorAll('.ftabs .tg').forEach(b=>b.classList.toggle('on',b.dataset.t===t)); drawPreview(); }
async function preview(){ const mine=FIN.n=(FIN.n||0)+1;
  const x=await send1('preview',{picks:[...FIN.picks],note:fnotebox.value});
  if(mine!==FIN.n||!document.getElementById('fout')) return; if(x.refused) return finErr(x.refused); finErr(''); FIN.x=x; drawDoubts(); drawPreview(); }
function drawDoubts(){ const d=FIN.x.disputed||{};
  Object.keys(d).forEach(id=>{ const el=document.getElementById('dbt'+id); if(el) el.innerHTML='⚠️ '+esc(d[id].join(' · ')); });
  Object.entries(FIN.x.unchecked||{}).forEach(([id,ns])=>{ const el=document.getElementById('dbt'+id); if(el&&!d[id]) el.innerHTML=`⏭️ Its file changes again in ${ns.map(n=>'#'+n).join(', ')}. Nobody has checked whether that fixes it.`; });
  const on=Object.keys(d).filter(id=>FIN.picks.has(+id));
  const lo=FIN.x.leftovers||[];
  fdbt.innerHTML=(lo.length?`<div class="dbar"><span>🎭 ${lo.length===1?'One place':lo.length+' places'} in the review might still sound like the game. Have a look before you post:
      ${lo.slice(0,4).map(t=>`<br><i>${esc(t)}</i>`).join('')}${lo.length>4?`<br>and ${lo.length-4} more`:''}</span></div>`:'')
    +(on.length?`<div class="dbar"><span>⚠️ ${on.length===1?'One ticked finding was':on.length+' ticked findings were'} argued against, and the card has not changed since. Posting would repeat the first version.</span>
    <button class="cl" onclick="askDoubts()">🕯️ Have SnarkGirl check</button></div>`:''); }
function askDoubts(){ const n=Object.keys(FIN.x.disputed).filter(id=>FIN.picks.has(+id)).map(id=>mon(id).name);
  closeSheet(); act('say',{to:['sg'],text:'Before I finish, check that the cards still say what we found: '+n.join(', ')+'. Tell me when they are right.'}); }
function drawPreview(){ if(!FIN.x) return; const r=FIN.x.review, box=t=>`<pre>${esc(t)}</pre>`;
  fout.innerHTML = FIN.tab==='md' ? box(FIN.x.md)
    : `<div class="hintline">The review itself</div>${box(r.body)}`
      + r.comments.map(c=>`<div class="hintline">Inline on <b>${esc(c.path)}:${c.line}</b></div>${box(c.body)}`).join(''); }
function finErr(t){ ferr.className='netbar'+(t?' bad':''); ferr.textContent=t?'🚫 '+t:''; }
async function finish(post){ if(FIN.busy) return; FIN.busy=true; finErr('');
  document.querySelectorAll('.fact button').forEach(b=>b.disabled=true);
  const x=await send1('finish',{picks:[...FIN.picks],note:fnotebox.value,post});
  FIN.busy=false; document.querySelectorAll('.fact button').forEach(b=>b.disabled=false);
  if(x.refused) return finErr(x.refused);
  closeSheet(); take(x.board); beep('loot'); T(post?'💬 Posted, and saved.':'📄 Saved.'); }
function sheet(id){ const p=P()[id]; if(!p) return; const mx=20;
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:${p.col}1a;border-color:${p.col}55">${p.ic}</div>
   <div><div class="nm" style="color:${p.col}">${p.n}</div><div class="tg3">${p.tag}</div></div>
   <span style="flex:1"></span><span class="apbar">${'◆'.repeat(p.ap)}${'◇'.repeat(Math.max(0,p.apmax-p.ap))} <b>${p.ap}</b>/${p.apmax} ${hearts(p)}</span></div>
   ${LV(p)}<div class="sg">${(p.stats||[]).map(s=>`<div><span class="k">${s[0]}</span>
    <span class="bar"><i style="width:${(+s[1]||0)/mx*100}%;background:${p.col}"></i></span>
    <span class="v" style="color:${p.col}">${s[1]}</span></div>`).join('')}</div>
   <div class="bl">${esc(p.blurb)}</div>${p.id==='hand'?'':`<div class="rl">🧠 played by ${esc(p.model||'the same model as SnarkGirl')}</div>`}${(p.read||[]).length?`<div class="rl">📖 last read ${esc(p.read.slice(0,6).join(', '))}${p.read.length>6?` and ${p.read.length-6} more`:''}</div>`:''}
   <button class="cl" onclick="closeSheet()">close</button>`;
  ov.classList.add('on'); }
/* Everyone who drinks here, on one page, and how to get one of them down here now. */
function openParty(){ const seats=S.seats||4, full=crewOf().length>=seats, best=p=>Math.max(...p.stats.map(s=>+s[1]));
  const row=c=>{ const p=(S.party||[]).find(x=>x.id===c.id&&!x.home), q=p||c, h=(S.heroes||{})[c.id], top=best(q);
    const why=S.status!=='open'?'This delve is finished.':auto()?'SnarkGirl is playing your turns.':!myTurn()?'Wait for your turn.':lastStand()?'This is the last stand.':me().ap<2?'Costs 2 AP.':'';
    return `<tr class="${p?'':'out'} ${isDown(p)?'fallen':''}"><td><span class="pi">${q.ic}</span></td>
      <td><b style="color:${q.col}">${esc(q.n)}</b><i>${p?(isDown(p)?'down':'with you'+(p.model?', '+esc(p.model):'')):'at the tavern'}</i></td>
      <td>${h?`${h.lv} <i>${esc(h.rank)}</i>`:'1 <i>Newcomer</i>'}</td>
      <td><span class="xpb"><i style="width:${h?(h.xp-h.floor)/(h.next-h.floor)*100:0}%;background:${q.col}"></i></span><i>${h?h.xp:0}/${h?h.next:50}</i></td>
      <td class="hearts">${q.hpmax===undefined?'':'♥ '+(p?p.hp+'/':'')+q.hpmax}</td><td>⚡ ${p?p.ap+'/':''}${q.apmax}</td>
      ${q.stats.map(s=>`<td class="st ${+s[1]===top?'top':''}" style="${+s[1]===top?'color:'+q.col:''}">${s[1]}</td>`).join('')}
      <td>${p?'':`<button class="tg" ${why?`disabled title="${why}"`:''} onclick="callIn('${c.id}')">🔔 call in <i>2 AP</i></button>`}</td></tr>`; };
  const L=S.regulars||[], H=me(), h=(S.heroes||{}).hand;
  document.getElementById('sheet').innerHTML=`<div class="roster">
   <div class="h"><div class="av" style="background:#2b2440;border-color:#6b5a9e">👥</div>
    <div><div class="nm" style="color:var(--gold)">Everyone</div><div class="tg3">${crewOf().length} of ${seats} seats taken${full?', so calling somebody in means sending somebody home':''}</div></div></div>
   <div class="rtab"><table><thead><tr><th></th><th></th><th>Level</th><th>EXP</th><th>HP</th><th>AP</th>${(L[0]||{stats:[]}).stats.map(s=>`<th title="${esc(((S.tavern||{}).means||{})[s[0]]||'')}">${s[0]}</th>`).join('')}<th></th></tr></thead>
    <tbody>${[...L].sort((a,b)=>crewOf().some(p=>p.id===b.id)-crewOf().some(p=>p.id===a.id)).map(row).join('')}
    <tr><td><span class="pi">${H.ic}</span></td><td><b style="color:${H.col}">You</b><i>the Hand</i></td><td>${h?`${h.lv} <i>${esc(h.rank)}</i>`:'1 <i>Newcomer</i>'}</td>
     <td><span class="xpb"><i style="width:${h?(h.xp-h.floor)/(h.next-h.floor)*100:0}%;background:${H.col}"></i></span><i>${h?h.xp:0}/${h?h.next:50}</i></td>
     <td class="hearts">${H.hpmax===undefined?'':`♥ ${H.hp}/${H.hpmax}`}</td><td>⚡ ${H.ap}/${H.apmax}</td><td colspan="8"><i>the only one who can run it, or decide</i></td></tr></tbody></table></div>
   <div class="hintline">A smaller party earns more: half as much again with one teammate, a quarter with two, a tenth with three.</div>
   <button class="cl" onclick="closeSheet()">close</button></div>`;
  ov.classList.add('on'); }
function callIn(id){ const c=S.regulars.find(x=>x.id===id), full=crewOf().length>=(S.seats||4), list=modelList(crewOf());
  const lv=(pools()[bestLevel()]||[]).map(m=>m.model), used=crewOf().map(p=>p.model), pick=lv.find(m=>!used.includes(m))??lv[0];
  document.getElementById('sheet').innerHTML=`
   <div class="h"><div class="av" style="background:${c.col}1a;border-color:${c.col}55">${c.ic}</div>
    <div><div class="nm" style="color:${c.col}">Call in ${esc(c.n)}</div><div class="tg3">2 AP · they start next round</div></div></div>
   <div class="bl" style="margin-top:10px">${esc(c.blurb)}</div>
   ${full?`<div class="exhl" style="margin-top:12px">Who goes home?</div><select id="cswap" class="csel">${crewOf().map(p=>`<option value="${p.id}" ${isDown(p)?'disabled':''}>${esc(p.n)}${isDown(p)?', down':p.hp===undefined?'':`, ♥ ${p.hp}/${p.hpmax}`}</option>`).join('')}</select>
     <div class="hintline">What they found stays. The new one takes over their wounds, so nobody walks in fresher than the one who left.</div>`:''}
   <div class="exhl" style="margin-top:12px">Played by</div><select id="cmodel" class="csel">${modelOptions(list,pick)}</select>
   <textarea id="cwhy" class="atkbox" style="min-height:52px" placeholder="What do you need them for? Optional, and they answer it first."></textarea>
   <div style="display:flex;gap:7px;margin-top:10px"><button class="cl" style="margin:0;background:var(--gold);color:#241a06;border:0;font-weight:700" onclick="sendFor('${id}')">🔔 Call them in · 2 AP</button>
    <button class="cl" style="margin:0;flex:0 0 110px" onclick="openParty()">back</button></div>`; }
async function sendFor(id){ const sw=document.getElementById('cswap');
  if(sw&&!sw.value){ T('Pick who goes home.'); return; }
  if(await act('summon',{who:id,model:modelList(crewOf())[+cmodel.value][0],swap:sw?sw.value:undefined,text:cwhy.value.trim()})) closeSheet(); }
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
function compose(a,b){
  if(!myTurn()){ clearSel(); T('The party is acting. You can raise this on your turn.'); return; }
  document.querySelectorAll('.cmp').forEach(c=>c.remove());
  dragA=a; dragB=b; paintSel();
  const F=S.files[cur]; let ln=F.lines[a].n;
  if(ln===''||ln==null){ for(let i=a;i>=0;i--){ if(F.lines[i].n!==''){ ln=F.lines[i].n; break; } } }
  const el=document.createElement('div'); el.className='cmp';
  el.innerHTML=`<div class="hd">👾 raise an issue at <b>${esc(shortOf(cur))}:${ln}</b>
    <span style="color:var(--gold);margin-left:auto">1 AP</span></div>
   <textarea id="cq" placeholder="Couldn't this cause…? Say what you think is wrong here."></textarea>
   <div class="cmhint">SnarkGirl rules on whether anything is actually there — a monster, nothing at all,
    or <i>something else you did not expect</i>. The party sees it and decides for themselves.</div>
   <div class="ft"><button class="pri needturn" onclick="postRaise(${a},${b},'${ln}')">Raise it · 1 AP</button>
   <button onclick="killCmp()">Cancel</button></div>`;
  document.getElementById('T'+b).appendChild(el);
  const t=document.getElementById('cq'); t.focus();
  t.addEventListener('keydown',e=>{ if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)) postRaise(a,b,ln);
                                    if(e.key==='Escape') killCmp(); }); }
function killCmp(){ document.querySelectorAll('.cmp').forEach(c=>c.remove()); clearSel(); }
async function postRaise(a,b,ln){ const v=document.getElementById('cq').value.trim();
  if(!v){T('Say something first.');return}
  const F=S.files[cur], snip=F.lines.slice(a,b+1).map(l=>l.c).join('\n');
  const b2=document.querySelector('.cmp .pri'); b2.disabled=true; b2.textContent='Sending…';
  // the draft goes away only once she has it
  if(await act('raise',{file:cur,line:ln,idx:b,claim:v,snip})) killCmp();
  else { b2.disabled=false; b2.textContent='Try again · 1 AP'; } }

/* ===================== chat ===================== */
let mAct=-1;
function mentionsIn(t){ const out=[]; const re=/@([a-z]+)/gi; let m;
  while((m=re.exec(t))){ if(m[1].toLowerCase()==='party'){ (S.party||[]).forEach(p=>{ if(p.id!=='hand'&&!out.includes(p.id)) out.push(p.id); }); continue; }
    const k=whoIs(m[1].toLowerCase()); if(k&&!out.includes(k)) out.push(k); }
  return out.length?out:['all']; }
function refUI(){ const v=qi.value,pos=qi.selectionStart,before=v.slice(0,pos);
  const m=/#([A-Za-z0-9._-]*)$/.exec(before), box=document.getElementById('mbox');
  if(!m){ if(!/@([a-z]*)$/i.test(before)) box.classList.remove('on'); return false; }
  const q=m[1].toLowerCase(), opts=(S.rooms||[]).filter(r=>r.short.toLowerCase().includes(q)).slice(0,7);
  if(!opts.length){ box.classList.remove('on'); return true; }
  if(mAct<0||mAct>=opts.length) mAct=0;
  box.innerHTML=opts.map((o,i)=>`<button class="mopt ${i===mAct?'on':''}" onmousedown="event.preventDefault();pickRef(${jsq(o.short)})">
    <span>▣</span>${esc(o.short)}<span class="mo2">+${o.adds}${o.n?' · '+o.n+' up':''}</span></button>`).join('')
    +'<div class="mhint">↵ or Tab to pick · then type the line number</div>';
  box.classList.add('on'); box.dataset.opts=opts.map(o=>o.short).join(','); box.dataset.mode='ref'; return true; }
function mentionUI(){ if(refUI()) return;
  const v=qi.value,pos=qi.selectionStart,before=v.slice(0,pos);
  const m=/@([a-z]*)$/i.exec(before), box=document.getElementById('mbox');
  if(!m){ box.classList.remove('on'); mAct=-1; return; }
  const q=m[1].toLowerCase();
  const opts=[['party','👥','the whole party'],...(S.party||[]).filter(p=>p.id!=='hand').map(p=>[p.id,p.ic,p.n]),['sg','🕯️','SnarkGirl']]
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

  const ok = await act(myTurn()?'say':'steer',{text:v,to,refs});
  mine.pending = false;
  mine.failed = !ok;
  if (ok) { PEND = PEND.filter(x => x !== mine); }   // the board now carries it
  dlgR(); scrollBanter(); }

/* ===================== combat beats ===================== */
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const composing = () => document.querySelector('.cmp') || ov.classList.contains('on')
                     || !!(document.activeElement||{}).value;
function shake(){ const a=document.querySelector('.app'); a.classList.add('shake');
  setTimeout(()=>a.classList.remove('shake'),400); }
function replayLast(){ const e=(S.log||[]).filter(x=>x.beat==='kill').pop();
  if(!e){ T('Nothing has been slain yet.'); return; }
  const m=mon(e.monster); if(m){ sel=m.id; board(); go(m.file,m.id); }
  BEATS.push(e); playBeats(); }
/* One at a time, and never by moving the reader to another file. When the page
   has fallen behind, it says what happened instead of acting all of it out. */
async function playBeats(){
  if(playing) return; playing=true;
  while(BEATS.length){
    try { await (BEATS.length>3 ? recap(BEATS.splice(0)) : playBeat(BEATS.shift())); } catch(e){} }
  playing=false; }
async function recap(es){
  const n=(...k)=>es.filter(e=>k.includes(e.beat)).length;
  beep(n('kill')?'kill':n('flee')?'flee':'hit');
  T('⚔️ '+[[n('kill'),'slain'],[n('flee'),'fled'],[n('hit'),'hit'],[n('ambush'),'attacked'],[n('down'),'down'],[n('chest','mimic'),'opened']]
    .filter(x=>x[0]).map(x=>x.join(' ')).join(' · '));
  await sleep(2600); }
async function playBeat(e){
  if(e.beat==='chest'){ beep('loot'); T(e.wrong?`👻 False positive caught: ${e.wrong} was wrong!`:e.icon+' A chest is open.'); await sleep(900); return; }
  const m=mon(e.monster); if(!m) return;
  if(e.beat==='mimic'){ beep('hit'); shake(); T('🧰 That chest was a mimic!'); await sleep(1200); return; }
  if(e.beat==='ambush'){ beep('hit'); shake(); T(`🗡️ ${m.name} attacks ${nameOf(e.prey).n}!`); await sleep(1200); return; }
  if(e.beat==='down'){ beep('kill'); shake(); T(e.who==='hand'?'💔 You are out of HP.':`💔 ${nameOf(e.who).n} is down.`); await sleep(1200); return; }
  // a hit is a flinch, not a cutscene - and nothing interrupts someone typing
  if(e.beat==='hit' || composing()){ beep(e.beat); if(e.beat!=='flee') shake();
    T(e.beat==='hit' ? `${e.by==='hand'?'Your 2 cents hit':nameOf(e.who).n+' hits'} ${m.name} for ${e.dmg}${e.bite?`, and takes ${e.bite}`:''}` : `${m.name}: ${stLabel(m)}`);
    await sleep(500); return; }
  const kind=e.beat;
  fx.classList.add('on'); fx.innerHTML=`<div class="vig ${kind}"></div>`;
  beep(kind);
  if(kind==='kill') shake();
  await sleep(200);
  const col = kind==='kill'?'#ff6b6b' : '#9b90b4', word = kind==='kill'?'Slain' : spectre(m)?'Spectre' : 'Fled';   // blackletter capitals are unreadable
  const who=nameOf(e.who);
  const sub = kind==='kill' ? `${who.ic} ${who.n} lands the killing blow · ${Object.keys(signersOf(m.id)).length} signed`
            : spectre(m) ? `It was never real, and ${esc(nameOf(m.caught.who).n)} had missed nothing.`
            : 'It was not a bug. No kill, no reward, and the room is empty now.';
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
  const pl=S.place; document.body.dataset.place=pl?pl.id:'';
  wherep.hidden=!pl; if(pl) wherep.innerHTML=esc(pl.ic+' '+pl.n)+trail();
  if(tavern()) return;
  document.title=`#${S.pr.number} · The Delve`;
  hp.textContent=`#${S.pr.number} ${S.pr.title} · ${S.pr.author} · +${S.pr.adds}/-${S.pr.dels}`;
  replayb.hidden=!(S.log||[]).some(e=>e.beat==='kill');
  rail(); rooms();
  if(cur) go(cur); board(); renderBag(); dlgR(); renderDM();
  // new log lines and combat beats arriving from the table
  const L=S.log||[];
  if(lastLog===null||L.length<lastLog) lastLog=L.length;          // opening the page is not news
  if(L.length>lastLog){
    const fresh=L.slice(lastLog); lastLog=L.length;
    if(fresh.some(e=>e.who!=='hand')){ if(Date.now()-lastNews>8000) beep('banter'); lastNews=Date.now(); }      // one for the lot, not one each
    BEATS.push(...fresh.filter(e=>e.beat)); playBeats(); }
  if(lastTurn==='party'&&S.turn==='hand') beep('turn');
  lastTurn=S.turn; }
function rail(){ rail_el.innerHTML=(S.party||[]).filter(p=>!p.home).map((p,i)=>{
  const n=(S.monsters||[]).filter(m=>m.by===p.id&&alive(m)).length;
  return (p.id==='hand'&&i?'<div class="railsep"></div>':'')+
   `<div class="por ${isDown(p)?'fallen':''}" data-id="${p.id}" style="background:${p.col}1a" onclick="sheet('${p.id}')" title="${p.n}">
    ${p.ic}${n?`<span class="cnt">${n}</span>`:''}
    <span class="apd" style="color:${p.col}">${'◆'.repeat(p.ap)}${'◇'.repeat(Math.max(0,p.apmax-p.ap))}</span>
    ${p.hp===undefined?'':`<span class="php" title="${p.hp} of ${p.hpmax} HP"><i style="height:${Math.max(0,p.hp/p.hpmax*100)}%" class="${p.hp<=p.hpmax/3?'low':''}"></i></span>`}
    <span class="n" style="color:${p.col}">${p.n.replace('The ','')}</span></div>`; }).join('')
  +`<button class="everyone" onclick="openParty()" title="Everyone, with their stats. Call somebody in from here." aria-label="Everyone">👥</button>`; }

let TT; function T(m){ to.textContent=m; to.classList.add('on');
  clearTimeout(TT); TT=setTimeout(()=>to.classList.remove('on'),2800); }

document.addEventListener('keydown',e=>{
  if(/^(INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
  if(e.key==='Escape') closeSheet();
});

document.addEventListener('pointerdown',()=>{ const c=ac(); if(c&&c.state==='suspended') c.resume(); },{once:true});
setInterval(presence, 5000);
setInterval(()=>{ document.querySelectorAll('.clk').forEach(c=>{ c.textContent=secs(+c.dataset.at); });
 }, 1000);
/* Stay at the newest message when anything changes size (fonts arriving, the
   strip growing), unless the reader has scrolled up to read. */
(function(){ const p=dlg, end=()=>{ if(dlgR.stick!==false) p.scrollTop=p.scrollHeight; };
  p.addEventListener('scroll',()=>{ if(p.clientHeight) dlgR.stick=p.scrollHeight-p.scrollTop-p.clientHeight<60; });
  new ResizeObserver(end).observe(p); if(document.fonts) document.fonts.ready.then(end); })();
pullState().then(events);
