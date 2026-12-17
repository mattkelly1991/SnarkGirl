/* The Delve — table logic */
const SEV={high:'#ff6b6b',med:'#e8b44a',low:'#5ad8e0'},SEVL={high:'CRITICAL',med:'MAJOR',low:'MINOR'};
const P={};DATA.party.forEach(p=>P[p.id]=p);
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const ME=P.hand;
let cur=DATA.rooms[0].f,sel=null,pins=[],pi=-1,roaming=false,round=DATA.round;
let INV=JSON.parse(localStorage.getItem('d4671_inv')||'null')||{};
Object.keys(DATA.items).forEach(k=>{if(!INV[k]&&!(JSON.parse(localStorage.getItem('d4671_spent')||'[]')).includes(k))INV[k]=JSON.parse(JSON.stringify(DATA.items[k]))});
let AP=+(localStorage.getItem('d4671_ap')||ME.ap);
let VERD=JSON.parse(localStorage.getItem('d4671_verd')||'{}');
let ENG=JSON.parse(localStorage.getItem('d4671_eng')||'{}');
let LOG=JSON.parse(localStorage.getItem('d4671_log')||'[]');
const save=()=>{localStorage.setItem('d4671_inv',JSON.stringify(INV));localStorage.setItem('d4671_ap',AP);
 localStorage.setItem('d4671_verd',JSON.stringify(VERD));localStorage.setItem('d4671_log',JSON.stringify(LOG))};
const alive=m=>m.st!=='slain'&&m.st!=='fled';
const liveM=()=>DATA.monsters.filter(m=>alive(m)&&!VERD[m.id]);

hp.textContent='#'+DATA.pr.number+' '+DATA.pr.title+' · @'+DATA.pr.author+' · +'+DATA.pr.adds+'/-'+DATA.pr.dels;

/* ---------------- DM scene + Hand actions ---------------- */
let DM={nar:'',focus:[],choices:[]};
function buildDM(){
 const up=liveM().sort((a,b)=>a.hp-b.hp);
 const mine=Object.keys(ENG).filter(k=>ENG[k]==='hand'&&DATA.monsters.find(m=>m.id==k&&alive(m)))
   .map(k=>DATA.monsters.find(m=>m.id==k));
 const slain=DATA.monsters.filter(m=>m.st==='slain').length;
 const fled=DATA.monsters.filter(m=>m.st==='fled').length;
 const weak=up.filter(m=>!ENG[m.id]&&!m.hand)[0];
 const handOnly=up.filter(m=>m.hand)[0];
 const corn=up.filter(cornered);
 const ch=[];

 corn.forEach(m=>ch.push({ic:'⚖️',t:'Call it on '+m.name,ap:0,kind:'call',mon:m.id,
  d:`[[m:${m.id}|${m.name}]] has no defence left. That is <b>not</b> the same as being a real bug — somebody has to go on record. <b>Free</b>, because saying what you believe should never cost AP.`}));
 if(mine.length){                      /* ===== IN A FIGHT ===== */
  const m=mine[0];
  ch.push({ic:'🗡️',t:'Fight '+m.name,ap:1,k:m.hand?'HAND':'',kind:'hit',mon:m.id,
   d:`[[m:${m.id}|${m.name}]] is on ${m.hp}/${m.max} HP.`+
     (m.hand?' Only a live run damages it — reading will not move the bar.':' Press the attack.')});
  ch.push({ic:'🙋',t:'Ask for help',ap:1,kind:'help',mon:m.id,
   d:'Call for a teammate. You pick who you ask — <b>they decide on their turn</b> whether to come. Asking is not ordering.'});
  ch.push({ic:'⚗️',t:'Run something',ap:1,k:'HAND',kind:'run',
   d:'Stop arguing and find out. Build it, run a test, ask npm. <b>Nobody else at this table has hands.</b>'});
  ch.push({ic:'🎒',t:'Use an item',ap:0,kind:'item',
   d:'Spend something from the pack. <b>Free</b> — drinking it should not cost you the turn it is meant to save.'});
  ch.push({ic:'🏳️',t:'Flee',ap:1,kind:'flee',mon:m.id,
   d:'Break off <b>without prejudice</b>. It stays on the board at its current HP for someone else, another day. <b>No reward</b> — you just stop paying for it.'});
  ch.push({ic:'🔥',t:'Banish it',ap:1,kind:'banish',mon:m.id,
   d:'It is <b>not worth fixing</b> and you never want to see it again. Off the board for the rest of the review. <b>No reward</b> — this is housekeeping, not a kill.'});
 } else {                              /* ===== FREE ===== */
  if(weak)ch.push({ic:'⚔️',t:'Engage '+weak.name,ap:2,kind:'eng',mon:weak.id,commit:true,
   d:`[[m:${weak.id}|${weak.name}]] is the weakest thing standing at ${weak.hp}/${weak.max} HP. Costs <b>2 AP</b> and <b>ends your turn</b> — you cannot open a fight on fumes.`});
  if(handOnly&&(!weak||handOnly.id!==weak.id))ch.push({ic:'⚔️',t:'Engage '+handOnly.name,ap:2,k:'HAND',kind:'eng',mon:handOnly.id,commit:true,
   d:`[[m:${handOnly.id}|${handOnly.name}]] can only be hurt by you. 2 AP, and it ends your turn.`});
  ch.push({ic:'🔦',t:'Scout a room yourself',ap:1,kind:'scout',
   d:'Read any file with your own eyes, then hover a line and hit <b>+</b> to raise what you find. You are the only one who can connect two rooms.'});
  ch.push({ic:'⚗️',t:'Run something',ap:1,k:'HAND',kind:'run',
   d:'Stop arguing and find out. Build it, run a test, ask npm. <b>Nobody else at this table has hands</b> — reading cannot settle a build question.'});
  ch.push({ic:'🎒',t:'Use an item',ap:0,kind:'item',
   d:'Spend something from the pack. <b>Free</b>.'});
  ch.push({ic:'⚖️',t:'Rule on a monster',ap:1,kind:'rule',
   d:'Set one aside without prejudice, or <b>banish</b> it for good. Your call alone — nobody here outranks you on what matters.'});
 }

 const bits=[];
 if(corn.length)bits.push(`<em>${corn.length} cornered</em> — out of defences, waiting on somebody to say out loud that it is a real bug.`);
 bits.push(`<em>${slain} slain</em>, ${fled} put to flight, <em>${up.length} still standing</em>.`);
 if(mine.length){const m=mine[0];
  bits.push(`You are <em>in a fight</em>: [[m:${m.id}|${m.name}]] at ${m.hp}/${m.max}`+
   (m.hand?` — and <em>nobody at this table can help you</em>, it only takes damage from a live call.`
          :` — the others may join on their own turns if they feel like it.`))}
 else if(handOnly)bits.push(`[[m:${handOnly.id}|${handOnly.name}]] is still waiting on <em>hands</em>. Nobody else can touch it.`);
 if(weak)bits.push(`[[m:${weak.id}|${weak.name}]] is the softest target left at ${weak.hp} HP.`);
 bits.push(AP>0?`You have <em>${AP} AP</em>. Spend it how you like; I am not your manager.`
                :`You are <em>out of AP</em>. End the turn and let them move.`);
 DM.nar=bits.join(' ');
 DM.focus=[...new Set(up.slice(0,3).map(m=>m.file))];
 DM.choices=ch}
function linkify(t){return t.replace(/\[\[(m|p|file):([^|\]]+)\|([^\]]+)\]\]/g,(x,k,id,lbl)=>{
 let col='#5ad8e0';
 if(k==='m'){const m=DATA.monsters.find(z=>z.id==id);col=m?(alive(m)?SEV[m.sev]:'#8a8a8a'):'#888'}
 if(k==='p')col=(P[id]||{}).col||'#888';
 return `<span class="ref r-${k}" style="color:${col}" data-k="${k}" data-id="${esc(id)}"
  onmouseenter="tipOn(event)" onmousemove="tipMove(event)" onmouseleave="tipOff()"
  onclick="refGo('${k}','${esc(id)}')">${lbl}</span>`})}

/* ---------------- tooltips ---------------- */
function hpbar(m,w){const pct=m.max?Math.round(m.hp/m.max*100):0;
 return `<span class="hpb" style="width:${w||70}px"><i style="width:${pct}%;background:${alive(m)?SEV[m.sev]:'#666'}"></i></span>`}
function tipOn(e){const el=e.currentTarget,k=el.dataset.k,id=el.dataset.id;let h='';
 if(k==='m'){const m=DATA.monsters.find(z=>z.id==id);if(!m)return;h=mTip(m)}
 else if(k==='p'){const p=P[id];if(!p)return;
  const n=DATA.monsters.filter(z=>z.by===id&&alive(z)).length;
  h=`<div class="th2"><span style="font-size:19px">${p.ic}</span><span class="ti" style="color:${p.col}">${p.n}
   <span style="font-weight:400;font-size:10px;color:#6a5f84"> · ${p.tag}</span></span></div>
   <div class="wy">${p.blurb}</div><div class="ev2">${p.stats.map(s=>s[0]+' '+s[1]).join('   ')}</div>
   <div class="mt"><span>⚡ AP ${p.ap}/${p.apmax}</span><span>· 🎲 ${p.roll}</span><span>· ${n} still breathing</span></div>
   <div class="go2">click for their sheet</div>`}
 else{const r=DATA.rooms.find(z=>z.f===id);if(!r)return;
  h=`<div class="th2"><span class="ti">▣ ${r.short}</span></div><div class="wy">+${r.adds} / -${r.dels}${r.n?` · ${r.n} monster${r.n===1?'':'s'} here`:' · clear'}</div><div class="go2">click to open</div>`}
 tip.innerHTML=h;tip.classList.add('on');tipMove(e)}
