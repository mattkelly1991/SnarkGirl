/* The Delve — the tavern. Where a delve starts.
 *
 * Two steps: the notice, then the party. Everyone starts on the best model on
 * offer, and the player can change each one. Nothing here is saved until
 * you set out; then the choice is posted as one `depart` action and board.py
 * decides whether it is legal. SnarkGirl supplies the notice and the model
 * pools with `dm.py quest`; until she has, the page says so and waits.
 */
let TV = {step:0, picks:[], look:null, auto:false};
const LEVELS = {legendary:'👑 Legendary: the best, and it costs more', solid:'🥈 Solid: good judgment, reasonable bill', quick:'🥉 Quick: small and fast'};
const tav = () => S.tavern || {};
const recruit = id => tav().classes.find(c => c.id === id);
const pools = () => tav().pools || {};
const back = () => (((S.visit||{}).carry||(S.campaign||{}).carry||{}).party||[]).filter(p => p.id !== 'hand');
const bestLevel = () => Object.keys(LEVELS).find(k => (pools()[k]||[]).length);
/* [model, label, group], best first. Whatever somebody already plays on is on the list too. */
const modelList = also => { const seen = new Map();
  Object.keys(LEVELS).forEach(k => (pools()[k]||[]).forEach(m => { if(!seen.has(m.model)) seen.set(m.model, [m.model, m.label, LEVELS[k]]); }));
  also.forEach(p => { const m = p.model || ''; if(!seen.has(m)) seen.set(m, [m, m || 'Same as SnarkGirl', 'Already playing']); });
  return [...seen.values()]; };
const everyModel = () => modelList(back());
/* <option>s in their groups. The value is the place in the list, because a model id can be empty. */
const modelOptions = (list, on) => [...new Set(list.map(m => m[2]))].map(g => `<optgroup label="${esc(g)}">${list.map((m,i) => m[2]===g ?
  `<option value="${i}" ${m[0]===on?'selected':''}>${esc(m[1])}</option>` : '').join('')}</optgroup>`).join('');
const picked = id => TV.picks.find(p => p.id === id);
const maxParty = () => tav().max;

function tavern(){
  const on = S.stage === 'tavern';
  document.body.classList.toggle('intavern', on);
  if(!on) return false;
  if(!TV.look) TV.look = tav().suggest[0].id;
  if(!TV.met){ TV.met = true;            // the party from the last chapter is already at the table
    TV.picks = back().map(p => ({id:p.id, model:p.model, own:true})); if(TV.picks.length) TV.look = TV.picks[0].id; }
  document.title = `#${S.pr.number} · The tavern`;
  // redraw only what changed, so an update never steals focus from the page
  const key = JSON.stringify([TV.step, TV.picks, TV.look, TV.auto, S.quest, S.tavern, S.heroes, S.log.length]);
  if(key === TV.drawn) return true;
  TV.drawn = key;
  const keep = document.getElementById('tq'), typed = keep ? keep.value : '', had = keep && document.activeElement === keep;
  const y = scrollY;
  document.getElementById('tavern').innerHTML = `
    <header><a href="/" title="all your delves">🕯️ The De<b>l</b>ve</a>
      <nav>${['The notice','The party'].map((t,i)=>`<button class="${i===TV.step?'on':''}" ${i&&!ready()?'disabled':''}
        ${i===TV.step?'aria-current="step"':''} onclick="tstep(${i})"><i>${i+1}</i>${t}</button>`).join('')}</nav>
      <span class="tpr">${S.campaign?`Chapter ${S.campaign.n} of ${S.trail?S.trail.parts.filter(p=>!p.finale).length:S.campaign.of} · `:''}#${S.pr.number} · ${esc(S.pr.repo||'')}</span></header>
    <div class="tmain"><aside>${barkeep()}</aside><section>${[notice,partyPick][TV.step]()}</section></div>`;
  const q = document.getElementById('tq'); if(q){ q.value = typed; if(had) q.focus(); }
  scrollTo(0, y);
  return true;
}
const ready = () => !!S.quest && Object.keys(pools()).length > 0;
function tstep(i){ TV.step = i; tavern(); scrollTo(0,0); }