function mTip(m){const p=P[m.by],col=alive(m)?SEV[m.sev]:'#8a8a8a';
 return `<div class="th2"><span class="sv2" style="background:${col}22;color:${col}">${stLabel(m)}</span>
  <span class="ti">${m.name}</span></div>
  <div class="wy" style="margin-bottom:6px;color:#ece6f5;font-weight:600">${m.ttl}</div>
  <div class="mt" style="margin:0 0 7px"><span>${hpbar(m,96)}</span><span>${m.hp}/${m.max} HP</span>
   <span style="color:${p.col}">· ${p.ic} drawn by ${p.n}</span></div>
  <div class="wy">${m.why}</div><div class="ev2">${esc(m.ev)}</div>
  ${m.hand?'<div class="go2" style="color:#ff9f45">✋ immune to reading — only a live run damages it</div>':''}
  <div class="go2">click to open it in the code</div>`}
function tipMove(e){const w=tip.offsetWidth,hh=tip.offsetHeight;
 let x=e.clientX+16,y=e.clientY+16;
 if(x+w>innerWidth-10)x=e.clientX-w-16; if(y+hh>innerHeight-10)y=e.clientY-hh-16;
 tip.style.left=Math.max(8,x)+'px';tip.style.top=Math.max(8,y)+'px'}
function tipOff(){tip.classList.remove('on')}
function refGo(k,id){tipOff();
 if(k==='m'){const m=DATA.monsters.find(z=>z.id==id);if(!m)return;
  pane('mon');sel=m.id;board();go(m.file,m.id);
  setTimeout(()=>{const c=document.querySelector('#board .fc.sel');if(c)c.scrollIntoView({block:'center'})},60)}
 else if(k==='p')sheet(id); else go(id)}
function stLabel(m){return m.st==='slain'?'SLAIN':m.st==='fled'?'FLED':cornered(m)?'CORNERED':m.prov?'UNVERIFIED':SEVL[m.sev]}

/* ---------------- rail / rooms / code ---------------- */
function rail_(){rail.innerHTML=DATA.party.map((p,i)=>{
 const n=DATA.monsters.filter(m=>m.by===p.id&&alive(m)).length;
 const ap=p.id==='hand'?AP:p.ap;
 return (i===3?'<div class="railsep"></div>':'')+
 `<div class="por" data-id="${p.id}" style="background:${p.col}1a" onclick="sheet('${p.id}')" title="${p.n}">
  ${p.ic}${n?`<span class="cnt">${n}</span>`:''}
  <span class="apd" style="color:${p.col}">${'◆'.repeat(ap)}${'◇'.repeat(Math.max(0,(p.id==='hand'?ME.apmax:p.apmax)-ap))}</span>
  <span class="n" style="color:${p.col}">${p.n}</span></div>`}).join('')}
tabs.innerHTML=DATA.rooms.map(r=>`<div class="tab" data-f="${r.f}" onclick="go('${r.f}')">${r.short}${r.n?`<span class="b">${r.n}</span>`:''}</div>`).join('');

function go(f,fid){cur=f;
 document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('on',t.dataset.f===f));
 const F=DATA.files[f],R=DATA.rooms.find(r=>r.f===f);
 vp.textContent=f;vs.textContent='+'+R.adds+' / -'+R.dels+'  ·  '+R.n+' monster'+(R.n===1?'':'s');
 pins=[];DATA.monsters.filter(m=>m.file===f&&m.line!==null).forEach(m=>pins.push(m.line));pins.sort((a,b)=>a-b);pi=-1;
 code.innerHTML=F.lines.map((L,i)=>`<div class="lw"><div class="ln ${L.t}" id="L${i}" data-i="${i}">
   <span class="g"></span><span class="n"><span class="plus" onclick="event.stopPropagation();compose(${i},${i})" title="raise an issue on this line">+</span>${L.n}</span>
   <span class="c">${esc(L.c)||' '}</span></div><div class="th" id="T${i}"></div></div>`).join('');
 wireDrag();renderAnno();
 if(fid!==undefined){const m=DATA.monsters.find(z=>z.id===fid);if(m&&m.line!==null)flash(m.line)}}
function flash(i){const el=document.getElementById('L'+i);if(!el)return;
 el.scrollIntoView({block:'center',behavior:'smooth'});
 el.classList.remove('flash');void el.offsetWidth;el.classList.add('flash')}
function jumpPin(d){if(!pins.length){T('Nothing in this room.');return}
 pi=(pi+d+pins.length)%pins.length;flash(pins[pi])}

function renderAnno(){
 code.querySelectorAll('.th').forEach(t=>[...t.children].forEach(c=>{if(!c.classList.contains('cmp'))c.remove()}));
 const fb=code.querySelector('.filebar');if(fb)fb.remove();
 DATA.monsters.filter(m=>m.file===cur&&m.line!==null).forEach(m=>{
  const host=document.getElementById('T'+m.line);if(!host)return;
  const p=P[m.by],col=alive(m)?SEV[m.sev]:'#8a8a8a',vd=VERD[m.id];
  const d=document.createElement('div');
  d.className='fnote '+m.st+' '+(vd?vd.v+' ':'')+(sel===m.id?'open':'');
  d.style.borderLeftColor=col;
  d.onclick=e=>{if(e.target.tagName!=='BUTTON')d.classList.toggle('open')};
  d.innerHTML=`<div class="r1"><div class="av" style="background:${p.col}1a">${p.ic}</div>
   <div class="ttl"><span class="mn" style="color:${col}">${m.name}</span> — ${m.ttl}</div>
   ${vd?`<div class="vch ${vd.v==='banished'?'s':'d'}">${vd.v==='banished'?'BANISHED':'SET ASIDE'}</div>`:''}
   <div class="sv" style="background:${col}22;color:${col}">${stLabel(m)}</div></div>
   <div class="meta">${hpbar(m)}<span>${m.hp}/${m.max} HP</span>
    <span style="color:${p.col}">· drawn by ${p.n}</span>
    ${ENG[m.id]&&alive(m)?`<span style="color:#ff6b6b">· ⚔️ engaged by ${P[ENG[m.id]].n}</span>`:''}
    ${m.hand?'<span style="color:#ff9f45">· ✋ only a live run damages it</span>':''}
    ${m.loot&&m.st==='slain'?`<span style="color:#e8b44a">· dropped ${INVNAME(m.loot)}</span>`:''}
    <span style="opacity:.6">· click to expand</span></div>
   <div class="body"><div class="why">${m.why}</div><div class="ev">${esc(m.ev)}</div>
   ${m.log&&m.log.length?`<div class="cbl">${m.log.map(l=>`<div><b style="color:${P[l[0]].col}">${P[l[0]].ic} ${P[l[0]].n}</b> ${esc(l[1])}</div>`).join('')}</div>`:''}
   ${boutsOf(m.id).length?`<div class="bouts inl">${boutsOf(m.id).map(b=>`
     <div class="bt you"><b>✋ You</b> ${esc(b.claim)}</div>
     ${b.defence?`<div class="bt mon" style="border-color:${col}55"><b style="color:${col}">👾 ${m.name}</b> ${esc(b.defence)}
       <span class="res ${b.dmg>0?'hit':'miss'}">${b.dmg>0?'−'+b.dmg+' HP':'held'}</span></div>`
      :`<div class="bt pend2">👾 ${m.name} is composing an answer…</div>`}`).join('')}</div>`:''}
   <div class="btns">${cornered(m)?`<button class="callb" onclick="event.stopPropagation();callPanel(${m.id})">⚖️ call it — is this really a bug?</button>`:''}
   ${alive(m)&&!cornered(m)?(ENG[m.id]==='hand'
     ?`<button onclick="event.stopPropagation();openAttack(${m.id})">🗡️ press the argument <i>1 AP</i></button>`
     :`<button onclick="event.stopPropagation();engage(${m.id})">⚔️ engage <i>2 AP · ends turn</i></button>`):''}
   <button onclick="event.stopPropagation();askHere(${m.id})">💬 ask ${p.n}</button>
   ${vd?`<button onclick="event.stopPropagation();restoreF(${m.id})">↩ reinstate</button>`
     :`<button onclick="event.stopPropagation();dismissMenu(event,${m.id})">⚖️ rule…</button>`}</div></div>`;
  host.appendChild(d);
  const ln=document.getElementById('L'+m.line);
  if(ln){const g=ln.querySelector('.g');g.textContent=alive(m)?'👾':(m.st==='slain'?'💀':'🌫️');
   g.style.background=col+'22'}});
 const loose=DATA.monsters.filter(m=>m.file===cur&&m.line===null);
 if(loose.length){const b=document.createElement('div');b.className='filebar';
  b.innerHTML=loose.map(m=>`<b>${P[m.by].ic} ${m.name}</b> — ${m.ttl}`).join('<br>')+
   `<br><span style="opacity:.6">(about code this PR didn't change, so it has no line in the diff)</span>`;
  code.insertBefore(b,code.firstChild)}
 TH.filter(t=>t.file===cur).forEach(t=>{
  const host=document.getElementById('T'+t.b);if(!host)return;
  const who=t.to==='party'?{ic:'👥',n:'the party'}:P[t.to];
  const d=document.createElement('div');d.className='thb';
  d.innerHTML=`<div class="qt">✋ ${esc(t.q)}</div><div class="meta">
   <span style="color:var(--gold)">→ ${who.ic} ${who.n}</span>
   <span>${t.file.split('/').pop()}:${t.la}${t.a!==t.b?'–'+t.lb:''}</span>
   <span style="color:var(--cy)">⏳ ${t.st}</span>
   <button class="rm" onclick="dropTH(${t.id})">remove</button></div>`;
  host.appendChild(d);
  const ln=document.getElementById('L'+t.b);
  if(ln){const g=ln.querySelector('.g');if(!g.textContent.trim())g.textContent='💬'}});
 qn.textContent=TH.length?TH.length+' pinned':''}
const INVNAME=k=>(DATA.items[k]?DATA.items[k].ic+' '+DATA.items[k].n:k);

/* ---------------- monsters pane ---------------- */
function board(){
 const L=liveM().length;
 bc.textContent=L+' up';
 const ban=DATA.monsters.filter(m=>VERD[m.id]&&VERD[m.id].v==='banished');
 const order=[...DATA.monsters].filter(m=>!(VERD[m.id]&&VERD[m.id].v==='banished'))
   .sort((a,b)=>(alive(b)-alive(a))||(a.hp-b.hp));
 document.getElementById('board').innerHTML=order.map(m=>{
  const p=P[m.by],col=alive(m)?SEV[m.sev]:'#8a8a8a',vd=VERD[m.id];
  return `<div class="fc ${m.st} ${vd?vd.v:''} ${sel===m.id?'sel':''}"
   style="border-left-color:${col}" onclick="refGo('m',${m.id})">
   <div class="r1"><span class="sev" style="background:${col}"></span>
   <span class="ttl"><span class="mn" style="color:${col}">${m.name}</span><br><span class="sub">${m.ttl}</span></span></div>
   <div class="r2">${hpbar(m,56)}<span>${m.hp}/${m.max}</span>
   <span class="chip" style="background:${p.col}22;color:${p.col}">${p.ic}</span>
   ${ENG[m.id]&&alive(m)?'<span class="chip" style="background:#3a1a1a;color:#ff8f8f">⚔️ engaged</span>':''}
   ${m.hand?'<span class="chip" style="background:#3a2d15;color:#e8b44a">✋only you</span>':''}
   ${m.prov?'<span class="chip" style="background:#2a2338;color:#c9a6ff">👾 yours · awaiting her ruling</span>':''}
   ${cornered(m)?'<span class="chip corn">⚖️ cornered · needs a call</span>':''}
   ${m.st==='slain'?`<span class="chip" style="background:#1d3326;color:#7ddb8f">💀 slain · ${Object.keys(signers(m.id)).length} signed</span>`:''}
   ${m.st==='fled'?'<span class="chip" style="background:#262033;color:#9b90b4">🌫️ fled · no loss</span>':''}
   ${vd?`<span class="vch d">SET ASIDE</span>`:''}</div></div>`}).join('')
 +(ban.length?`<div class="banbox" onclick="this.classList.toggle('open')">
   🔥 <b>${ban.length} banished</b> — not worth fixing<span style="float:right;opacity:.6">show</span>
   <div class="banlist">${ban.map(m=>`<div>${m.name} — <i>${esc(VERD[m.id].note||'no reason given')}</i>
    <button onclick="event.stopPropagation();restoreF(${m.id})">unbanish</button></div>`).join('')}</div></div>`:'')}

/* ---------------- items ---------------- */
function renderBag(){
 const ks=Object.keys(INV);gc.textContent=ks.length||'';
 document.getElementById('bag').innerHTML=ks.length?ks.map(k=>{const it=INV[k];
  return `<div class="item ${it.equipped?'eq':''}">
   <div class="ii">${it.ic}</div><div class="ib">
   <div class="iname">${it.n}${it.qty>1?` ×${it.qty}`:''}${it.equipped?'<span class="eqt">EQUIPPED</span>':''}</div>
   <div class="iuse">${it.use}</div>
   <div class="ifrom">dropped by ${it.from}</div></div>
   ${it.kind==='accessory'?'':`<span class="iq">free to use</span>`}</div>`}).join('')
  :`<div class="empty2">Pack is empty. Monsters drop loot when they are <b>slain</b> — not when they flee.</div>`}
let BUFF=JSON.parse(localStorage.getItem('d4671_buff')||'{}');
function openPack(){
 const usable=Object.keys(INV).filter(k=>INV[k].kind!=='accessory');
 if(!usable.length){T('🎒 Nothing usable in the pack.');pane('bag');return}
 document.getElementById('sheet').innerHTML=`
  <div class="h"><div class="av" style="background:#3a2d15;border-color:#5c4820">🎒</div>
   <div><div class="nm" style="color:var(--gold)">The Pack</div>
   <div class="tg3">free action — you are on ${AP}/${ME.apmax} AP</div></div></div>
  <div style="margin-top:14px">${usable.map(k=>{const it=INV[k];
   return `<button class="pick" onclick="useItem('${k}')">
    <span class="pi">${it.ic}</span><span class="pb"><b>${it.n}${it.qty>1?' ×'+it.qty:''}</b>
    <i>${it.use}</i></span><span class="pap">free</span></button>`}).join('')}</div>
  <button class="cl" onclick="closeSheet()">never mind</button>`;
 ov.classList.add('on')}
async function useItem(k){const it=INV[k];if(!it)return;
 closeSheet();
 if(!myTurn()){T('Not your turn.');return}
 let effect='';
 if(k==='p_wind'){AP=Math.min(ME.apmax,AP+2);effect=`+2 AP — you are on ${AP}/${ME.apmax}`}
 else if(k==='p_sip'){BUFF.sip=true;effect='Your next read returns the whole file. No truncated tails.'}
 else if(k==='k_cross'){BUFF.cross=true;effect='Your next cross-branch read is free — no AP.'}
 else effect='Used.';
 if(--it.qty<=0){delete INV[k];const sp=JSON.parse(localStorage.getItem('d4671_spent')||'[]');
  sp.push(k);localStorage.setItem('d4671_spent',JSON.stringify(sp))}
 localStorage.setItem('d4671_buff',JSON.stringify(BUFF));save();
 renderBag();rail_();renderDM();
 msgs.push({dmact:it.ic+' Used '+it.n+' — '+effect,ic:it.ic});dlgR();
 post({kind:'item',item:k,name:it.n,effect});
 fx.classList.add('on');
 fx.innerHTML=`<div class="vig" style="background:radial-gradient(ellipse at center,transparent 45%,#e8b44a33 100%);animation:vg .9s"></div>
  <div class="lootcard" style="top:46%;animation:lootin .35s forwards">
   <div class="li">${it.ic}</div><div><div class="lt" style="color:var(--gr)">item used</div>
   <div class="ln2">${it.n}</div><div class="lu" style="color:#b8f2c6">${effect}</div></div></div>`;
 await sleep(2100);fx.classList.remove('on');fx.innerHTML=''}

/* ---------------- AP / turn ---------------- */
function spend(n,label){
 if(AP<n){T('⚡ Out of AP. End your turn and they move.');return false}
 AP-=n;save();rail_();renderDM();
 if(AP===0){T('⚡ Last AP spent — turn over.');setTimeout(()=>endTurn(true),700)}
 return true}
function endTurn(auto,why){
 LOG.push({r:round,ap:AP});round++;AP=Math.min(ME.apmax,AP+1);save();
 post({kind:'endturn',round,auto:!!auto,why:why||''});
 msgs.push({dmact:(why?'Turn ended — '+why+'. ':(auto?'Ran out of AP — ':''))+'Round '+round+'.',ic:'🏁'});
 dlgR();rail_();renderDM();T('🏁 Turn ended. Round '+round+' — you regain 1 AP.')}

/* ---------------- line composer (unchanged shape) ---------------- */
let dragA=null,dragB=null,dragging=false,cTarget='party';
function wireDrag(){code.querySelectorAll('.ln .n').forEach(n=>{
 const i=+n.parentElement.dataset.i;
 n.addEventListener('mousedown',e=>{if(e.target.classList.contains('plus'))return;
  dragging=true;dragA=dragB=i;paintSel();e.preventDefault()});
 n.addEventListener('mouseenter',()=>{if(dragging){dragB=i;paintSel()}})})}
document.addEventListener('mouseup',()=>{if(!dragging)return;dragging=false;
 if(dragA!==null&&dragA!==dragB)compose(Math.min(dragA,dragB),Math.max(dragA,dragB))});
function paintSel(){const a=Math.min(dragA,dragB),b=Math.max(dragA,dragB);
 code.querySelectorAll('.ln').forEach(l=>{const i=+l.dataset.i;l.classList.toggle('selr',i>=a&&i<=b)})}
function clearSel(){code.querySelectorAll('.ln').forEach(l=>l.classList.remove('selr'));dragA=dragB=null}
function compose(a,b){document.querySelectorAll('.cmp').forEach(c=>c.remove());
 dragA=a;dragB=b;paintSel();
 const F=DATA.files[cur],la=F.lines[a].n,lb=F.lines[b].n;
 const el=document.createElement('div');el.className='cmp';
 el.innerHTML=`<div class="hd">👾 raise an issue at
   <b>${cur.split('/').pop()}:${la}${a!==b?'–'+lb:''}</b>
   <span style="color:var(--gold);margin-left:auto">1 AP</span></div>
  <textarea id="cq" placeholder="Couldn't this cause…? Say what you think is wrong here."></textarea>
  <div class="cmhint">SnarkGirl rules on whether anything is actually there — a monster, nothing at all,
   or <i>something else you did not expect</i>. The party sees it and decides for themselves whether to take up the fight.</div>
  <div class="ft"><button class="pri" onclick="postQ(${a},${b})">Raise it · 1 AP</button><button onclick="killCmp()">Cancel</button></div>`;
 document.getElementById('T'+b).appendChild(el);
 const ta=document.getElementById('cq');ta.focus();
 ta.addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey))postQ(a,b);if(e.key==='Escape')killCmp()});
 el.scrollIntoView({block:'center',behavior:'smooth'})}
function pickT(b){cTarget=b.dataset.t;b.parentElement.querySelectorAll('button').forEach(x=>x.classList.remove('on'));b.classList.add('on')}
function killCmp(){document.querySelectorAll('.cmp').forEach(c=>c.remove());clearSel()}
let TH=JSON.parse(localStorage.getItem('d4671_th')||'[]');
const saveTH=()=>localStorage.setItem('d4671_th',JSON.stringify(TH));
function postQ(a,b){const v=document.getElementById('cq').value.trim();if(!v){T('Say something first.');return}
 if(!myTurn()){T('Not your turn — use the steer line.');return}
 if(!spend(1))return;
 killCmp();raiseIssue(a,b,v);return;
 const F=DATA.files[cur],snip=F.lines.slice(a,b+1).map(l=>l.c).join('\n');
 TH.push({id:Date.now(),file:cur,a,b,la:F.lines[a].n,lb:F.lines[b].n,snip,q:v,to:cTarget,st:'sent'});
 saveTH();killCmp();renderAnno();
 msgs.push({q:v,to:cTarget==='party'?'oracle':cTarget,anchor:cur.split('/').pop()+':'+F.lines[a].n});dlgR();
 post({kind:'raise',to:'party',text:v,file:cur,line:F.lines[a].n,snip});
 T('🧭 Nudge sent — 1 AP')}