/* ---------------- SnarkGirl, behind the bar */
function barkeep(){
  const q = S.quest, place = S.place;
  const lines = [
    q ? `Okay, sit. This was nailed to my wall when I opened up. ${esc(place.line)}`
      : `One sec, bestie, I’m reading the notice. Drinks are on the house, by which I mean on you.`,
    TV.auto ? `My picks. Swap anyone you like, I won’t cry. Much.`
            : `Go on, talk to them. Take up to ${maxParty()}. For this ${esc(place.n)} I’d bring ${place.party}. They all start on the good stuff, and you can change the model on anyone.`];
  const talk = S.log.slice(-6).map(e => `<p class="${e.who==='hand'?'me':''}"><b>${e.who==='hand'?'You':'SnarkGirl'}</b> ${esc(e.text)}</p>`).join('');
  return `<div class="tface" aria-hidden="true">🕯️</div><div class="tname">SnarkGirl <span>behind the bar</span></div>
    <div class="tsay">${lines[TV.step]}</div>
    ${TV.step===1 ? `<button class="tauto" onclick="autoPick()">🕯️ You pick, SnarkGirl</button>` : ''}
    <div class="ttalk" aria-live="polite">${talk}</div>
    <form onsubmit="event.preventDefault();tsay()"><input id="tq" aria-label="Ask SnarkGirl" placeholder="ask her about the quest…"><button>Ask</button></form>`;
}
async function tsay(){ const q = document.getElementById('tq'), v = q.value.trim(); if(!v) return;
  if(await act('say', {text:v, to:['sg']})) document.getElementById('tq').value = ''; }

/* ---------------- 1. the notice */
function notice(){
  const q = S.quest, p = S.place, r = S.pr;
  const facts = `<ul class="tfacts"><li><b>${p.ic} ${esc(p.n)}</b>${p.files} file${p.files===1?'':'s'}, ${p.lines} real line${p.lines===1?'':'s'}</li>
    <li><b>${esc(r.author)}</b>wrote it</li><li><b>${esc(r.base)}</b>is where it lands</li>
    <li><b>${esc(tav().ci)}</b>says CI</li><li><b>${tav().threads==null?'?':tav().threads}</b>old comments to open</li></ul>`;
  const v = S.visit, ours = (S.chests||[]).filter(c=>c.ours), k = v && {f:ours.filter(c=>c.said_fixed).length, n:v.changed.length};
  const before = v ? `<h2>You have been here before</h2><p>Your last review was at ${esc(v.before.sha)}${v.before.url?`, <a href="${esc(v.before.url)}" target="_blank" rel="noopener">here</a>`:''}.
    ${k.n?`${k.n} file${k.n>1?'s have':' has'} changed since.`:'The PR itself has not changed since, only the branch under it.'}
    ${ours.length?`You asked for ${ours.length} thing${ours.length>1?'s':''}, and they say ${k.f===0?'nothing about fixing '+(ours.length>1?'them':'it'):k.f===ours.length?(ours.length>1?'all of them are':'it is')+' fixed':k.f+(k.f>1?' are':' is')+' fixed'}. We will see.`:''}</p>` : '';
  if(!q) return `<article class="paper wait"><h1>${esc(r.title)}</h1>${facts}
    <p class="dim">SnarkGirl is reading the notice. If this takes more than a minute or two, check on her in your terminal.</p></article>`;
  return `<article class="paper"><div class="seal" aria-hidden="true">${p.ic}</div><h1>${esc(q.name)}</h1><div class="real">${esc(r.title)}</div>${before}
    <h2>What it is</h2><p>${esc(q.what)}</p><h2>What it’s for</h2><p>${esc(q.why)}</p>
    ${(q.goals||[]).length?`<h2>The author says it will</h2><ul class="goals">${q.goals.map(g=>`<li>${esc(g)}</li>`).join('')}</ul>`:''}
    ${facts}</article>
    <div class="tgo"><button class="tbig" ${ready()?'':'disabled'} onclick="tstep(1)">Take the job</button></div>`;
}

/* ---------------- 2. the party */
/* Hand out the pool in order, so nobody shares a vendor until it runs dry. */
function deal(all){ const pool = pools()[bestLevel()] || []; if(!pool.length) return;
  TV.picks.forEach((p,i) => { if(all ? !p.own : p.model === undefined) p.model = pool[i % pool.length].model; }); }