function dropTH(id){TH=TH.filter(t=>t.id!==id);saveTH();renderAnno()}
function askHere(id){const m=DATA.monsters.find(z=>z.id===id);
 if(m.file!==cur)go(m.file);
 const ln=m.line!==null?m.line:0;compose(ln,ln);
 setTimeout(()=>{const b=ct.querySelector(`[data-t="${m.by}"]`);if(b)pickT(b);
  const ta=document.getElementById('cq');if(ta){ta.value=`About ${m.name} — `;ta.focus();
  ta.setSelectionRange(ta.value.length,ta.value.length)}},60)}


function raiseIssue(a,b,text){
 const F=DATA.files[cur],snip=F.lines.slice(a,b+1).map(l=>l.c).join('\n');
 const id=9000+MINE.length;
 const m={id,by:'hand',sev:'med',file:cur,anchor:null,line:b,no:F.lines[b].n,prov:true,
  name:'Something in '+cur.split('/').pop(),
  hp:3,max:3,st:'lurking',ttl:text.slice(0,140),
  why:'You raised this. SnarkGirl has not ruled yet on whether anything is actually here.',
  ev:snip,log:[['hand','I think there is something here.',0]]};
 MINE.push(m);saveMine();DATA.monsters.push(m);
 post({kind:'raise',file:cur,line:ln,lineTo:F.lines[b].n||ln,claim:text,snip,id,deleted:F.lines[a].t==='del'});
 msgs.push({dmact:'👾 Raised an issue at '+cur.split('/').pop()+':'+ln+' — "'+text.slice(0,70)+'"',ic:'👾'});
 dlgR();board();renderAnno();pane('mon');
 T('👾 Raised at '+cur.split('/').pop()+':'+ln+'. She is looking.')}

/* ---------------- rulings ---------------- */
function dismissMenu(ev,id){document.querySelectorAll('.menu').forEach(m=>m.remove());
 const m=DATA.monsters.find(z=>z.id===id);
 const el=document.createElement('div');el.className='menu';
 el.innerHTML=`<button onclick="dismissF(${id},false)">⚖️ Dismiss <b>without</b> prejudice <i>1 AP</i>
   <i>Not this review. ${P[m.by].n} may raise it again with new evidence.</i></button><hr>
  <button onclick="dismissF(${id},true)">🔨 Strike <b>with</b> prejudice <i>1 AP</i>
   <i>Struck from the record. Logged as your ruling, not theirs.</i></button>`;
 document.body.appendChild(el);
 const r=ev.currentTarget.getBoundingClientRect();
 el.style.left=Math.min(r.left,innerWidth-300)+'px';
 el.style.top=Math.min(r.bottom+5,innerHeight-el.offsetHeight-10)+'px';
 setTimeout(()=>document.addEventListener('click',closeMenu,{once:true}),0)}
function closeMenu(){document.querySelectorAll('.menu').forEach(m=>m.remove())}
function dismissF(id,prej){closeMenu();
 if(!myTurn()){T('Not your turn.');return}
 const note=prompt('Set aside without prejudice — what would bring it back?','');
 if(note===null)return;
 if(!spend(1))return;
 VERD[id]={v:'aside',note:note.trim()};save();
 board();renderAnno();renderDM();
 post({kind:'ruling',monster:id,verdict:'aside',note:note.trim()});
 T('⚖️ Set aside. It can come back with new evidence.')}
function restoreF(id){delete VERD[id];save();board();renderAnno();
 post({kind:'ruling',monster:id,verdict:'reinstated'});T('↩ Reinstated.')}

/* ---------------- banter ---------------- */
let msgs=DATA.turns.map(t=>({who:t.who,rm:t.room,one:t.one,say:t.say,rd:t.rd}));
function dlgR(){renderDM();
 qn2.textContent=msgs.filter(m=>m.q).length||'';
 dlg.innerHTML=msgs.map((m,i)=>{
  if(m.q){const tos=Array.isArray(m.to)?m.to:[m.to||'all'];
   const lbl=m.steer?'interjecting → 🕯️ SnarkGirl'
     :'→ '+tos.map(k=>{const p=nameOf(k);return p?p.ic+' '+p.n:k}).join(', ');
   return `<div class="msg"><div class="av" style="background:#3a2d15">✋</div><div class="bd">
   <div class="nm" style="color:#ff9f45">You <span style="font-weight:400;opacity:.75">${lbl}</span></div>
   <div class="tx">${chipRefs(chipMentions(m.q))}</div><div class="rm" style="color:#e8b44a">sent${m.anchor?' · 📍 '+m.anchor:''}</div></div></div>`}
  if(m.dmact)return `<div class="msg"><div class="av" style="background:#3a2d15">${m.ic}</div><div class="bd">
   <div class="nm" style="color:#ff9f45">You</div><div class="tx">${esc(m.dmact)}</div></div></div>`;
  const p=P[m.who]||{ic:'?',n:m.who,col:'#888'};const open=i===msgs.length-1;
  return `<div class="msg"><div class="av" style="background:${p.col}1a">${p.ic}</div><div class="bd">
   <div class="nm" style="color:${p.col}">${p.n} <span class="rm">R${m.rd} · ${m.rm||''}</span></div>
   <div class="tx">${chipRefs(esc(m.one))}</div>
   <div class="tx it" id="S${i}" style="display:${open?'block':'none'}">“${esc(m.say)}”</div>
   <div class="more" onclick="const s=document.getElementById('S${i}');s.style.display=s.style.display==='none'?'block':'none'">▾ what they said</div>
   </div></div>`}).join('');
 scrollBanter()}
function pane(p){document.querySelectorAll('.rt').forEach(b=>b.classList.toggle('on',b.dataset.p===p));
 document.querySelectorAll('.pane').forEach(d=>d.classList.toggle('on',d.id==='p-'+p))}

/* ---------------- DM render ---------------- */
function renderDM(){
 buildDM();
 const mine=myTurn();
 dmhead.innerHTML=`<div class="dmc"><div class="h"><div class="av">🕯️</div>
  <div><div class="nm">SnarkGirl</div><div class="tg2">dungeon master</div></div>
  <span style="flex:1"></span>
  <span class="apbar" title="action points">${'◆'.repeat(AP)}${'◇'.repeat(ME.apmax-AP)} <b>${AP}</b>/${ME.apmax} AP</span>
  <span class="tg2" style="color:var(--gold)">ROUND ${round}</span></div>
  <div class="nar">${linkify(DM.nar)}</div>
  <div class="fx">👁️ in play:${DM.focus.map(f=>`<b>${f.split('/').pop()}</b>`).join('')}</div></div>`;
 hotwrap.innerHTML=DM.choices.map((x,i)=>`<button class="opt ${AP<x.ap?'broke':''}" onclick="act(${i})"
   onmouseenter="optTip(event,${i})" onmousemove="tipMove(event)" onmouseleave="tipOff()">
  <div class="top"><span class="num">${i+1}</span><span class="ic">${x.ic}</span>
   <span class="apc">${'◆'.repeat(x.ap)}</span>${x.k?`<span class="k">${x.k}</span>`:''}</div>
  <div class="t">${x.t}</div></button>`).join('')+
 `<button class="opt end" onclick="endTurn()" onmouseenter="optTip(event,-1)"
   onmousemove="tipMove(event)" onmouseleave="tipOff()">
  <div class="top"><span class="num">${DM.choices.length+1}</span><span class="ic">🏁</span>
   <span class="apc" style="color:#6a5f84">free</span></div>
  <div class="t">End my turn</div></button>`;
 renderTurn()}
function optTip(e,i){
 const x=i<0?{ic:'🏁',t:'End my turn',ap:0,d:`Hand it to them. You keep your ${AP} unspent AP and gain 1 at the top of the next round, up to ${ME.apmax}.`}:DM.choices[i];
 tip.innerHTML=`<div class="th2"><span style="font-size:17px">${x.ic}</span><span class="ti">${x.t}</span>
  ${x.ap?`<span class="sv2" style="background:#3a2d15;color:#e8b44a">${x.ap} AP</span>`:''}</div>
  <div class="wy">${linkify(x.d)}</div>
  <div class="go2">${i<0?'press '+(DM.choices.length+1):'press '+(i+1)}${AP<(x.ap||0)?' · not enough AP':''}</div>`;
 tip.classList.add('on');tipMove(e)}
function applyFocus(on){document.querySelectorAll('.tab').forEach(t=>{
 const f=DM.focus.includes(t.dataset.f);t.classList.toggle('dim',on&&!f);t.classList.toggle('fx',on&&f)})}

function act(i){if(!myTurn()){T('Not your turn — but you can still steer her.');qi.focus();return}
 const x=DM.choices[i];if(!x)return;
 if(AP<x.ap){T('⚡ Not enough AP for that.');return}
 if(x.kind==='call'){callPanel(x.mon);return}
 if(x.kind==='eng'){engage(x.mon);return}
 if(x.kind==='hit'){openAttack(x.mon);return}
 if(x.kind==='help'){askHelp(x.mon);return}
 if(x.kind==='flee'){doFlee(x.mon);return}
 if(x.kind==='banish'){doBanish(x.mon);return}
 if(x.kind==='run'){openRun();return}
 if(x.kind==='item'){openPack();return}
 if(x.kind==='rule'){T('⚖️ Open a monster and hit ⚖️ rule…');pane('mon');return}
 if(x.kind==='scout'){T('🔦 Pick any room tab — roaming unlocked.');roaming=true;applyFocus(false)}
 if(!spend(x.ap))return;
 msgs.push({dmact:x.ic+' '+x.t,ic:x.ic});dlgR();
 post({kind:'action',n:i+1,label:x.t,detail:x.d,ap:x.ap});
 T(x.ic+' '+x.t+' — '+x.ap+' AP')}
function askHelp(id){const m=DATA.monsters.find(z=>z.id===id);
 document.getElementById('sheet').innerHTML=`
  <div class="h"><div class="av" style="background:#17323a;border-color:var(--cy)">🙋</div>
   <div><div class="nm" style="color:var(--cy)">Call for help</div>
   <div class="tg3">against ${m.name} · 1 AP · they answer on their own turn</div></div></div>
  <div style="margin-top:14px">${DATA.party.filter(p=>p.id!=='hand').map(p=>{
   const can=!m.hand;
   return `<button class="pick" ${can?`onclick="sendHelp('${p.id}',${id})"`:'disabled style="opacity:.45;cursor:not-allowed"'}>
    <span class="pi">${p.ic}</span><span class="pb"><b style="color:${p.col}">${p.n}</b>
    <i>${can?p.blurb:'Cannot land a single point on this one — it only takes damage from a live run.'}</i></span>
    <span class="pap">⚡${p.ap}</span></button>`}).join('')}</div>
  ${m.hand?'<div class="bl" style="color:#e8b44a;margin-top:6px">✋ This monster is yours alone. Nobody can help — asking would just waste the AP.</div>':''}
  <button class="cl" onclick="closeSheet()">never mind</button>`;
 ov.classList.add('on')}
function sendHelp(who,id){closeSheet();
 if(!spend(1))return;const m=DATA.monsters.find(z=>z.id===id);
 msgs.push({dmact:'🙋 Asked '+P[who].n+' for help against '+m.name,ic:'🙋'});dlgR();
 post({kind:'help',to:who,monster:id,name:m.name});
 T('🙋 Asked '+P[who].n+'. They decide on their turn.')}
function doFlee(id){if(!myTurn()){T("Not your turn.");return}
 if(!spend(1))return;const m=DATA.monsters.find(z=>z.id===id);
 delete ENG[id];localStorage.setItem("d4671_eng",JSON.stringify(ENG));
 save();board();renderAnno();renderDM();
 msgs.push({dmact:"\u{1F3F3}\uFE0F Fled "+m.name+" — it stays on the board at "+m.hp+" HP",ic:"\u{1F3F3}\uFE0F"});dlgR();
 post({kind:"flee",monster:id,name:m.name});
 T("\u{1F3F3}\uFE0F Out of the fight. It keeps its "+m.hp+" HP. No reward, no loss.")}
function doBanish(id){closeMenu();if(!myTurn()){T("Not your turn.");return}
 const m=DATA.monsters.find(z=>z.id===id);
 const note=prompt("Banish "+m.name+" — why is this not worth fixing?","");
 if(note===null)return;
 if(!spend(1))return;
 delete ENG[id];localStorage.setItem("d4671_eng",JSON.stringify(ENG));
 VERD[id]={v:"banished",note:note.trim()};save();
 board();renderAnno();renderDM();
 msgs.push({dmact:"\u{1F525} Banished "+m.name,ic:"\u{1F525}"});dlgR();
 post({kind:"banish",monster:id,name:m.name,note:note.trim()});
 T("\u{1F525} Banished. No loot — that was not a kill.")}
function strike(id){if(!myTurn()){T('Not your turn.');return}
 const m=DATA.monsters.find(z=>z.id===id);
 if(!alive(m)){T('💀 Already down.');return}
 if(!spend(1))return;
 msgs.push({dmact:'🗡️ Struck at '+m.name,ic:'🗡️'});dlgR();
 post({kind:'strike',monster:id,name:m.name,file:m.file,by:'hand'});
 T('🗡️ Swinging at '+m.name+' — 1 AP')}
function disengage(id){if(!myTurn()){T('Not your turn.');return}
 if(!spend(1))return;const m=DATA.monsters.find(z=>z.id===id);
 delete ENG[id];localStorage.setItem('d4671_eng',JSON.stringify(ENG));
 msgs.push({dmact:'🚶 Disengaged from '+m.name,ic:'🚶'});dlgR();
 board();renderAnno();post({kind:'disengage',monster:id});T('🚶 Out of the fight. 1 AP.')}
function engage(id){if(!myTurn()){T('Not your turn.');return}
 const m=DATA.monsters.find(z=>z.id===id);
 if(!alive(m)){T(m.st==='slain'?'💀 Already dead. Save your AP.':'🌫️ It already fled. Nothing to hit.');return}
 const already=Object.keys(ENG).find(k=>ENG[k]==='hand'&&alive(DATA.monsters.find(z=>z.id==k)));
 if(already){T('⚔️ You are already fighting '+DATA.monsters.find(z=>z.id==already).name+'. Finish it or flee.');return}
 if(AP<2){T('⚡ Opening a fight costs 2 AP — you have '+AP+'. End the turn.');return}
 AP-=2;ENG[id]='hand';localStorage.setItem('d4671_eng',JSON.stringify(ENG));save();
 msgs.push({dmact:'⚔️ Engaged '+m.name+' — committing the rest of the turn to it',ic:'⚔️'});
 post({kind:'engage',monster:id,name:m.name,file:m.file,by:'hand'});
 T('⚔️ You are in the fight. Turn ends — they move now.');
 board();renderAnno();
 setTimeout(()=>endTurn(true,'engaged '+m.name),900)}


/* ================= combat beats ================= */
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let LASTBEAT=JSON.parse(localStorage.getItem('d4671_lastbeat')||'null');
function floatDmg(n,x,y){const d=document.createElement('div');d.className='dmg';
 d.textContent='-'+n;d.style.left=x+'px';d.style.top=y+'px';fx.appendChild(d);
 setTimeout(()=>d.remove(),1200)}
async function playBeat(b){
 const m=DATA.monsters.find(z=>z.id===b.monster);if(!m)return;
 LASTBEAT=b;localStorage.setItem('d4671_lastbeat',JSON.stringify(b));
 pane('mon');sel=m.id;board();go(m.file,m.id);await sleep(260);
 const card=document.querySelector('#board .fc.sel');
 const r=card?card.getBoundingClientRect():{left:innerWidth/2,top:innerHeight/2,width:0};
 fx.classList.add('on');
 const kind=b.type;
 beep(kind==='kill'?'kill':kind==='flee'?'flee':'hit');
 fx.innerHTML=`<div class="vig ${kind}"></div>`;
 // damage ticks
 if(b.dmg){document.querySelector('.app').classList.add('shake');
  if(card)card.classList.add('justhit');
  for(let i=0;i<b.dmg;i++){floatDmg(1,r.left+r.width/2-14,r.top+6);await sleep(170)}
  setTimeout(()=>document.querySelector('.app').classList.remove('shake'),400)}
 await sleep(220);
 const col=kind==='kill'?'#ff6b6b':kind==='flee'?'#9b90b4':'#e8b44a';
 const word=kind==='kill'?'SLAIN':kind==='flee'?'FLED':'HIT';
 const sub=kind==='kill'?`${P[b.by].ic} ${P[b.by].n} lands the killing blow`
   :kind==='flee'?'It was never there. No kill, <b style="color:#7ddb8f">no loss</b> — the room is just empty now.'
   :`${P[b.by].ic} ${P[b.by].n} draws blood`;
 fx.innerHTML+=`<div class="beat"><div class="mname" style="color:${col}">${m.name}</div>
   <div class="sub2">${sub}</div>
   <div class="stamp" style="color:${col}">${word}</div></div>`;
 if(kind==='kill'&&b.loot&&DATA.items[b.loot]){const it=DATA.items[b.loot];
  fx.innerHTML+=`<div class="lootcard"><div class="li">${it.ic}</div><div>
   <div class="lt">loot dropped</div><div class="ln2">${it.n}</div>
   <div class="lu">${it.use}</div></div></div>`;
  setTimeout(()=>{beep('loot');const t=document.querySelector('.rt[data-p="bag"]');if(t)t.classList.add('pop');
   setTimeout(()=>t&&t.classList.remove('pop'),600)},1500)}
 await sleep(kind==='kill'&&b.loot?3400:2300);
 fx.classList.remove('on');fx.innerHTML='';
 if(card)card.classList.remove('justhit');
 renderBag();board();renderAnno();rail_();renderDM()}
function replayLast(){
 if(!LASTBEAT){T('No kill recorded yet. Go hit something.');return}
 playBeat(LASTBEAT)}


/* ================= combat is an argument ================= */
let MINE=JSON.parse(localStorage.getItem('d4671_mine')||'[]');
MINE.forEach(m=>{if(!DATA.monsters.find(z=>z.id===m.id))DATA.monsters.push(m)});
function saveMine(){localStorage.setItem('d4671_mine',JSON.stringify(MINE))}
let BOUTS=JSON.parse(localStorage.getItem('d4671_bouts')||'{}');
(function dedupeBouts(){let dirty=false;
 Object.keys(BOUTS).forEach(k=>{const seen=new Set(),out=[];
  BOUTS[k].forEach(b=>{const s=((b.claim||'')+'|'+(b.defence||'')).slice(0,160);
   if(seen.has(s)){dirty=true;return} seen.add(s);out.push(b)});
  BOUTS[k]=out});
 if(dirty)localStorage.setItem('d4671_bouts',JSON.stringify(BOUTS))})();
const LINES=[
 {ic:'❓',t:'Couldn’t this cause…',h:'Name the concrete failure. "Couldn’t this drop the final word on any text over N chars?"'},
 {ic:'🧩',t:'What happens when…',h:'Push an edge case at it. Empty input, non-ASCII, cancellation, two callers at once.'},
 {ic:'🔗',t:'This also touches…',h:'Connect it to another room. Only you can — the others each read one place.'},
 {ic:'📐',t:'The contract says…',h:'Hold it against its own docs, its own tests, or the PR description.'},
 {ic:'🙅',t:'Actually, I think it’s fine because…',h:'Argue the DEFENCE yourself. If you are right it flees — and that costs you nothing.'}];