function toggle(id){ TV.auto = false;
  if(picked(id)) TV.picks = TV.picks.filter(p => p.id !== id);
  else { if(TV.picks.length >= maxParty()){ T(`The table seats ${maxParty()}. Send someone home first.`); return; }
    TV.picks.push({id}); beep('banter'); }
  TV.look = id; deal(true); tavern(); }
function lookAt(id){ TV.look = id; tavern(); }
function setModel(id, i){ const p = picked(id); p.model = everyModel()[i][0]; p.own = true; tavern(); }
function autoPick(){ TV.picks = tav().suggest.slice(0, S.place.party).map(s => ({id:s.id}));
  TV.auto = true; TV.look = TV.picks[0].id; deal(true); beep('turn'); tavern(); }
const hero = id => (S.heroes||{})[id];
const whySuggested = id => (tav().suggest.find(s => s.id === id) || {}).why || '';
const best = c => [...c.stats].sort((a,b) => b[1]-a[1]);
function partyPick(){
  const c = recruit(TV.look), p = picked(c.id), top = best(c);
  const line = (tav().intros || {})[c.id] || c.intro;
  return `<div class="tparty"><div class="tgrid">${tav().classes.map(x => { const inn = picked(x.id), b = best(x)[0];
      return `<button class="trec ${TV.look===x.id?'look':''} ${inn?'in':''}" style="--c:${x.col}" onclick="lookAt('${x.id}')" ondblclick="toggle('${x.id}')">
        <span class="tic">${x.ic}</span><b>${esc(x.n)}</b><span class="dim">${esc(x.tag)}${hero(x.id)?` · level ${hero(x.id).lv}`:''}</span>
        <span class="tb">${b[0]} ${b[1]} · ⚡${x.ap}${x.hp?` · ♥${x.hp}`:''}</span>${inn?`<span class="tin">${back().some(p=>p.id===x.id)?'came with you':'in your party'}</span>`:''}</button>`; }).join('')}</div>
    <article class="tcard" style="--c:${c.col}"><div class="th3"><span class="tic">${c.ic}</span><div><h1>${esc(c.n)}</h1><span class="dim">${esc(c.tag)} · ⚡ ${c.ap} action points${c.hp?` · ♥ ${c.hp} HP`:''}</span>${hero(c.id)?`<br><span class="dim">Level ${hero(c.id).lv} ${esc(hero(c.id).rank)} · ${hero(c.id).xp}/${hero(c.id).next} EXP · ${hero(c.id).delves} delve${hero(c.id).delves===1?'':'s'}</span>`:''}</div></div>
      <blockquote>“${esc(line)}”</blockquote>
      <p>${esc(c.blurb)}</p>
      <div class="tstats">${c.stats.map(s => `<div class="${s===top[0]?'top':''}"><span>${s[0]}</span><i><u style="width:${s[1]*5}%"></u></i><b>${s[1]}</b><em>${esc(tav().means[s[0]])}</em></div>`).join('')}</div>
      <p class="twhy">🕯️ ${esc(whySuggested(c.id))}</p>
      <button class="tbig ${p?'out':''}" onclick="toggle('${c.id}')">${p?'Send them home':'Recruit '+esc(c.n)}</button></article></div>
    <footer class="tseats"><div class="tseated">${TV.picks.map(x => { const r = recruit(x.id);
        return `<div class="tseat" style="--c:${r.col}"><button class="tw" onclick="lookAt('${r.id}')">${r.ic} ${esc(r.n)}</button>
          <select aria-label="Model for ${esc(r.n)}" onchange="setModel('${r.id}',+this.value)">${modelOptions(everyModel(), x.model)}</select>
          <button class="tx2" aria-label="Send ${esc(r.n)} home" onclick="toggle('${r.id}')">✕</button></div>`; }).join('')
        || '<span class="dim">Nobody yet. Recruit someone, or let SnarkGirl pick.</span>'}
      ${back().length?'<span class="dim">Everyone is fully healed. Your pack comes too.</span>':''}
      ${TV.picks.length===1?'<span class="dim">With only one, nobody can check their work but you.</span>':''}</div>
      <button class="tbig" ${TV.picks.length?'':'disabled'} onclick="depart()">Set out for the ${esc(S.place.n)}</button></footer>`;
}
async function depart(){ await act('depart', {level:bestLevel(), party:TV.picks.map(p => ({id:p.id, model:p.model}))}); }