function boutsOf(id){return BOUTS[id]||[]}
function openAttack(id){
 if(!myTurn()){T('Not your turn.');return}
 const m=DATA.monsters.find(z=>z.id===id);if(!m||!alive(m))return;
 const hist=boutsOf(id),col=SEV[m.sev],p=P[m.by];
 const drew=(m.log||[]);
 document.getElementById('sheet').innerHTML=`
  <div class="h"><div class="av" style="background:${col}1a;border-color:${col}55">👾</div>
   <div style="flex:1;min-width:0"><div class="nm" style="color:${col}">${m.name}</div>
   <div class="tg3">${m.ttl}</div></div>
   <div style="text-align:right;flex:none">
    <div class="sv2" style="background:${col}22;color:${col};display:inline-block">${stLabel(m)}</div>
    <div style="margin-top:6px;display:flex;align-items:center;gap:6px;justify-content:flex-end">
     ${hpbar(m,70)}<b style="font-size:13px;color:${col}">${m.hp}/${m.max}</b></div></div></div>

  <div class="mbody"><b>Why it is here</b><p>${m.why}</p></div>
  <div class="mev">${esc(m.ev)}</div>
  <div class="mfile">▣ ${m.file}${m.no?':'+m.no:''}</div>

  <div class="exh"><div class="exhl">The exchange so far</div>
   ${drew.length?drew.map((l,i)=>{const w=P[l[0]];
     return `<div class="bt party" style="border-color:${w.col}44">
      <b style="color:${w.col}">${w.ic} ${w.n}${i===0?' · drew it':' · assist'}</b>${esc(l[1])}
      ${l[2]<0?`<span class="res hit">−${Math.abs(l[2])} HP</span>`:''}</div>`}).join(''):''}
   ${hist.map(b=>`
     <div class="bt you"><b>✋ You</b> ${esc(b.claim)}</div>
     ${b.defence?`<div class="bt mon" style="border-color:${col}55"><b style="color:${col}">👾 ${m.name}</b> ${esc(b.defence)}
       <span class="res ${b.dmg>0?'hit':'miss'}">${b.dmg>0?'−'+b.dmg+' HP':'held'}</span></div>`
      :`<div class="bt pend2">👾 composing an answer…</div>`}`).join('')}
   ${!drew.length&&!hist.length?`<div class="bl" style="margin:0">Nothing has been said to it yet.</div>`:''}
  </div>

  <div class="exhl" style="margin-top:14px">Your move</div>
  <div class="atklines">${LINES.map((l,i)=>`<button class="atk" onclick="pickLine(${i})">
    <span>${l.ic}</span><b>${l.t}</b></button>`).join('')}</div>
  <textarea id="atk" class="atkbox" placeholder="…say it in your own words."></textarea>
  <div class="hintline" id="atkhint">It answers in the author’s voice and argues honestly. If its defence holds, it <b>flees</b> — and that costs you nothing.</div>
  <div style="display:flex;gap:7px;margin-top:10px">
   <button class="cl" style="margin:0;background:var(--gold);color:#241a06;border:0;font-weight:700"
     onclick="sendAttack(${id})">Press it · 1 AP</button>
   <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">back off</button></div>`;
 ov.classList.add('on');setTimeout(()=>document.getElementById('atk').focus(),60)}
function pickLine(i){const ta=document.getElementById('atk');
 ta.value=LINES[i].t.replace(/…$/,' ');document.getElementById('atkhint').textContent=LINES[i].h;
 ta.focus();ta.setSelectionRange(ta.value.length,ta.value.length)}
function sendAttack(id){
 const v=document.getElementById('atk').value.trim();
 if(!v){T('Say something to it.');return}
 if(!spend(1)){return}
 closeSheet();
 const m=DATA.monsters.find(z=>z.id===id);
 BOUTS[id]=boutsOf(id).concat([{claim:v,defence:null,dmg:null}]);
 localStorage.setItem('d4671_bouts',JSON.stringify(BOUTS));
 msgs.push({dmact:'\u{1F5E1}️ “'+v+'” — to '+m.name,ic:'\u{1F5E1}️'});dlgR();
 post({kind:'attack',monster:id,name:m.name,file:m.file,claim:v,hp:m.hp});
 renderAnno();T('\u{1F5E1}️ Said. Now it answers.')}


/* ============ cornered -> the call ============ */
let SIGN=JSON.parse(localStorage.getItem('d4671_sign')||'{}');
const cornered=m=>m.hp<=0&&m.st!=='slain'&&m.st!=='fled';
function signers(id){return SIGN[id]||{}}
function whoShouldSign(m){
 const need=new Set([m.by,'hand','sg']);
 Object.keys(BOUTS).forEach(k=>{});
 (m.log||[]).forEach(l=>need.add(l[0]));
 return [...need]}
function callPanel(id){
 const m=DATA.monsters.find(z=>z.id===id);if(!m)return;
 const need=whoShouldSign(m),s=signers(id);
 const nm=k=>k==='sg'?{ic:'🕯️',n:'SnarkGirl',col:'#ff6b9d'}:P[k];
 document.getElementById('sheet').innerHTML=`
  <div class="h"><div class="av" style="background:#3a1a1a;border-color:#ff6b6b55">⚖️</div>
   <div><div class="nm" style="color:#ff6b6b">Call it on ${m.name}</div>
   <div class="tg3">it has no defence left — that is not the same as being a real bug</div></div></div>
  <div class="bl" style="margin-top:10px">${m.ttl}</div>
  <div class="signbox">${need.map(k=>{const p=nm(k);const on=s[k];
   return `<div class="sg2 ${on?'on':''}"><span class="si">${p.ic}</span>
    <span class="sn" style="color:${p.col}">${p.n}</span>
    <span class="ss">${on?'✅ on record':'— not yet'}</span></div>`}).join('')}</div>
  <div class="bl" style="font-size:11px;color:var(--dim2);margin-top:9px">
   Signing means: <b style="color:var(--ink)">this is a real bug and it ships broken</b>.
   Anyone can refuse. A monster nobody will sign for stays cornered — and that is a fine place for it to stay.</div>
  <div style="display:flex;gap:7px;margin-top:12px">
   ${s.hand?'':`<button class="cl" style="margin:0;background:#ff6b6b;color:#2a0d0d;border:0;font-weight:700"
     onclick="signIt(${id},'hand')">✋ I am on record — it is real</button>`}
   ${s.hand&&!s.sg?`<button class="cl" style="margin:0;background:var(--rose);color:#2a0d18;border:0;font-weight:700"
     onclick="askSG(${id})">🕯️ Ask SnarkGirl to confirm</button>`:''}
   <button class="cl" style="margin:0;flex:0 0 120px" onclick="closeSheet()">not yet</button></div>`;
 ov.classList.add('on')}
function signIt(id,who){
 const s=signers(id);s[who]=1;SIGN[id]=s;localStorage.setItem('d4671_sign',JSON.stringify(SIGN));
 const m=DATA.monsters.find(z=>z.id===id);
 msgs.push({dmact:'⚖️ Put on record: '+m.name+' is a real bug',ic:'⚖️'});dlgR();
 post({kind:'sign',monster:id,name:m.name,by:who});
 board();renderAnno();callPanel(id)}
function askSG(id){const m=DATA.monsters.find(z=>z.id===id);closeSheet();
 post({kind:'confirm',monster:id,name:m.name,file:m.file,
  signed:Object.keys(signers(id))});
 msgs.push({dmact:'🕯️ Asked SnarkGirl to confirm the kill on '+m.name,ic:'🕯️'});dlgR();
 T('🕯️ She is checking the evidence herself.')}


/* ================= sound ================= */
let SFX=localStorage.getItem('d_sfx')!=='0', AC=null;
function ac(){if(!AC){try{AC=new (window.AudioContext||window.webkitAudioContext)()}catch(e){}}return AC}
function tone(f,t0,dur,vol,type){const c=ac();if(!c)return;
 const o=c.createOscillator(),g=c.createGain();
 o.type=type||'sine';o.frequency.setValueAtTime(f,c.currentTime+t0);
 g.gain.setValueAtTime(0,c.currentTime+t0);
 g.gain.linearRampToValueAtTime(vol,c.currentTime+t0+0.012);
 g.gain.exponentialRampToValueAtTime(0.0001,c.currentTime+t0+dur);
 o.connect(g);g.connect(c.destination);o.start(c.currentTime+t0);o.stop(c.currentTime+t0+dur+0.02)}
function beep(kind){
 if(!SFX)return; const c=ac(); if(!c)return; if(c.state==='suspended')c.resume();
 if(kind==='banter'){tone(587.33,0,.16,.07);tone(880,.075,.22,.055)}            // someone speaks
 else if(kind==='turn'){tone(659.25,0,.13,.07);tone(987.77,.09,.13,.07);tone(1318.5,.18,.3,.06)} // your turn
 else if(kind==='kill'){tone(146.83,0,.42,.13,'triangle');tone(98,.05,.55,.1,'triangle')}
 else if(kind==='flee'){tone(392,0,.2,.05,'sine');tone(261.63,.12,.42,.045,'sine')}
 else if(kind==='hit'){tone(196,0,.1,.09,'square');tone(130.81,.05,.16,.06,'square')}
 else if(kind==='loot'){tone(1046.5,0,.12,.06);tone(1396.9,.08,.12,.06);tone(1760,.16,.34,.05)}
 else tone(880,0,.1,.05)}
function toggleSfx(){SFX=!SFX;localStorage.setItem('d_sfx',SFX?'1':'0');
 const b=document.getElementById('sfxb');if(b){b.textContent=SFX?'🔊':'🔇';b.title=SFX?'sound on':'sound off'}
 if(SFX)beep('banter');T(SFX?'🔊 Sound on.':'🔇 Muted.')}
function scrollBanter(){const p=document.getElementById('p-banter');
 if(p)requestAnimationFrame(()=>{p.scrollTop=p.scrollHeight})}


/* ================= @mentions ================= */
const WHO={oracle:'oracle',ranger:'ranger',delver:'delver',sg:'sg',snarkgirl:'sg',dm:'sg',
 all:'all',party:'all',everyone:'all'};
function mentionsIn(t){const out=[];const re=/@([a-z]+)/gi;let m;
 while((m=re.exec(t))){const k=WHO[m[1].toLowerCase()];if(k&&!out.includes(k))out.push(k)}
 return out.length?out:['all']}
function nameOf(k){return k==='sg'?{ic:'🕯️',n:'SnarkGirl',col:'#ff6b9d'}
 :k==='all'?{ic:'👥',n:'everyone',col:'#9b90b4'}:P[k]}
function chipMentions(t){return esc(t).replace(/@([a-z]+)/gi,(m,w)=>{
 const k=WHO[w.toLowerCase()];if(!k)return m;const p=nameOf(k);
 return `<span class="ment" style="background:${p.col}22;color:${p.col}">@${p.n}</span>`})}
let mAct=-1;
function mentionUI(){
 if(refUI())return;
 const v=qi.value,pos=qi.selectionStart,before=v.slice(0,pos);
 const m=/@([a-z]*)$/i.exec(before);
 const box=document.getElementById('mbox');
 if(!m){box.classList.remove('on');mAct=-1;return}
 const q=m[1].toLowerCase();
 const opts=[['all','👥','everyone'],['oracle',P.oracle.ic,'The Oracle'],
   ['ranger',P.ranger.ic,'The Ranger'],['delver',P.delver.ic,'The Delver'],['sg','🕯️','SnarkGirl']]
   .filter(o=>o[2].toLowerCase().replace('the ','').startsWith(q)||o[0].startsWith(q));
 if(!opts.length){box.classList.remove('on');return}
 if(mAct<0||mAct>=opts.length)mAct=0;
 box.innerHTML=opts.map((o,i)=>`<button class="mopt ${i===mAct?'on':''}" onmousedown="event.preventDefault();pickMention('${o[0]}')">
   <span>${o[1]}</span>${o[2]}</button>`).join('');
 box.innerHTML+='<div class="mhint">↵ or Tab to pick · ↑↓ to move</div>';box.classList.add('on');box.dataset.opts=opts.map(o=>o[0]).join(',');box.dataset.mode='ment'}
function pickMention(k){const v=qi.value,pos=qi.selectionStart;
 const before=v.slice(0,pos).replace(/@([a-z]*)$/i,'@'+k+' ');
 qi.value=before+v.slice(pos);qi.focus();
 qi.setSelectionRange(before.length,before.length);
 document.getElementById('mbox').classList.remove('on');mAct=-1}
function mentionKey(e){
 const box=document.getElementById('mbox');
 if(!box.classList.contains('on'))return false;
 const opts=(box.dataset.opts||'').split(',').filter(Boolean);
 if(e.key==='ArrowDown'){mAct=(mAct+1)%opts.length;mentionUI();return true}
 if(e.key==='ArrowUp'){mAct=(mAct-1+opts.length)%opts.length;mentionUI();return true}
 if(e.key==='Tab'||e.key==='Enter'){
  if(box.dataset.mode==='ref')pickRef(opts[Math.max(0,mAct)]);else pickMention(opts[Math.max(0,mAct)]);
  return true}
 if(e.key==='Escape'){box.classList.remove('on');return true}
 return false}


/* ================= #file:line refs ================= */
function shortOf(f){return f.split('/').pop()}
function fileByShort(s){const r=DATA.rooms.find(x=>x.short.toLowerCase()===s.toLowerCase());return r?r.f:null}
function idxOfLine(file,n){const F=DATA.files[file];if(!F)return null;
 for(let i=0;i<F.lines.length;i++)if(String(F.lines[i].n)===String(n))return i;
 return null}
function snipAt(file,n,span){const F=DATA.files[file];const i=idxOfLine(file,n);if(i===null)return '';
 return F.lines.slice(Math.max(0,i-1),i+(span||1)+1).map(l=>(l.n||'   ')+'  '+l.c).join('\n')}
function chipRefs(html){return html.replace(/#([A-Za-z0-9._-]+)(?::(\d+))?/g,(m,f,n)=>{
 const full=fileByShort(f); if(!full)return m;
 return `<span class="fref" onclick="gotoRef('${full}',${n||'null'})" title="${full}${n?':'+n:''}">#${f}${n?':'+n:''}</span>`})}
function gotoRef(file,n){go(file);
 if(n!==null&&n!==undefined){const i=idxOfLine(file,n);
  if(i!==null)setTimeout(()=>flash(i),120); else T('Line '+n+' is not in this diff.')}
 T('▣ '+shortOf(file)+(n?':'+n:''))}
function refUI(){
 const v=qi.value,pos=qi.selectionStart,before=v.slice(0,pos);
 const m=/#([A-Za-z0-9._-]*)$/.exec(before);
 const box=document.getElementById('mbox');
 if(!m){if(!/@([a-z]*)$/i.test(before))box.classList.remove('on');return false}
 const q=m[1].toLowerCase();
 const opts=DATA.rooms.filter(r=>r.short.toLowerCase().includes(q)).slice(0,7);
 if(!opts.length){box.classList.remove('on');return true}
 if(mAct<0||mAct>=opts.length)mAct=0;
 box.innerHTML=opts.map((o,i)=>`<button class="mopt ${i===mAct?'on':''}" onmousedown="event.preventDefault();pickRef('${o.short}')">
   <span>▣</span>${o.short}<span class="mo2">+${o.adds}${o.n?' · '+o.n+' up':''}</span></button>`).join('');
 box.innerHTML+='<div class="mhint">↵ or Tab to pick · then type the line number</div>';box.classList.add('on');box.dataset.opts=opts.map(o=>o.short).join(',');box.dataset.mode='ref';
 return true}
function pickRef(s){const v=qi.value,pos=qi.selectionStart;
 const before=v.slice(0,pos).replace(/#([A-Za-z0-9._-]*)$/,'#'+s+':');
 qi.value=before+v.slice(pos);qi.focus();qi.setSelectionRange(before.length,before.length);
 document.getElementById('mbox').classList.remove('on');mAct=-1}


/* ================= the Hand runs things ================= */
const RUNS=[
 {ic:'🏗️',t:'Build it the way prod does',
  cmd:'npm ci && npm run prod:wasm && npm run publish:wasm',
  d:'Settles The Shuttered Gate, The Quiet Omission and The Borrowed Shelf in one go — do the assets actually land in the published output, or not.'},
 {ic:'📦',t:'Ask npm where three actually comes from',
  cmd:'npm ls three',
  d:'One command. Prints the dependency path and whether it is a peer. No more arguing about it.'},
 {ic:'🔎',t:'Check the published output for the assets',
  cmd:'ls -R CloudPortal.Wasm/dist/wwwroot/_content/CloudPortal.Shared/lib',
  d:'After a publish: are draco/, basis/, flag-icons/ and the AI SDK actually there?'},
 {ic:'🧪',t:'Run the E2E redaction test',
  cmd:'dotnet test Applications/Test.CloudPortal.Wasm.E2E --filter PublicLink',
  d:'The one test of token redaction. Find out whether it even runs, or skips.'}];
function openRun(){
 if(!myTurn()){T('Not your turn.');return}
 document.getElementById('sheet').innerHTML=`
  <div class="h"><div class="av" style="background:#3a2d15;border-color:#5c4820">⚗️</div>
   <div><div class="nm" style="color:var(--gold)">Run something</div>
   <div class="tg3">in the worktree · 1 AP · nobody else at this table has hands</div></div></div>
  <div class="bl" style="margin-top:10px">Reading can only ever tell you what the code <i>says</i>.
   You are the only one who can find out what it <b>does</b>.</div>
  <div style="margin-top:13px">${RUNS.map((r,i)=>`<button class="pick" onclick="pickRun(${i})">
    <span class="pi">${r.ic}</span><span class="pb"><b>${r.t}</b><i>${r.d}</i>
    <code class="rcmd">${esc(r.cmd)}</code></span></button>`).join('')}</div>
  <textarea id="runbox" class="atkbox" style="min-height:52px" placeholder="…or type any command to run in the worktree"></textarea>
  <div class="hintline">It runs in <code>Nakamir-pr4671</code>, never in your own tree. Output comes back to the table as evidence.</div>
  <div style="display:flex;gap:7px;margin-top:10px">
   <button class="cl" style="margin:0;background:var(--gold);color:#241a06;border:0;font-weight:700"
     onclick="sendRun()">Run it · 1 AP</button>
   <button class="cl" style="margin:0;flex:0 0 110px" onclick="closeSheet()">never mind</button></div>`;
 ov.classList.add('on')}
function pickRun(i){const t=document.getElementById('runbox');t.value=RUNS[i].cmd;t.focus()}
function sendRun(){const c=document.getElementById('runbox').value.trim();
 if(!c){T('Give it a command.');return}
 if(!spend(1))return; closeSheet();
 msgs.push({dmact:'⚗️ Run: '+c,ic:'⚗️'});dlgR();
 post({kind:'run',cmd:c,cwd:'worktree'});
 T('⚗️ Running — she will bring back what it actually did.')}

/* ---------------- live channel ---------------- */
const LIVE=location.protocol.startsWith('http');
const PORT=location.port||'8744';
let INBOX=[],OUTBOX=[],PROG=[],tStart={};
let seenOut=+(localStorage.getItem('d4671_seenout')||0);
function pending(){const done=new Set([...OUTBOX.map(o=>Number(o.resolves)).filter(Boolean),...KILLED.map(Number)]);
 return INBOX.filter(a=>['action','engage','endturn'].includes(a.kind)
   &&a.state!=='done'&&!done.has(Number(a.id)))}
function resync(){seenOut=0;localStorage.removeItem('dv_seenout');localStorage.removeItem('d4671_seenout');
 KILLED=[];localStorage.setItem('d4671_killed','[]');localStorage.setItem('dv_killed','[]');
 tStart={};pull().then(()=>{renderTurn();renderDM();T('🔄 Resynced with the table.')})}
function myTurn(){return pending().length===0}
const ACTOR={1:'hand',2:'hand',3:'oracle',4:'hand',5:'hand'};
let _wasMine=null;
function renderTurn(){const mine=myTurn(),p=pending();
 if(_wasMine===false&&mine)beep('turn');
 _wasMine=mine;
 hotwrap.classList.toggle('off',!mine);
 turnp.textContent=mine?'your turn':'party acting';
 turnp.className='turnpill '+(mine?'you':'them');
 qi.placeholder=mine?"say something…":"interject — steer her mid-turn…";
 const cb=qi.closest('.chatbox'); if(cb)cb.classList.toggle('steer',!mine);
 const sb=document.getElementById('sendb'); if(sb)sb.textContent=mine?'Say':'Steer';
 document.querySelectorAll('.por').forEach(el=>{const id=el.dataset.id;
  el.classList.toggle('now',mine?id==='hand':p.some(a=>ACTOR[a.n]===id||a.kind==='engage'))});
 waitwrap.innerHTML=mine?'':p.map(a=>{
  const steps=PROG.filter(x=>x.act===a.id);
  if(!steps.length){
   if(!tStart[a.id])tStart[a.id]=Date.now();
   const w8=Math.floor((Date.now()-tStart[a.id])/1000);
   const stale=w8>45;
   return `<div class="waiting ${stale?'stall':''}">
    <div class="spin"><svg viewBox="0 0 42 42"><circle class="trk" cx="21" cy="21" r="18"/>
     <circle class="arc" cx="21" cy="21" r="18"/></svg><div class="av">🕯️</div></div>
    <div class="bd3"><div class="t3" style="color:${stale?'#e8b44a':'var(--cy)'}">
     ${stale?'No word for '+w8+'s — she may not have picked this up':'Sent to SnarkGirl — waiting for her to pick it up'}<span class="dots"></span></div>
     <div class="d3">${esc(a.label||a.name||a.kind)}</div>
     ${stale?'<div class="d3" style="color:#e8b44a;margin-top:4px">Waiting on action <b>#'+a.id+'</b>. If she has already answered this, the page is out of sync.</div>':''}
    </div>
    <button class="cancelb" onclick="resync()" style="border-color:#2d4a3a;color:#7ddb8f">🔄 resync</button>
    <button class="cancelb" onclick="cancelAct(${a.id})">cancel · refund 1 AP</button>
    <span class="el">${w8<60?w8+'s':Math.floor(w8/60)+'m '+(w8%60)+'s'}</span></div>`}
  const w=(steps.length&&P[steps[steps.length-1].who])||P[a.by]||P[ACTOR[a.n]]
        ||{ic:'🕯️',n:'SnarkGirl',col:'#ff6b9d'};
  if(!tStart[a.id])tStart[a.id]=Date.now();
  const secs=Math.floor((Date.now()-tStart[a.id])/1000);
  const cur=steps.filter(x=>x.st==='run').slice(-1)[0];
  return `<div class="waiting"><div class="spin"><svg viewBox="0 0 42 42"><circle class="trk" cx="21" cy="21" r="18"/><circle class="arc" cx="21" cy="21" r="18"/></svg><div class="av">${w.ic}</div></div>
   <div class="bd3">
    <div class="t3" style="color:${w.col}">${cur?esc(cur.t):(w.n+' is working')}<span class="dots"></span></div>
    <div class="d3">${esc(a.label||a.name||a.kind)}</div>
    ${steps.length?`<div class="steps">${steps.slice(-5).map(x=>
      `<div class="step ${x.st}"><span class="dot"></span>${esc(x.t)}</div>`).join('')}</div>`:''}
   </div>
   <span class="el">${secs<60?secs+'s':Math.floor(secs/60)+'m '+(secs%60)+'s'}</span></div>`}).join('')}
let KILLED=JSON.parse(localStorage.getItem('d4671_killed')||'[]');
function cancelAct(id){KILLED.push(id);localStorage.setItem('d4671_killed',JSON.stringify(KILLED));
 AP=Math.min(ME.apmax,AP+1);save();post({kind:'cancel',act:id});
 msgs.push({dmact:'🚫 Cancelled action #'+id+' — 1 AP refunded',ic:'🚫'});dlgR();
 rail_();renderDM();T('🚫 Cancelled. 1 AP back — you have '+AP+'.')}
function netStat(cls,msg){const el=document.getElementById('net');if(!el)return;
 el.className='netbar '+cls;el.innerHTML=msg}
async function post(a){
 if(!LIVE){netStat('bad','⛔ <b>Not connected.</b> This page is open from <code>file://</code>, so nothing you do leaves the browser. Open <b>http://127.0.0.1:'+PORT+'/</b> instead.');
  T('Offline — nothing was sent.');return null}
 try{const r=await fetch('/act',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(a)});
  if(!r.ok)throw new Error('HTTP '+r.status);
  const j=await r.json();
  netStat('ok','✅ sent <b>#'+j.id+'</b> '+a.kind+' — SnarkGirl has it');
  pull();return j}
 catch(e){netStat('bad','⛔ <b>Send failed</b> ('+e.message+'). Your '+a.kind+' did not reach her. Is serve.py still running?');
  T('Send failed — see the bar.');return null}}
async function pull(){if(!LIVE)return;
 try{const s=await (await fetch('/state.json',{cache:'no-store'})).json();
  INBOX=s.inbox||[];OUTBOX=s.outbox||[];PROG=s.prog||[];
  if(OUTBOX.length>seenOut){const fresh=OUTBOX.slice(seenOut);
   fresh.forEach(o=>{msgs.push({who:o.who,rm:o.room||'',one:o.one,say:o.say||'',rd:o.rd||round});
    T(((P[o.who]||{}).ic||'')+' '+((P[o.who]||{}).n||o.who)+' is back.')});
   seenOut=OUTBOX.length;localStorage.setItem('d4671_seenout',seenOut);
   dlgR();beep('banter');scrollBanter();
   fresh.forEach(o=>{if(o.manifest){const mf=o.manifest;
     const i=DATA.monsters.findIndex(z=>z.id===mf.id);
     if(i>=0){
      if(mf.verdict==='empty'){DATA.monsters[i].st='fled';
       DATA.monsters[i].why=mf.why||'Nothing was there. You looked, the room was empty — no kill, no loss.'}
      else {Object.assign(DATA.monsters[i],mf.monster||{},{prov:false});}
      MINE=MINE.filter(x=>x.id!==mf.id);
      if(DATA.monsters[i].prov===false)MINE.push(DATA.monsters[i]);
      saveMine();board();renderAnno();renderDM();
      if(mf.verdict!=='empty'&&mf.beat)playBeat(mf.beat)}}
    if(o.bout){const a=boutsOf(o.bout.monster);
     const key=(o.bout.defence||'').slice(0,80);
     if(a.some(x=>(x.defence||'').slice(0,80)===key&&key))return;   // already recorded
     const last=a[a.length-1];
     if(last&&last.defence===null){last.defence=o.bout.defence;last.dmg=o.bout.dmg}
     else a.push({claim:o.bout.claim||'(assist)',defence:o.bout.defence,dmg:o.bout.dmg});
     BOUTS[o.bout.monster]=a;localStorage.setItem('d4671_bouts',JSON.stringify(BOUTS));
     const mm=DATA.monsters.find(z=>z.id===o.bout.monster);
     if(mm&&o.bout.hp!==undefined){mm.hp=o.bout.hp;if(o.bout.st)mm.st=o.bout.st}
     renderAnno();board()}});
   const beat=fresh.map(o=>o.beat).filter(Boolean)[0];
   if(beat)playBeat(beat); else pane('banter')}
  conn.textContent='● table live';conn.className='pill wt';renderTurn()}
 catch(e){conn.textContent='○ server down';conn.className='pill off';
  netStat('bad','⛔ <b>Lost the table server.</b> Nothing you do is reaching SnarkGirl.')}}

/* ---------------- misc ---------------- */
function send(){const v=qi.value.trim();if(!v)return;const steer=!myTurn();pane('banter');
 const to=mentionsIn(v);
 const refs=[];v.replace(/#([A-Za-z0-9._-]+)(?::(\d+))?/g,(m0,f,n)=>{const full=fileByShort(f);
  if(full)refs.push({file:full,line:n?+n:null,snip:n?snipAt(full,+n,3):''});return m0});
 msgs.push({q:v,to:to,steer});qi.value='';document.getElementById('mbox').classList.remove('on');dlgR();
 post({kind:steer?'steer':'say',text:v,to,refs});scrollBanter();
 T(steer?"Steer sent — she will hear it mid-turn.":"Sent to SnarkGirl.")}
function sheet(id){const p=P[id],mx=20,ap=id==='hand'?AP:p.ap;
 document.getElementById('sheet').innerHTML=`
 <div class="h"><div class="av" style="background:${p.col}1a;border-color:${p.col}55">${p.ic}</div>
 <div><div class="nm" style="color:${p.col}">${p.n}</div><div class="tg3">${p.tag}</div></div>
 <span style="flex:1"></span><span class="apbar">${'◆'.repeat(ap)}${'◇'.repeat((id==='hand'?ME.apmax:p.apmax)-ap)} <b>${ap}</b>/${id==='hand'?ME.apmax:p.apmax}</span></div>
 <div class="sg">${p.stats.map(s=>`<div><span class="k">${s[0]}</span>
  <span class="bar"><i style="width:${(+s[1]||0)/mx*100}%;background:${p.col}"></i></span>
  <span class="v" style="color:${p.col}">${s[1]}</span></div>`).join('')}</div>
 <div class="bl">${p.blurb}</div><div class="rl">🎲 ${p.roll}</div>
 <button class="cl" onclick="closeSheet()">close</button>`;
 ov.classList.add('on')}
function closeSheet(){ov.classList.remove('on')}
let TT;function T(m){to.textContent=m;to.classList.add('on');clearTimeout(TT);TT=setTimeout(()=>to.classList.remove('on'),2800)}
document.addEventListener('keydown',e=>{
 if(/^(INPUT|TEXTAREA)$/.test(e.target.tagName))return;
 if(e.key==='Escape')closeSheet();
 if(!myTurn())return;
 const n=+e.key;if(n>=1&&n<=DM.choices.length+1){n===DM.choices.length+1?endTurn():act(n-1)}});
(function(){let dy=0,h0=0,on=false;
 const BH=k=>document.documentElement.style.setProperty('--bh',k+'px');
 const sv=+(localStorage.getItem('d4671_bh')||0);if(sv)BH(sv);
 grab.addEventListener('mousedown',e=>{on=true;dy=e.clientY;
  h0=document.querySelector('.bot').getBoundingClientRect().height;
  document.body.style.userSelect='none';e.preventDefault()});
 document.addEventListener('mousemove',e=>{if(!on)return;
  BH(Math.max(300,Math.min(innerHeight-200,h0+(dy-e.clientY))))});
 document.addEventListener('mouseup',()=>{if(!on)return;on=false;document.body.style.userSelect='';
  localStorage.setItem('d4671_bh',Math.round(document.querySelector('.bot').getBoundingClientRect().height))});
 grab.addEventListener('dblclick',()=>{BH(360);localStorage.removeItem('d4671_bh')})})();

document.addEventListener('pointerdown',()=>{const c=ac();if(c&&c.state==='suspended')c.resume()},{once:true});
rail_();go(cur);board();renderBag();dlgR();applyFocus(true);renderTurn();pull();
if(LIVE){setInterval(pull,2000);setInterval(()=>{if(!myTurn())renderTurn()},1000)}
