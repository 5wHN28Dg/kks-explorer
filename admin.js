// The Manage page (admin.html). A file of its own, not an inline script, so the Content-Security-Policy can allow
// scripts from this site only (#8).
const $=s=>document.querySelector(s);
// Views are built as elements (K.h: text as text nodes, handlers as functions), never as markup. (Before, a
// full name with a quote ran script through an inline handler: fixed 2026-10-01; there are no such handlers now.)
const h=K.h;
$('#logout').addEventListener('click',()=>K.logout());
// el's children := these (arrays flattened; null, undefined and false left out). One that is a child already stays
// where it is, not taken out and put back: a press on it (mouse down, the page rebuilt, mouse up) still lands, which it
// does not on an element taken out meanwhile (the waiting list on Devices, kept through a rebuild of the page)
const put=(el,...kids)=>{ kids=kids.flat(Infinity).filter(c=>c!=null&&c!==false);
  if(!kids.some(c=>c.parentNode===el)) return el.replaceChildren(...kids);
  const keep=new Set(kids); for(const c of [...el.childNodes]) if(!keep.has(c)) c.remove();
  let at=el.firstChild;
  for(const c of kids){ if(c===at){ at=at.nextSibling; continue } el.insertBefore(c instanceof Node?c:document.createTextNode(String(c)),at) } };
// a table of rows (in a tbody, as the HTML parser makes it)
const table=(...rows)=>h('table',null,h('tbody',null,rows));
const head=(...names)=>h('tr',null,names.map(n=>h('th',null,n)));
// a link inside the app (a path and query this page made): href through the URL check
const appLink=(url,props,...kids)=>{ const a=h('a',props,...kids); a.href=K.safeUrl(url); return a };
let ME=null, tab=null, SHEETS=[];
// My submissions: the filters ([id, label, kind param, field param]: core api listSubs)
const MINE_KINDS=[['all','Everything'],['equipment_photo','Equipment photos','equipment_photo'],['plate_photo','Tag plate photos','plate_photo'],
  ['equipment','Places and notes (all fields)','equipment'],['floor','Floor','equipment','floor'],['notes','Notes','equipment','notes'],
  ['custom','Custom fields','equipment','custom'],['link','Procedure links','link'],['review','Tag readings','review'],['tag_add','Marked tags','tag_add'],
  ['removals','Removals','tag_remove,photo_delete']];
const MINE_F={status:'all',kind:'all'};
let SHOW_HIDDEN=false;   // Users and Devices: removed ones an admin hid, shown anyway
// Approvals: the proposals ticked for "Approve selected" / "Reject selected" (ids; kept over the page's rebuilds, the
// ones no longer waiting dropped when it is drawn), and each waiting proposal by id as last drawn
const PICKED=new Set(); let OPEN_SUBS=new Map(), COMPETING=new Set(), LAST_SAID='';   // LAST_SAID: the last batch's result   // COMPETING: photos of one kind that compete (Pick)
const SU_PICKED=new Set();   // account requests ticked (ids), kept over the page's rebuilds
// v2 crops (approving a marked tag): level 0 of the sheet's pyramid, decoded by K.jxl where the browser can't
const cropBg={};
new MutationObserver(()=>document.querySelectorAll('[data-crop]:not([data-bg])').forEach(el=>{
  el.dataset.bg='1'; const id=el.dataset.crop, v=K.syncStatus?.plant_data?.active;
  const u='/data/sheets/'+encodeURIComponent(id)+'.o0.jxl'+(v!=null?'?v='+v:'');
  (cropBg[id]??=K.jxl.native().then(n=>n?u:K.jxl.url(u))).then(x=>{ el.style.backgroundImage=`url("${x}")` }).catch(e=>console.warn('crop',e)) }))
  .observe(document.body,{childList:true,subtree:true});
const isAdmin=()=>['admin','manager'].includes(ME.user.role), isManager=()=>ME.user.role==='manager';
function toast(t){const e=$('#toast');e.textContent=t;e.style.display='block';clearTimeout(e._t);e._t=setTimeout(()=>e.style.display='none',Math.max(3500,1500+60*String(t).length))}
// several results in one line: the same reason once, with the items it was for ("It was changed meanwhile…: #3, #4")
const grouped=L=>{const by=new Map(); for(const [who,m] of L){ const k=String(m).replace(/[.]$/,''); by.set(k,[...(by.get(k)||[]),who]) }
  return [...by].map(([m,w])=>`${w.join(', ')}: ${m}.`).join(' ')};
const when=ts=>ts?new Date(ts*1000).toLocaleString():'';
const lightbox=src=>K.lightbox(src);   // pinch / wheel zoom, drag to pan (common.js)
// (the page is rebuilt with the answer: rebuild, below)
async function act(fn,ok){ const from=document.activeElement?.closest?.('form');
  try{ const r=await fn(); if(ok) toast(ok); await rebuild(from); return r }catch(e){ return failed(e) } }
// signed out meanwhile (from another browser, by an admin): the sign-in screen. A wrong password typed into a form here is a 401 too: that one is said
async function failed(e){
  if(e.status===401&&await K.api('/api/me').then(()=>false,x=>x.status===401)){ location.reload(); return null }
  toast(K.isNetErr(e)?'Offline: this needs the server.':e.message); return null }

// Updates is its own tab, not part of Account (the Android app shows updates in its own screens)
const canUpdate=()=>!K.cfg?.app&&(K.cfg?.mode==='peer'||isAdmin());
const TABS=[['queue','Approvals',isAdmin],['mine','My submissions',()=>true],['board','Leaderboard',()=>true],['users','Users',isAdmin],['devices','Devices',()=>true],['drawings','Drawings',()=>isManager()&&!K.cfg?.app],['history','History',isAdmin],['updates','Updates',canUpdate],['account','Account',()=>true],['about','About',()=>!K.cfg?.app]];
async function init(){
  ME=await K.start(); K.toast=toast;
  $('#who').replaceChildren(K.userText(ME.user.full_name||ME.user.username),` · ${ME.user.role}`);
  const t=location.hash.slice(1); show(TABS.some(x=>x[0]===t&&x[2]())?t:isAdmin()?'queue':'mine');
}
// Each show() gets a number; a view draws into #main only if no later show() started meanwhile (a sync and a filter
// change, or two tabs clicked quickly: the older answer arriving last used to replace the newer page)
let SHOW_GEN=0, QUIET=0, QUIET_FROM=null, LINK=null;   // QUIET: the rebuild a change or an action asked for (rebuild, below)
// where a view puts what it built: the page, unless a newer view was asked for, or this is such a rebuild and a password
// is being typed by then in another form than the one that sent the action (then the rebuild is dropped, and tried
// again later)
const mainFor=g=>{ if(g!==SHOW_GEN) return document.createElement('div');
  if(g===QUIET&&busy(QUIET_FROM)){ clearTimeout(resyncT); resyncT=setTimeout(resync,1000); return document.createElement('div') }
  return $('#main') };
async function show(t){
  const g=++SHOW_GEN;
  if(t!==tab){ SHOW_HIDDEN=false; LINK=null }   // (hidden items shown again, a password link: on the page where they were asked only)
  tab=t; history.replaceState(null,'','#'+t);
  put($('#tabs'),TABS.filter(x=>x[2]()).map(([id,label])=>h('button',{class:'btn'+(id===t?' on':''),onclick:()=>show(id)},label,
    id==='queue'?h('span',{class:'count',id:'qn',style:'display:none'}):null,id==='users'?h('span',{class:'count',id:'un',style:'display:none'}):null,
    id==='account'&&ME.transfer_offer?h('span',{class:'count'},'!'):null)));
  if(t!=='users') signups().then(S=>signupBadge(S));   // account requests waiting: the Users tab shows how many (its own view fills it too)
  if(!K.online&&t!=='account'&&t!=='about'){ put(mainFor(g),h('div',{class:'warn'},'You are offline. Approvals, users and history need the server. Changes you make on the drawings are queued and sent when you reconnect.')); return }
  try{ await VIEWS[t](g) }catch(e){ if(e.status===401) return location.reload(); put(mainFor(g),h('div',{class:'warn bad'},K.isNetErr(e)?'Cannot reach the server.':e.message)) }
  if(LINK&&g===SHOW_GEN&&!$('#main').contains(LINK)) $('#main').prepend(LINK);
}
// A change elsewhere rebuilds the page, but not under a password being typed (the form in a device's row would close,
// as a confirmation never did): not while the focus is in a form's password field, or anywhere in a form that has a
// password typed in. Then once the person has left that form.
// The same for the page after something done here (from: the form that sent it, rebuilt as before), checked when the
// answer comes and again when the page is drawn.
let resyncT=0;
const typing=()=>{ const a=document.activeElement, f=a?.closest?.('#main form'); return !!f&&[...f.querySelectorAll('input[type=password]')].some(p=>p===a||p.value) };
const busy=from=>typing()&&document.activeElement.closest('form')!==from;
function rebuild(from=null){ clearTimeout(resyncT); if(busy(from)){ resyncT=setTimeout(resync,1000); return }
  QUIET=SHOW_GEN+1; QUIET_FROM=from; return show(tab) }
const resync=()=>rebuild();
K.onChange(why=>{ if(why==='synced') resync() });
addEventListener('hashchange',()=>{ const t=location.hash.slice(1); if(ME&&t!==tab&&TABS.some(x=>x[0]===t&&x[2]())) show(t) });

// Account requests (sign-up with the plant's code): a plant server's admins only. -> {enabled, set, requests} or null
const signups=async()=>K.cfg?.mode==='server'&&isAdmin()&&K.online?K.api('/api/signups').catch(()=>null):null;
const signupBadge=S=>{ const b=$('#un'), n=S?.requests.length||0; if(b){ b.textContent=n; b.style.display=n?'':'none' } };
// ---------- rendering a submission ----------
const val=v=>v==null||v===''?h('span',{class:'sub'},'(empty)'):Array.isArray(v)?(v.length?v.map((c,i)=>[i?'; ':'',K.userText(c.k),': ',K.userText(c.v)]):'(none)'):typeof v==='object'?h('span',{class:'mono'},JSON.stringify(v)):K.userText(v);
const photoImg=file=>h('img',{src:'photos/'+file,alt:'',onclick:e=>lightbox(e.currentTarget.src)});
function detail(s){
  const p=s.payload;
  if(s.kind==='equipment'){
    const live=(s.live?.[0]?.value)||{}, cf=new Set((s.conflicts||[]).map(c=>c.field));
    return table(head('Field','Now','Proposed',...(cf.size?['Submitter saw']:[])),Object.entries(p.changes).map(([f,v])=>
      h('tr',{style:cf.has(f)?'background:rgba(255,90,90,.08)':null},h('td',null,f),h('td',null,val(live[f])),h('td',null,val(v)),cf.size?h('td',null,cf.has(f)?val(p.base[f]):''):null)));
  }
  if(s.kind==='tag_add'){
    const sh=SHEETS.find(x=>x.id===p.sheet), b=p.bbox;
    let crop=null;
    if(sh){ const w=b[2]-b[0]+40, ht=b[3]-b[1]+40, sc=Math.min(420/w,160/ht);
      // v1: the sheet PNG; v2 (pyramid levels): level 0, filled in once decoded (fillCrops)
      const bg=sh.levels?'':`url(${JSON.stringify(encodeURI(sh.file))})`;
      crop=h('div',{'data-crop':sh.levels?sh.id:null,style:`width:${Math.round(w*sc)}px;height:${Math.round(ht*sc)}px;background:#fff ${bg} no-repeat;background-size:${sh.w*sc}px auto;background-position:${-(b[0]-20)*sc}px ${-(b[1]-20)*sc}px;border:1px solid var(--line);border-radius:4px;margin:6px 0`}) }
    return [h('div',null,K.describe(s.kind,p)+' ',appLink('/?sheet='+encodeURIComponent(p.sheet),{class:'sub'},'open sheet')),crop,
      p.note?h('div',{class:'sub'},'Note: ',K.userText(p.note)):null,
      h('div',{class:'row',style:'margin-top:4px'},h('span',{class:'sub'},'Code as it should be saved:'),
        h('input',{id:'ek-'+s.id,class:'mono',value:(p.kks||'')+(p.suffix||''),placeholder:'KKS, empty = review queue',style:'width:190px'}),
        h('input',{id:'ei-'+s.id,class:'mono',value:p.isa||'',placeholder:'letters',style:'width:80px'}))];
  }
  if(s.kind==='tag_remove') return h('div',{class:'del'},K.describe(s.kind,p));
  if(s.kind==='review') return [h('div',null,K.describe(s.kind,p)),s.live?h('div',{class:'sub'},'Now: ',val(s.live[0].value)):null];
  if(s.kind==='photo_delete') return [h('div',{class:'del'},'Delete this photo'),s.live?.[0]?.value?h('div',{class:'photos'},h('figure',null,photoImg(s.live[0].value.file))):h('div',{class:'sub'},'(already gone)')];
  return h('div',{class:s.kind==='link'&&p.on===false?'del':'add'},K.describe(s.kind,p));
}
const who=s=>s.by_name&&s.by_name!==s.by?[K.userText(s.by_name),' ',h('span',{class:'mono'},`(${s.by??''})`)]:String(s.by??'');  // full name + username
const rnote=s=>s.request_note?h('div',{class:'rnote'},'“',K.userText(s.request_note),'”'):null;   // the requester's note for the approver
const badge=s=>{ const st=String((s.conflicts?.length?'conflict':s.status)??''); return h('span',{class:'badge '+st},st) };

// ---------- views ----------
const VIEWS={
  async about(g){ const v=await K.aboutPage(); put(mainFor(g),v) },   // (offline too: the copy the service worker kept)
  async queue(g){
    if(!SHEETS.length) SHEETS=await K.api('/data/sheets.json').catch(()=>[]);
    // grouped by code (core api groupSubmissions): per code, each kind of change is its own group, so an equipment photo
    // and a tag plate photo never compete; Pick and votes only where several of the same kind wait ("pick")
    const R=await K.api('/api/submissions?status=open&group=code'), groups=R.groups||[];
    const qn=$('#qn'); if(qn){qn.textContent=R.submissions.length; qn.style.display=R.submissions.length?'':'none'}
    OPEN_SUBS=new Map(R.submissions.map(s=>[s.id,s]));
    COMPETING=new Set(groups.flatMap(g=>g.kinds.filter(k=>k.pick).flatMap(k=>k.items.map(s=>s.id))));
    for(const id of [...PICKED]) if(!OPEN_SUBS.has(id)) PICKED.delete(id);
    if(!groups.length){ put(mainFor(g),h('p',{class:'sub'},'Nothing waiting for approval.')); return }
    const out=[h('p',{class:'sub'},'Grouped by code, oldest first. Approving applies the change and records it in History, where it can be reverted. Tick several to approve or reject them at once.')];
    const button=(cls,label,onclick)=>h('button',{class:cls,onclick},label);
    const tick=s=>h('label',{class:'pick'},h('input',{type:'checkbox','data-id':s.id,checked:PICKED.has(s.id),
      onchange:e=>{ e.currentTarget.checked?PICKED.add(s.id):PICKED.delete(s.id); pickedBar() }}),h('span',null,'Select'),
      h('span',{class:'vh'},` #${s.id}, `,K.userText(K.describe(s.kind,s.payload))));
    const oldest=g=>Math.min(...g.kinds.flatMap(k=>k.items.map(s=>s.created||0)));
    for(const g of [...groups].sort((a,b)=>oldest(a)-oldest(b))){
      // the code opens its tag on the drawing; a change without a code (a review) opens its tag by id
      const marked=g.kinds.every(k=>k.kind==='tag_add');
      const title=g.code?appLink('/?kks='+encodeURIComponent(g.code),{class:'mono',title:'Show it on the drawing'},g.code)
        :g.tag&&!marked?appLink('/?tag='+encodeURIComponent(g.tag),{title:'Show it on the drawing'},'Tag '+g.tag)
        :'Marked tags without a code';
      out.push(h('div',{class:'card group','data-code':g.code||g.tag||''},h('h3',null,title),g.kinds.map(kd=>{
        const L=[...kd.items].sort((a,b)=>(a.created||0)-(b.created||0));
        if(kd.kind.endsWith('_photo')) return h('div',{class:'kind','data-kind':kd.kind},h('h4',null,`${kd.label} (${L.length})`),
          kd.pick?h('div',{class:'sub'},`Several ${kd.label.toLowerCase()}s proposed. “Use this one” approves it and rejects the other ${kd.label.toLowerCase()}s of this code. Votes are only a hint.`):null,
          h('div',{class:'photos'},L.map(s=>h('figure',null,tick(s),photoImg(s.payload.file),
            h('div',{class:'sub'},`#${s.id} · `,who(s),` · ${when(s.created)}`,kd.pick?` · ${s.votes} vote${s.votes===1?'':'s'}`:''),s.payload.caption?K.userText(s.payload.caption,'div'):null,rnote(s),
            h('div',{class:'row',style:'margin-top:6px'},
              kd.pick?[button('primary','Use this one',()=>pickPhoto(s.id,g.code,kd.label,L.length-1)),button('ghost','Add',()=>decide(s.id,'approve'))]:button('primary','Approve',()=>decide(s.id,'approve')),
              button('danger','Reject',()=>decide(s.id,'reject')))))));
        return h('div',{class:'kind','data-kind':kd.kind},h('h4',null,`${kd.label} (${L.length})`),L.map(s=>h('div',{class:'item',style:'margin:8px 0;padding-top:6px;border-top:1px solid var(--chrome3)'},
          h('div',{class:'row'},tick(s),badge(s),h('span',{class:'sub'},`#${s.id} · `,who(s),` · ${when(s.created)}`)),rnote(s),
          s.conflicts?.length?h('div',{class:'warn bad'},`Conflict: ${s.kind==='equipment'?'highlighted field(s) changed after this was submitted':'this changed after it was submitted'}. Approving overwrites the current value.`):null,
          detail(s),
          // a member's change to a description or valve type (the core's admin-fields rule): it can only be rejected,
          // and the line in place of Approve says why
          s.admin_only?h('p',{class:'sub adminOnly'},s.admin_only):null,
          h('div',{class:'row',style:'margin-top:6px'},
            s.admin_only?null:s.conflicts?.length?button('primary','Overwrite with proposal',()=>decide(s.id,'approve',true)):button('primary','Approve',()=>decide(s.id,'approve')),
            button('danger','Reject',()=>decide(s.id,'reject'))))));
      })));
    }
    // several at once: tick them (or all), then one Approve or one Reject (Reject asks once); each goes as its own
    // approve or reject, exactly as its own buttons send it
    const all=h('input',{type:'checkbox',id:'pickAll',onchange:e=>{ const on=e.currentTarget.checked;
      for(const id of OPEN_SUBS.keys()) on?PICKED.add(id):PICKED.delete(id);
      document.querySelectorAll('#main label.pick input').forEach(c=>{ c.checked=on }); pickedBar() }});
    if(LAST_SAID) out.push(h('div',{class:'warn',id:'pickSaid'},LAST_SAID));
    out.push(h('div',{class:'pickbar',id:'pickbar',role:'region','aria-label':'Decide several at once'},
      h('label',{class:'pick'},all,h('span',null,`Select all (${OPEN_SUBS.size})`)),
      h('span',{id:'pickN',class:'sub','aria-live':'polite'}),
      h('span',{style:'flex:1'}),
      h('button',{class:'primary',id:'pickOk',onclick:()=>decideMany('approve')},'Approve selected'),
      h('button',{class:'danger',id:'pickNo',onclick:()=>decideMany('reject')},'Reject selected')));
    put(mainFor(g),out);
    pickedBar(); padForBar();
  },
  async mine(g){
    // filtered by the server (/api/submissions: status, kind, field, mine), grouped here by code
    const F=MINE_F, q=new URLSearchParams({mine:'1',status:F.status,limit:'300'});
    const kf=MINE_KINDS.find(x=>x[0]===F.kind)||MINE_KINDS[0]; if(kf[2]) q.set('kind',kf[2]); if(kf[3]) q.set('field',kf[3]);
    const [mineR,others]=await Promise.all([K.api('/api/submissions?'+q),K.api('/api/submissions?status=open&kind=photo')]);
    const mine=mineR.submissions.filter(s=>s.mine), toVote=others.submissions.filter(s=>!s.mine&&['pending','conflict'].includes(s.status));
    const out=[];
    if(K.outbox.length) out.push(h('div',{class:'card'},h('h3',null,`Queued on this device (${K.outbox.length})`),h('div',{class:'sub'},'Sent automatically when the server is reachable.'),
      K.outbox.map(i=>h('div',null,K.describe(i.kind,i.payload),i.raw?[' ',h('span',{class:'badge pending'},'converting')]:null,
        i.refused?[' ',h('span',{class:'badge conflict'},'refused: '+i.refused),' ',
          h('button',{class:'ghost',onclick:async()=>{await K.retryRefused(i.client_id);show(tab)}},'Try again'),' ',
          h('button',{class:'ghost',onclick:async()=>{if(await K.confirm('Discard this photo?','It was never sent to the server: it is lost.','Discard photo')){await K.discardQueued(i.client_id);show(tab)}}},'Discard')]:null))));
    if(toVote.length) out.push(h('div',{class:'card'},h('h3',null,'Photo proposals from others'),h('div',{class:'sub'},'Vote for the photo that shows the equipment best. An admin makes the final choice.'),
      h('div',{class:'photos'},toVote.map(s=>h('figure',null,photoImg(s.payload.file),h('div',{class:'sub'},`${s.payload.kks??''} · `,K.userText(s.by_name||s.by||''),` · ${s.votes} vote${s.votes===1?'':'s'}`),
        h('button',{class:s.voted?'primary':'ghost',onclick:()=>vote(s.id)},s.voted?'Voted ✓':'Vote'))))));
    const sel=(name,label,opts,v)=>h('label',{class:'sub'},label+' ',h('select',{name,'aria-label':label,onchange:e=>{ MINE_F[name]=e.currentTarget.value; show('mine') }},
      opts.map(([val,text])=>h('option',{value:val,selected:val===v},text))));
    out.push(h('div',{class:'row',id:'mineFilters','data-f':F.status+'|'+F.kind,style:'margin:8px 0'},
      sel('status','Status',[['all','All'],['open','Waiting (pending or conflict)'],['approved','Approved'],['rejected','Rejected'],['withdrawn','Withdrawn'],['conflict','Conflict']],F.status),
      sel('kind','Kind',MINE_KINDS.map(x=>[x[0],x[1]]),F.kind),
      h('span',{class:'sub'},`${mine.length} shown`)));
    // grouped by code; a change without one (a review, a marked tag without a code) by its tag or sheet
    const groups=new Map();
    for(const s of mine){ const g=s.code||(s.kind==='tag_add'?'Marked tags on '+(s.payload.sheet||'?'):s.tag?'Tag '+s.tag:s.target||'Other'); if(!groups.has(g)) groups.set(g,[]); groups.get(g).push(s) }
    const kindName={equipment_photo:'Equipment photo',plate_photo:'Tag plate photo',equipment:'Place and notes',link:'Procedure link',review:'Tag reading',tag_add:'Marked tag',tag_remove:'Tag removal',photo_delete:'Photo removal'};
    for(const [g,L] of groups){
      const s0=L[0], code=s0.code;
      out.push(h('div',{class:'card mine','data-code':g},h('h3',null,code?appLink('/?kks='+encodeURIComponent(code),{class:'mono'},code):g),
        table(head('#','Kind','Status','Change','Sent','Decision',''),L.map(s=>h('tr',null,h('td',{class:'sub'},s.id),
          h('td',{class:'sub'},kindName[s.group_kind]||s.kind,s.fields?.length?h('div',null,s.fields.join(', ')):null),h('td',null,badge(s)),
          h('td',null,K.describe(s.kind,s.payload),rnote(s)),
          h('td',{class:'sub'},when(s.created)),
          h('td',{class:'sub'},s.status==='conflict'?'waiting for an admin (clashes with a newer change)':s.note&&!s.note.startsWith('[')?K.userText(s.note):''),
          h('td',null,['pending','conflict'].includes(s.status)?h('button',{class:'ghost',onclick:()=>withdraw(s.id)},'Withdraw'):null))))));
    }
    if(!mine.length) out.push(h('p',{class:'sub'},F.status==='all'&&F.kind==='all'?'You haven\'t submitted anything yet.':'Nothing matches these filters.'));
    put(mainFor(g),out);
  },
  async users(g){
    // removed people an admin hid (POST /api/hidden) stay out of the list unless shown
    const all=(await K.api('/api/users?show_hidden=1')).users, nHidden=all.filter(u=>u.hidden).length, U=all.filter(u=>SHOW_HIDDEN||!u.hidden);
    const gone=u=>!u.active&&u.id!==ME.user.id&&u.person;
    const canEdit=u=>u.role==='user'||(u.role==='admin'&&isManager());
    const ghost=(label,onclick)=>h('button',{class:'ghost',onclick},label), other=u=>u.role==='admin'?'user':'admin';
    const actions=u=>{
      const out=[];
      if(u.no_account){ if(canEdit(u)){
          if(u.active) out.push(ghost('Remove devices',async()=>await K.confirm('Remove all devices of '+u.username+'?','They stop syncing.','Remove devices')&&setPerson(u.person,{active:false})));
          if(isManager()) out.push(ghost(u.role==='admin'?'Make user':'Make admin',()=>setPerson(u.person,{role:other(u)})));
          // someone who joined with the app has no account on the server: this makes one for the same person
          if(K.cfg?.mode==='server') out.push(ghost('Web sign-in',()=>webSignin(u))) } }
      else if(canEdit(u)&&u.id!==ME.user.id){
        out.push(ghost(u.active?'Deactivate':'Activate',async()=>(!u.active||await K.confirm(`Deactivate ${u.username}?`,'Every device of theirs is removed: it stops syncing and wipes the plant from itself when it next connects.','Deactivate'))&&setUser(+u.id,{active:!u.active})));
        // the server's key for them was removed and a device of their own still syncs: Deactivate removes those too
        if(!u.active&&u.own_devices) out.push(ghost('Remove devices',async()=>await K.confirm('Remove all devices of '+u.username+'?','They stop syncing.','Remove devices')&&setUser(+u.id,{active:false})));
        if(isManager()) out.push(ghost(u.role==='admin'?'Make user':'Make admin',()=>setUser(+u.id,{role:other(u)})));
        out.push(ghost('Password link',()=>resetLink(u.id,u.username)));
        // a web sign-in renews while used: this ends them all now (a lost phone, a shared computer)
        if(u.active&&u.has_password) out.push(ghost('Sign out everywhere',()=>signOutUser(u)));
      }
      if(canEdit(u)&&u.id!==ME.user.id&&!u.no_account) out.push(ghost('Edit details',()=>editDetails(+u.id,u.full_name||'',u.position||'')));
      if(gone(u)) out.push(u.hidden?ghost('Show again',()=>setHidden([u.person],false)):ghost('Hide',()=>setHidden([u.person],true)));
      return out;
    };
    const F=h('form',{class:'inline',onsubmit:e=>{ e.preventDefault(); createUser(F) }},h('input',{name:'full_name',placeholder:'Full name',required:true,maxlength:80,style:'min-width:200px'}),
      h('input',{name:'position',placeholder:'Position (job title)',required:true,maxlength:80}),h('input',{name:'username',placeholder:'username',required:true,maxlength:40}),
      h('select',{name:'role'},h('option',{value:'user'},'user'),isManager()?h('option',{value:'admin'},'admin'):null),h('button',{class:'primary'},'Create and get link'));
    // sign-up: people with the code ask for an account in the browser; each request is approved or rejected here
    const S=await signups(); signupBadge(S);
    const many=(S?.requests.length||0)>1; for(const id of [...SU_PICKED]) if(!S?.requests.some(r=>String(r.id)===id)) SU_PICKED.delete(id);
    const code=h('input',{name:'code','aria-label':'Sign-up code',placeholder:S?.enabled?'a new code':'a code, 6+ characters',autocomplete:'off',autocapitalize:'none',spellcheck:'false',minlength:6,maxlength:64,required:true});
    const SU=S?[h('div',{class:'card',id:'signups'},h('h3',null,`Account requests (${S.requests.length})`),
        S.requests.length?table(head(...(many?[h('label',{class:'pick'},h('input',{type:'checkbox',id:'suAll',onchange:e=>{ const on=e.currentTarget.checked;
            document.querySelectorAll('#signups input.supick').forEach(c=>{ c.checked=on; on?SU_PICKED.add(c.dataset.id):SU_PICKED.delete(c.dataset.id) }); suBar() }}),h('span',null,`Select all (${S.requests.length})`))]:[]),'Name','Username','Asked',''),
          S.requests.map(r=>h('tr',{'data-user':r.username},
          many?h('td',null,h('label',{class:'pick'},h('input',{type:'checkbox',class:'supick','data-id':r.id,checked:SU_PICKED.has(String(r.id)),
            onchange:e=>{ e.currentTarget.checked?SU_PICKED.add(String(r.id)):SU_PICKED.delete(String(r.id)); suBar() }}),h('span',{class:'vh'},'Select ',K.userText(r.full_name),` (${r.username})`))):null,
          h('td',null,K.userText(r.full_name),r.position?K.userText(r.position,'div',{class:'sub'}):null),
          h('td',{class:'mono'},r.username,r.person?h('div',{class:'del'},`this is the username of ${whoIs(r.person)}, who uses the app and has no web sign-in`,
              canEdit(r.person)?null:' (only the manager can approve an admin as the same person)')
            :r.taken?h('div',{class:'del'},'this username exists already: approve with another one'):null,
            r.same>1?h('div',{class:'del'},`${r.same} requests ask for this username: ask the person which one is theirs before approving`):null),
          h('td',{class:'sub'},when(r.created),h('div',null,`expires ${when(r.expires)}`)),
          h('td',{class:'row'},r.person?[canEdit(r.person)?h('button',{class:'primary',onclick:()=>decideSignup(r,'same')},'Approve as the same person'):null,
              h('button',{class:'ghost',onclick:()=>decideSignup(r,'approve')},'Approve with another username')]
            :h('button',{class:'primary',onclick:()=>decideSignup(r,'approve')},'Approve'),h('button',{class:'danger',onclick:()=>decideSignup(r,'reject')},'Reject')))))
          :h('div',{class:'sub'},S.enabled?'Nobody is waiting.':'Nobody is waiting, and sign-up is off.'),
        S.requests.length>1?h('div',{class:'row',style:'margin-top:8px'},h('span',{id:'suN',class:'sub','aria-live':'polite'},'None selected'),
          h('button',{class:'primary',id:'suOk',disabled:true,onclick:()=>decideSignups(S.requests,'approve')},'Approve selected'),
          h('button',{class:'danger',id:'suNo',disabled:true,onclick:()=>decideSignups(S.requests,'reject')},'Reject selected')):null,
        h('div',{class:'sub',style:'margin-top:6px'},`Approving makes the account (role user) with the password the person chose; they can sign in at once. Rejecting deletes the request. A request nobody decides is dropped after ${S.days} days.`)),
      h('div',{class:'card',id:'signupCode'},h('h3',null,'Sign-up code'),
        h('div',{id:'signupState'},S.enabled?['Sign-up is ',h('b',null,'on'),` (code set ${when(S.set)}). The sign-in screen offers “Request an account” to whoever has the code.`]
          :['Sign-up is ',h('b',null,'off'),': only an admin can add accounts.']),
        isManager()?[h('form',{class:'inline',onsubmit:e=>{ e.preventDefault(); setSignupCode(code.value) }},code,h('button',{class:'primary'},S.enabled?'Change the code':'Switch sign-up on'),
            S.enabled?h('button',{class:'ghost',type:'button',onclick:async()=>await K.confirm('Switch sign-up off?','Requests already waiting stay until you decide them.','Switch sign-up off')&&setSignupCode('')},'Switch sign-up off'):null),
          h('div',{class:'sub'},'Give the code to your team only. It is not shown again, here or anywhere: if it is forgotten or got out, set a new one. Changing it does not touch accounts or requests already made.')]
          :h('div',{class:'sub'},'The manager sets, changes or clears the code.'))]:null;
    queueMicrotask(()=>suBar());
    put(mainFor(g),SU,h('div',{class:'card server-only'},h('h3',null,'Add an account'),F,
        h('div',{class:'sub'},'There is no email: you get a one-time link (valid 7 days) to give the person. They set their own password with it.'),h('div',{id:'newlink'})),
      hiddenBar(true,nHidden),   // (whether a person still has a device is the server's to tell: Clear removed asks it)
      table(head('Name','Username','Role','Status',''),U.map(u=>h('tr',{class:u.hidden?'hidden-row':null},
        h('td',null,u.full_name?K.userText(u.full_name):h('span',{class:'del'},'no name yet'),u.position?K.userText(u.position,'div',{class:'sub'}):null),
        h('td',{class:'mono'},u.username,u.id===ME.user.id?[' ',h('span',{class:'sub'},'(you)')]:null),
        h('td',null,u.role),
        h('td',null,u.no_account?(u.active?[`own device${u.devices===1?'':'s'} `,h('span',{class:'sub'},`(${u.devices})`)]:h('span',{class:'del'},'all devices removed'))
                    :u.active?(u.has_password?'active':h('span',{class:'sub'},'link not used yet')):h('span',{class:'del'},u.own_devices?`web sign-in off; own device${u.own_devices===1?'':'s'} (${u.own_devices}) still sync${u.own_devices===1?'s':''}`:'deactivated')),
        h('td',{class:'row'},actions(u))))),
      h('p',{class:'sub server-only'},'Web sign-in is for someone who joined with the app (own devices) and also wants the web app: you get a one-time link for them, and they stay one person on both. Sign out everywhere ends every web sign-in of an account at once (a lost phone, a computer others use): the person signs in again with their password, which stays as it is, and so do their devices with the app.'),
      h('p',{class:'sub'},`Deactivating ends the person's web sign-ins too, and stops their devices syncing. Plant data already saved on their device for offline use stays there until they next connect (at most ${ME.offline_days} days of offline access).`));
  },
  async devices(g){
    const D=await K.api('/api/devices'+(SHOW_HIDDEN?'?show_hidden=1':'')), S=D.sync, ago=t=>t?`${Math.max(0,Math.round((Date.now()/1000-t)/60))} min ago`:'';
    // A device of one's own, on a server: removed only with the account's password (the user, 2026-10-13: a stolen
    // sign-in alone must not cut the owner's phone off). The row's button opens the form in its place.
    const own=d=>D.mode!=='peer'&&d.person===ME.user.person;
    const ownRemove=d=>{ const c=h('td'), ask=()=>{
        const F=h('form',{class:'inline',onsubmit:e=>{ e.preventDefault(); once(F,()=>act(()=>K.api('/api/devices/revoke',{device:d.device,password:F.password.value}),'Device removed')) }},
          h('input',{type:'password',name:'password',placeholder:'your password','aria-label':'Your password',autocomplete:'current-password',required:true}),
          h('button',{class:'ghost'},'Remove this device'),h('button',{class:'ghost',type:'button',onclick:()=>idle()},'Cancel'));
        put(c,F,h('div',{class:'sub'},'It stops receiving data, and wipes the plant from itself if it ever connects again. Your password, so that nobody who got hold of a sign-in of yours can remove your devices.')); F.password.focus() },
      idle=()=>put(c,h('button',{class:'ghost',onclick:ask},'Remove'));
      idle(); return c };
    // (on a server, the account's own key, which its web sign-ins use: the server never removes the key the request comes with, so no Remove)
    const isSelf=d=>d.this_computer||d.this_signin;
    const devRow=(d,mine)=>h('tr',null,h('td',null,d.label?K.userText(d.label):'device',d.this_computer?[' ',h('span',{class:'sub'},'(this one)')]:d.this_signin?[' ',h('span',{class:'sub'},'(your web sign-in)')]:null,mine?null:h('div',{class:'sub'},d.username)),
      h('td',{class:'mono sub'},`${d.device.slice(0,12)}…`),h('td',null,d.revoked?h('span',{class:'del'},'removed'):'active'),
      !d.revoked&&!isSelf(d)&&own(d)?ownRemove(d):h('td',null,!d.revoked&&!isSelf(d)?h('button',{class:'ghost',onclick:async()=>await K.confirm('Remove this device?','It stops receiving data, and wipes the plant from itself if it ever connects again.','Remove device')&&act(()=>K.api('/api/devices/revoke',{device:d.device}),'Device removed')},'Remove')
        :d.revoked&&isAdmin()?h('button',{class:'ghost',onclick:()=>d.hidden?setHidden([d.device,d.person],false):setHidden([d.device],true)},d.hidden?'Show again':'Hide'):null));
    const N=S.internet||{}, syncs=Object.values(S.syncs);
    const addr=h('input',{name:'address',placeholder:'or an address, e.g. 192.168.1.20',style:'min-width:220px'});
    const relay=h('input',{name:'url',value:N.relay||'',placeholder:'wss://kks-relay.….workers.dev',style:'min-width:280px'});
    const plant=h('input',{name:'name','aria-label':'Plant name',maxlength:80,value:K.cfg?.plant_name||'',style:'min-width:280px'});
    const exportLink=(photos,label)=>{ const a=h('a',{class:'ghost',style:'text-decoration:none;color:inherit',onclick:e=>{ if(!exportBundle(photos)) e.preventDefault() }},label);
      if(photos) a.href='/api/bundle?photos=1'; else a.href='/api/bundle'; return a };
    const out=[h('div',{class:'card'},h('h3',null,'Your devices'),table(D.mine.map(d=>devRow(d,true))),
        h('div',{class:'sub'},'A lost or stolen phone or laptop: remove it here from any of your other devices (or ask an admin). Its changes made after that don\'t count anywhere.')),
      h('div',{class:'card'},h('h3',null,'Syncing'),
        h('div',{class:'sub'},`This ${D.mode==='peer'?'computer':'server'}: `,h('span',{class:'mono'},`${(D.node||'').slice(0,12)}…`),` · sync port ${D.sync_port||'off'} · finding devices on this Wi-Fi: ${S.discovery??''}`),
        table(head('Device','Address','Last sync',''),syncs.length?syncs.map(s=>h('tr',null,h('td',null,s.name||(s.peer?s.peer.slice(0,12)+'…':'unknown device')),h('td',{class:'mono sub'},s.address||''),
            h('td',null,ago(s.at)+' ',s.ok?h('span',{class:'sub'},`received ${s.result.received}, sent ${s.result.sent}${s.result.they_denied?' · it does not know this device yet':''}${s.result.denied?' · not certified here: sent nothing':''}`)
                                     :h('span',{class:'del'},s.error||'failed')),h('td')))
          :h('tr',null,h('td',{colspan:4,class:'sub'},'No syncs yet.'))),
        S.found.length?h('div',{class:'sub',style:'margin-top:6px'},'Found on this Wi-Fi: '+S.found.map(f=>f.name||f.host).join(', ')):null,
        // admins only (the server refuses others, #32); "Sync now" with no address is a device's round, not the server's
        isAdmin()?h('form',{class:'inline',onsubmit:e=>{ e.preventDefault(); syncNow(addr.value) }},
          D.mode==='peer'?h('button',{class:'primary',type:'button',onclick:()=>syncNow('')},'Sync now'):null,
          addr,h('button',{class:'ghost'},'Sync with it')):null),
      h('div',{class:'card'},h('h3',null,'Internet'),
        h('div',{class:'sub'},N.relay?['Relay ',h('span',{class:'mono'},N.relay),` · ${N.state||''}`+(N.online?.length?` · online there: ${N.online.map(p=>D.names?.[p]||p.slice(0,8)+'…').join(', ')}`:'')]
          :'No internet relay set: devices sync only on the same network (or with files).',' Everything that passes the relay is end-to-end encrypted between devices: it can\'t read plant data.'),
        isManager()?h('form',{class:'inline',style:'margin-top:6px',onsubmit:e=>{ e.preventDefault(); setRelay(relay.value) }},relay,h('button',{class:'ghost'},'Save')):null),
      isManager()?h('div',{class:'card'},h('h3',null,'Plant name'),h('div',{class:'sub'},'Shown next to Walkdown on every device. Leave it empty for none.'),
        h('form',{class:'inline',style:'margin-top:6px',onsubmit:e=>{ e.preventDefault(); setPlantName(plant.value) }},plant,h('button',{class:'ghost'},'Save'))):null,
      h('div',{class:'card'},h('h3',null,'Bundle files'),h('div',{class:'sub'},'A bundle carries the plant log (optionally with photos) by USB or messaging, where Wi-Fi sync can\'t reach. It is not encrypted: treat it like a copy of the database.'),
        h('div',{class:'row',style:'margin-top:8px'},isAdmin()?[exportLink(0,'Export bundle'),exportLink(1,'Export with photos')]:null,
          h('label',{class:'ghost',style:'cursor:pointer'},'Import a bundle',h('input',{type:'file',accept:'.kksbundle',hidden:true,onchange:e=>importBundle(e.currentTarget)}))))];
    // the QR code shown and the devices waiting on the Wi-Fi stay through a rebuild of the page (their own polls keep
    // them current): their buttons are what an admin presses one after the other, and a rebuild comes with every sync.
    // An invite that has ended goes back to the button, as before; so does a waiting list with a password form left
    // open in it (being typed in, there is no rebuild): the list is not brought up to date under a form.
    const T=mainFor(g), kept=id=>T===$('#main')?$('#'+id)?.closest('#main > .card'):null;
    if(isAdmin()) out.push((!$('#invstate[data-ended]')&&kept('invite'))||h('div',{class:'card'},h('h3',null,'Add a device with a QR code'),
        h('div',{class:'sub'},`For someone next to you on the same network: they choose "Join with a QR code" when they set up the app and scan this. You then see who asks and accept; their device syncs the plant from this ${K.cfg?.app?'phone':D.mode==='peer'?'computer':'server'}. No files needed. The code works once, for 15 minutes.`),
        h('div',{id:'invite'},qrButton())),
      (!$('#lobby form')&&kept('lobby'))||h('div',{class:'card'},h('h3',null,'Waiting to join'),h('div',{class:'sub'},'Devices on this Wi-Fi that asked without a code (“Ask an admin on this Wi-Fi”). Accept only if the code next to the name is the one on their screen.'),h('div',{id:'lobby'})),
      h('div',{class:'card'},h('h3',null,'Add a computer from a join request'),
        h('div',{class:'sub'},'Someone set up the app on their laptop and gave you a ',h('span',{class:'mono'},'.kksjoin'),' file. Importing it certifies that laptop; then give them a bundle (export above) to import, or let it sync on the same Wi-Fi.'),
        h('label',{class:'primary',style:'display:inline-block;margin-top:8px;cursor:pointer'},'Import join request',h('input',{type:'file',accept:'.kksjoin,.json',hidden:true,onchange:e=>importJoin(e.currentTarget)})),h('div',{id:'joinOwn'})),
      h('div',{class:'card',id:'allDevices'},h('h3',null,'All devices'),hiddenBar(D.all.some(d=>d.revoked&&!d.hidden),D.hidden||0),table(D.all.map(d=>devRow(d,false)))));
    put(T,out);
    if(isAdmin()) pollLobby();
  },
  async history(g,before){
    const R=(await K.api('/api/revisions'+(before?`?before=${before}`:''))).revisions;
    const str=v=>String(v??''), add=t=>h('span',{class:'add'},t), del=t=>h('span',{class:'del'},t);
    const summary=r=>{ const a=r.after?JSON.parse(r.after):null, b=r.before?JSON.parse(r.before):null;
      if(r.entity==='user') return str(r.note);
      if(r.entity==='sheet') return [h('span',{class:'mono'},str(r.key)),' '+str(r.note)];
      if(r.entity==='link'){ const [p,s,k]=JSON.parse(r.key); return [a?add('linked'):del('unlinked'),` ${str(k)} · proc ${str(p)} step ${s}`] }
      if(r.entity==='added_tag'){ const t=a||b; return [a?add('tag marked'):del('marked tag removed'),` ${t.isa||''} ${(t.kks||'(no code)')+(t.suffix||'')} on ${str(t.sheet)}`] }
      if(r.entity==='photo') return a?[add('photo added'),' '+str(a.kks)]:[del('photo removed'),' '+(b?.kks||'')];
      if(r.entity==='equipment'){ const keys=[...new Set([...Object.keys(a||{}),...Object.keys(b||{})])].filter(k=>JSON.stringify((a||{})[k])!==JSON.stringify((b||{})[k]));
        return [`${str(r.key)}: `,keys.map((k,i)=>[i?' · ':'',`${k} `,val((b||{})[k]),' → ',val((a||{})[k])])] }
      return [`${str(r.entity)} ${str(r.key)}: `,val(b),' → ',val(a)] };
    put(mainFor(g),h('p',{class:'sub'},'Every applied change, newest first. ',h('b',null,'Revert'),' undoes one change. ',h('b',null,'Restore to here'),' puts all data (notes, locations, photos, links, reviews) back to how it was right after that change. Both are new entries themselves, so they can be undone too. Accounts are not affected.'),
      table(head('Rev','When','By','Change',''),R.map(r=>h('tr',null,h('td',{class:'mono'},r.rev),h('td',{class:'sub'},when(r.ts)),h('td',null,r.full_name?K.userText(r.full_name):r.username||'server console'),
        h('td',null,summary(r),r.note&&!['user','sheet'].includes(r.entity)?[' ',h('span',{class:'sub'},'(',K.userText(r.note),')')]:null),
        h('td',{class:'row'},!['user','sheet'].includes(r.entity)?[h('button',{class:'ghost',onclick:()=>revert(String(r.hid))},'Revert'),h('button',{class:'ghost',onclick:()=>restoreTo(String(r.hid),r.rev)},'Restore to here')]:null)))),
      R.length?h('div',{class:'row',style:'margin-top:10px'},R.length===100?h('button',{class:'ghost',onclick:()=>VIEWS.history(++SHOW_GEN,R[R.length-1].rev)},'Older →'):null,
                                                          isAdmin()?h('button',{class:'danger',onclick:()=>restoreTo(0)},'Restore to before any logged change'):null)
              :h('p',{class:'sub'},'No changes yet.'));
  },
  async drawings(g){
    const D=await K.api('/api/sheets'), imp=D.importer, job=D.job;
    const busy=job?.state==='running', ids=new Set(D.sheets.map(s=>s.id)), pd=D.plant_data||{};
    const rotations=(props,auto)=>h('select',props,h('option',{value:'auto'},auto),['0','90','180','270'].map(v=>h('option',{value:v},v+'°')));
    const card=h('div',{class:'card'},h('h3',null,'Add a drawing'));
    if(!imp.available) card.append(h('div',{class:'warn bad'},`The importer isn't set up on the server: ${imp.error??''}`),
      h('div',{class:'sub'},'The server\'s ',h('span',{class:'mono'},'kks-import'),' is installed with it (',h('span',{class:'mono'},'deploy/install-server-user.sh'),'; config key ',
        h('span',{class:'mono'},'importer'),'). Then reload this page.'));
    else{ const F=h('form',{id:'impForm',onsubmit:e=>{ e.preventDefault(); startImport(F) }},
        h('div',{class:'row'},h('input',{type:'file',name:'pdf',accept:'application/pdf,.pdf',required:true,onchange:e=>impFile(e.currentTarget)}),
          h('input',{name:'name',placeholder:'Name, e.g. Condensate System',required:true,maxlength:80,style:'flex:1;min-width:200px',oninput:e=>impName(e.currentTarget)}),
          h('input',{name:'id',placeholder:'sheet id',required:true,maxlength:24,style:'width:150px',class:'mono',oninput:e=>impId(e.currentTarget)})),
        h('div',{class:'row',style:'margin-top:8px'},h('label',null,'Orientation ',rotations({name:'rotate'},'Auto')),
          h('label',{id:'impReplace',style:'display:none'},h('input',{type:'checkbox',name:'replace'}),' Replace the existing sheet with this id'),
          h('button',{class:'primary',disabled:busy},'Import')),
        h('div',{class:'sub',style:'margin-top:6px'},'Vector PDFs plotted from AutoCAD only (scans won\'t work); page 1 is read. Takes about a minute. The tag list is backed up first and put back if the import fails.'));
      card.append(F) }
    put(mainFor(g),h('div',{class:'sub',style:'margin-bottom:8px'},`${pd.version?`Plant data version ${pd.version}`:'No plant data published yet'}: every import or removal publishes a new version, and every device gets it by sync.`),
      card,h('div',{id:'job'}),
      table(head('Drawing','Id','Tags',''),D.sheets.map(s=>{
        const rot=s.has_source&&imp.available?rotations({id:'rot-'+s.id},'auto'):null;
        return h('tr',null,h('td',null,s.name,h('div',{class:'sub'},`${s.w}×${s.h} px${s.notes?.length?` · ${s.notes.length} markup note(s)`:''}`)),
          h('td',{class:'mono'},s.id),h('td',{class:'sub'},`${s.tags.auto||0} auto · ${s.tags.verified||0} verified · ${s.tags.review||0} to review`),
          h('td',{class:'row'},appLink('/?sheet='+encodeURIComponent(s.id),{class:'ghost',style:'text-decoration:none;color:inherit'},'Open'),
            rot?[rot,h('button',{class:'ghost',disabled:busy,onclick:()=>reimport(s.id,rot.value)},'Re-import')]:null,
            h('button',{class:'danger',disabled:busy,onclick:()=>removeSheet(s.id,s.name)},'Remove')))})),
      h('p',{class:'sub'},'Remove takes the sheet and its tags out of the app. The image, tag list and uploaded PDF stay in the server\'s backups folder. Notes, photos and procedure links are stored per KKS, so they come back if the sheet is imported again.'));
    window._sheetIds=ids; renderJob(job);
    if(busy) pollJob();
  },
  async board(g){
    // every member sees names and numbers only (core api leaderboard: no usernames, roles or IDs)
    const B=await K.api('/api/leaderboard'), kinds=B.kinds||{}, P=B.people||[];
    const pct=x=>x==null?'–':Math.round(x*100)+' %';
    const what=p=>Object.entries(p.kinds||{}).filter(([,v])=>v.total).map(([k,v])=>h('div',null,`${kinds[k]||k}: ${v.approved} approved`+(v.rejected?`, ${v.rejected} rejected`:'')+(v.pending?`, ${v.pending} waiting`:'')));
    put(mainFor(g),h('p',{class:'sub'},'Everyone who contributed, by approved contributions. Approved changes include an admin\'s own (applied without review). Ratio: approved per rejected.'),
      P.length?table(head('#','Name','Approved','Rejected','Ratio','Approval rate','Waiting','What','Last contribution'),P.map(p=>h('tr',{'data-key':p.key},
        h('td',{class:'mono'},p.rank),h('td',null,p.name),h('td',null,h('b',null,p.approved)),h('td',null,p.rejected),
        h('td',null,p.ratio==null?(p.approved?'no rejections':'–'):p.ratio.toFixed(1)),h('td',null,pct(p.approval_rate)),h('td',null,p.pending),
        h('td',{class:'sub'},what(p)),h('td',{class:'sub'},p.last?`${when(p.last)} (${K.ago(p.last)})`:'')))):h('p',{class:'sub'},'No contributions yet.'));
  },
  async updates(g){ put(mainFor(g),h('div',{id:'upd'},h('p',{class:'sub'},'Checking…'))); await renderUpdate() },
  async account(g){
    if(K.online){ try{ ME=await K.api('/api/me') }catch(e){ if(e.status===401) return location.reload() } }   // (signed out meanwhile, e.g. from another browser)
    const sw=!!navigator.serviceWorker?.controller, secure=window.isSecureContext;
    const lease=await K.idb.get('me');
    const D=h('form',{class:'inline',onsubmit:e=>{ e.preventDefault(); saveDetails(D) }},
      h('input',{name:'full_name',placeholder:'Full name',value:ME.user.full_name??'',required:true,maxlength:80,style:'min-width:220px'}),
      h('input',{name:'position',placeholder:'Position (optional)',value:ME.user.position??'',maxlength:80}),h('button',{class:'primary'},'Save'));
    const P=h('form',{class:'inline',onsubmit:e=>{ e.preventDefault(); changePw(P) }},
      h('input',{type:'password',name:'old',placeholder:'current password',autocomplete:'current-password',required:true}),
      h('input',{type:'password',name:'new',placeholder:'new password (10+)',autocomplete:'new-password',required:true,minlength:10}),h('button',{class:'primary'},'Change password'));
    // "Sign out my other sessions" asks for the password (the user, 2026-10-13): a stolen sign-in alone must not end the owner's
    const O=h('form',{class:'inline',onsubmit:e=>{ e.preventDefault(); signOutOthers(O) }},
      h('input',{type:'password',name:'password',placeholder:'your password','aria-label':'Your password',autocomplete:'current-password',required:true}),h('button',{class:'ghost'},'Sign out my other sessions'));
    const out=[h('div',{class:'card'},h('h3',null,'Your details'),ME.user.full_name?null:h('div',{class:'warn'},'Add your full name, so others can tell whose account this is.'),D,
        h('div',{class:'sub'},'Username ',h('span',{class:'mono'},ME.user.username),` · ${ME.user.role}`)),
      h('div',{class:'card server-only'},h('h3',null,'Password'),P),
      // every web sign-in of this account but this one (the count comes with /api/me: said only while connected)
      h('div',{class:'card server-only',id:'sessions'},h('h3',null,'Web sign-ins'),
        K.online&&ME.sessions?h('div',{id:'sessionCount'},ME.sessions>1?`Your account is signed in ${ME.sessions} times on the web: here and in ${ME.sessions-1} other browser${ME.sessions===2?'':'s'} or device${ME.sessions===2?'':'s'}.`:'Your account is signed in on the web here only.'):null,
        O,
        h('div',{class:'sub'},`Ends every other web sign-in of yours at once, for example on a phone you lost or a computer others use. It asks for your password, so that nobody who got hold of a sign-in of yours can end yours and keep theirs. This one stays. Your password and your devices with the app are unchanged. A browser that is offline is signed out when it next reaches the server (within ${ME.offline_days} days: its offline copy lasts no longer).`))];
    if(ME.transfer_offer) out.push(h('div',{class:'card'},h('h3',null,'The manager wants to hand the manager role to you'),
      h('div',{class:'sub'},'You would become the single top account. The current manager becomes an admin.'),
      h('div',{class:'row',style:'margin-top:8px'},h('button',{class:'primary',onclick:()=>mgr('accept')},'Accept'),h('button',{class:'ghost',onclick:()=>mgr('decline')},'Decline'))));
    if(isManager()){
      const t=ME.transfer_pending;
      const T=h('form',{class:'inline',onsubmit:e=>{ e.preventDefault(); mgr('transfer',{username:T.username.value,password:T.password.value}) }},
        h('input',{name:'username',placeholder:'admin username',required:true}),
        h('input',{type:'password',name:'password',placeholder:'your password',autocomplete:'current-password',required:true}),h('button',{class:'primary'},'Offer role'));
      out.push(h('div',{class:'card server-only'},h('h3',null,'Hand over the manager role'),
        t?h('div',null,'Offered to ',h('b',null,t.to_name),`, waiting for them to accept (until ${when(t.expires)}). `,h('button',{class:'ghost',onclick:()=>mgr('cancel')},'Cancel offer'))
         :[h('div',{class:'sub'},'Only to an existing admin. They must accept; you then become an admin. If the manager account is ever lost, whoever runs the server can name another account manager with ',
             h('span',{class:'mono'},'kks-server reset-manager --user NAME'),'.'),T]));
    }
    await K.offline.load(); out.push(K.offline.card());
    out.push(h('div',{class:'card server-only'},h('h3',null,'This device'),table(
        h('tr',null,h('td',null,'Offline app'),h('td',null,sw?'installed: drawings and data you have opened work without the server (all of it with the offline copy above)':secure?'installing… reload once'
          :[h('span',{class:'del'},'not available'),': needs HTTPS (or localhost). Over plain http on the LAN the page works only while connected.'])),
        h('tr',null,h('td',null,'Offline access until'),h('td',null,(lease?new Date(lease.lease_until).toLocaleString():'-')+' ',h('span',{class:'sub'},`(renewed each time you connect; ${ME.offline_days} days)`))),
        h('tr',null,h('td',null,'Queued changes'),h('td',null,K.outbox.length))),
      h('div',{class:'row',style:'margin-top:8px'},h('button',{class:'ghost',onclick:()=>K.flush()},'Sync now'),h('button',{class:'danger',onclick:()=>K.logout()},'Log out and remove plant data from this device'))));
    put(mainFor(g),out);
  },
};

// ---------- drawings ----------
const slug=v=>v.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'').slice(0,24);
let idTouched=false;
function impFile(inp){ const f=inp.files[0], F=inp.form; if(!f) return; if(!F.name.value) F.name.value=f.name.replace(/\.pdf$/i,'').replace(/[_]+/g,' ').trim(); if(!idTouched){ F.id.value=slug(F.name.value); impId(F.id,true) } }
function impName(inp){ if(!idTouched){ inp.form.id.value=slug(inp.value); impId(inp.form.id,true) } }
function impId(inp,auto){ if(!auto) idTouched=true; $('#impReplace').style.display=window._sheetIds?.has(inp.value)?'':'none' }
async function startImport(F){
  const f=F.pdf.files[0]; if(!f) return;
  const q=new URLSearchParams({id:F.id.value.trim(),name:F.name.value.trim(),rotate:F.rotate.value,replace:F.replace.checked?'1':'0'});
  if(F.replace.checked&&!await K.confirm(`Replace sheet "${F.id.value}"?`,'Its tags are re-read from this PDF (the current ones are backed up).','Replace sheet')) return;
  toast('Uploading…');
  try{
    const r=await fetch('/api/sheets/import?'+q,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/pdf'},body:f});
    const d=await r.json().catch(()=>({})); if(!r.ok) throw K.apiError(r.status,d);
    idTouched=false; await show('drawings');
  }catch(e){ toast(K.isNetErr(e)?'Offline: this needs the server.':e.message) }
}
async function reimport(id,rotate){
  if(!await K.confirm(`Re-read sheet "${id}"?`,`Its tags are read again from its stored PDF (orientation: ${rotate}). The current tags are backed up.`,'Re-read sheet')) return;
  await act(()=>K.api('/api/sheets/reimport',{id,rotate}),'Import started');
}
async function removeSheet(id,name){ await K.confirm(`Remove "${name}" (${id}) from the app?`,'Its drawing and tags leave every device once they sync (a backup is kept on the server).','Remove sheet')&&act(()=>K.api(`/api/sheets/${encodeURIComponent(id)}/remove`,{}),'Sheet removed') }
function renderJob(job){
  const el=$('#job'); if(!el||!job) return;
  const r=job.result, title={running:'Importing…',done:'Import finished',failed:'Import failed'}[job.state], str=v=>String(v??'');
  const card=h('div',{class:'card'},h('h3',null,`${title} · ${str(job.name)} (${str(job.sheet)})`),
    h('div',{class:'sub'},`by ${str(job.by)} · orientation ${str(job.rotate)}${job.state==='running'?' · this page updates by itself':''}`),
    h('pre',{class:'linkbox',style:'max-height:220px;overflow:auto;white-space:pre-wrap'},job.log.join('\n')));
  if(job.state==='done'&&r){
    const back=(r.rotation+180)%360;
    card.append(h('div',null,h('b',null,String(r.auto)),' tags read automatically, ',h('b',null,String(r.review)),` in the review queue${r.notes?`, ${r.notes} markup note(s)`:''}.${job.version?` Published as plant data version ${job.version}.`:''}`),
      h('div',{class:'sub',style:'margin:6px 0'},'Check the preview is upright. Auto orientation retries sheets that read badly, but it isn\'t guaranteed.'),
      h('img',{src:`data/sheets/${r.id}.png?v=${job.finished}`,alt:'',style:'width:100%;max-height:420px;object-fit:contain;background:#fff;border-radius:4px',onclick:e=>lightbox(e.currentTarget.src)}),
      h('div',{class:'row',style:'margin-top:8px'},appLink('/?sheet='+encodeURIComponent(r.id),{class:'primary',style:'text-decoration:none'},'Open in viewer'),
        h('button',{class:'ghost',onclick:()=>reimport(r.id,String(back))},`Upside down? Re-import rotated to ${back}°`)));
  }
  put(el,card);
}
let pollT=null;
function pollJob(){ clearTimeout(pollT); pollT=setTimeout(async()=>{
  if(tab!=='drawings') return;
  try{ const {job}=await K.api('/api/sheets/job'); if(job?.state==='running'){ renderJob(job); pollJob() } else show('drawings') }catch(e){ pollJob() }
},1500) }

// ---------- actions ----------
// "Use this one" rejects the other photos of its kind for good: asked first, with how many (#365; the same words as
// the apps)
async function pickPhoto(id,code,label,others){
  const kind=label.toLowerCase(), n=others===1?'the other':`the other ${others}`;
  if(!await K.confirm(`Reject ${n} ${others===1?'photo':'photos'}?`,`Using #${id}${code?' for '+code:''} rejects ${others===1?'the other '+kind:`the other ${others} ${kind}s`} proposed for it. The submitters see that ${others===1?'it was':'they were'} rejected; this can't be undone.`,`Use this one and reject ${n}`)) return;
  return decide(id,'pick');
}
async function decide(id,action,force){
  let note='';
  if(action==='reject'){ const a=await askDanger('Reject this proposal?','The submitter sees that it was rejected, and the reason if you give one. It can\'t be decided again.','Reject','reason'+id); if(!a) return; note=a.note }
  if(force&&!await K.confirm('Overwrite the current value?','This proposal replaces the newer value now in use.','Overwrite')) return;
  const ek=document.getElementById('ek-'+id), ei=document.getElementById('ei-'+id);   // hand-marked tag: approve with the edited code
  const edit=ek&&action==='approve'?{kks:ek.value.trim().toUpperCase(),isa:ei.value.trim().toUpperCase()}:undefined;
  await act(()=>K.api(`/api/submissions/${id}/${action}`,{force:!!force,note,edit}),{approve:'Approved',pick:'Photo chosen, the others of its kind rejected',reject:'Rejected'}[action]);
}
// A question before something that can't be taken back (rejections): the page's own dialog (K.confirm). With
// `reason`: an optional reason, shown to the submitters, offered again after a cancel. -> Promise of {note} or null.
// (`reason`: the key its draft is kept under, one per proposal or selection: a reason typed for one never shows for another)
const askDanger=(title,text,action,reason)=>K.confirm(title,text,action,reason?{note:'Reason (optional, shown to the submitters)',draft:reason}:{});
// the bar sticks to the bottom of the window: a control the keyboard moves to stays above it (scroll-padding for the
// browser's own scrolling; a nudge for what lands under it anyway)
document.addEventListener('focusin',e=>{ const bar=$('#pickbar'); if(!bar||bar.contains(e.target)) return;
  const b=bar.getBoundingClientRect(), r=e.target.getBoundingClientRect();
  if(r.bottom>b.top-8&&r.top<b.bottom) scrollBy(0,r.bottom-b.top+16) });
function padForBar(){ const bar=$('#pickbar'); document.documentElement.style.scrollPaddingBottom=bar?bar.offsetHeight+16+'px':'' }
// the bar under Approvals: how many are ticked; its buttons only with something ticked; "Select all" ticked when all are
function pickedBar(){
  const n=PICKED.size, N=OPEN_SUBS.size, all=$('#pickAll'); if(!all) return;
  all.checked=N>0&&n===N; all.indeterminate=n>0&&n<N;
  $('#pickN').textContent=n?`${n} selected`:'None selected';
  for(const b of [$('#pickOk'),$('#pickNo')]){ b.disabled=!n||deciding; b.textContent=(b.id==='pickOk'?'Approve':'Reject')+' selected'+(n?` (${n})`:'') }
}
// Approve or reject every ticked proposal, oldest first, each with its own request (as its own button sends it: a marked
// tag with the code in its fields). Reject asks once, with one reason for all. A held one (it clashes with the value as
// it is now) is not approved here: it needs its own "Overwrite with proposal". Says how many went and why others didn't.
let deciding=false;
async function decideMany(action){
  if(deciding) return;
  const ids=[...document.querySelectorAll('#main label.pick input:checked')].map(c=>+c.dataset.id).filter(id=>PICKED.has(id)&&OPEN_SUBS.has(id))
    .sort((a,b)=>((OPEN_SUBS.get(a).created||0)-(OPEN_SUBS.get(b).created||0))||a-b);
  if(!ids.length){ toast('Nothing selected'); return }
  const n=ids.length, of=n===1?'1 proposal':`${n} proposals`;
  // a marked tag's corrected code, read now: the page is made again while the batch runs (a sync, another tab), and
  // its fields then hold the code as proposed, or are gone
  const edits=new Map();
  if(action==='approve') for(const id of ids){ const ek=document.getElementById('ek-'+id), ei=document.getElementById('ei-'+id);
    if(ek) edits.set(id,{kks:ek.value.trim().toUpperCase(),isa:(ei?.value??'').trim().toUpperCase()}) }
  let note='';
  if(action==='reject'){ const a=await askDanger(`Reject ${of}?`,'Each one is rejected as its own Reject button does. The submitters see that it was rejected, and the reason if you give one.',`Reject ${of}`,'reason'+[...ids].join(','));
    if(!a) return; note=a.note }
  if(deciding) return;      // (a second question answered while the first one's batch runs)
  deciding=true;
  const btns=[$('#pickOk'),$('#pickNo')]; btns.forEach(b=>{ if(b) b.disabled=true });
  let done=0, offline=[], out=null; const held=[], competing=[], failedL=[], gone=[], locked=[];
  try{
    for(const id of ids){
      const s=OPEN_SUBS.get(id);
      if(!s||!PICKED.has(id)){ gone.push(id); continue }     // decided elsewhere or unticked since the button (or the question)
      if(action==='approve'&&s?.admin_only){ locked.push(id); continue }
      if(action==='approve'&&(s?.conflicts?.length||s?.status==='conflict')){ held.push(id); continue }
      if(action==='approve'&&COMPETING.has(id)){ competing.push(id); continue }
      const edit=edits.get(id);
      const pn=$('#pickN'); if(pn) pn.textContent=`${action==='approve'?'Approving':'Rejecting'} ${done+failedL.length+1} of ${n}…`;   // (no bar: another tab was opened meanwhile; the batch goes on and its result is said)
      try{ await K.api(`/api/submissions/${id}/${action}`,{force:false,note,edit}); done++; PICKED.delete(id) }
      catch(e){ if(e.status===401){ out=e; break } if(K.isNetErr(e)){ offline=ids.slice(ids.indexOf(id)).filter(i=>!held.includes(i)&&!competing.includes(i)&&!gone.includes(i)&&!locked.includes(i)); break } failedL.push([`#${id}`,e.message]) }
    }
  }finally{ deciding=false }
  const L=[`${action==='approve'?'Approved':'Rejected'} ${done} of ${n}.`];
  if(held.length) L.push(`Not approved: ${held.map(i=>'#'+i).join(', ')} clash${held.length===1?'es':''} with the value as it is now; decide ${held.length===1?'it':'them'} on ${held.length===1?'its':'their'} own.`);
  if(locked.length) L.push(`Not approved: ${locked.map(i=>'#'+i).join(', ')}: members can no longer change descriptions and valve types; reject ${locked.length===1?'it':'them'}.`);
  if(competing.length) L.push(`Not approved: ${competing.map(i=>'#'+i).join(', ')}: several photos of one kind compete for ${competing.length===1?'its':'their'} code; choose with “Use this one”.`);
  if(gone.length) L.push(`No longer waiting or no longer ticked: ${gone.map(i=>'#'+i).join(', ')}.`);
  if(failedL.length) L.push('Not done: '+grouped(failedL));
  if(out) L.push('Stopped there. '+out.message);
  if(offline.length) L.push(`Couldn't reach the server: ${offline.length} not decided (${offline.map(i=>'#'+i).join(', ')}). They stay ticked; try again when you're back online.`);
  LAST_SAID=L.join(' '); toast(LAST_SAID);
  if(out&&await K.api('/api/me').then(()=>false,x=>x.status===401)){ location.reload(); return }    // signed out meanwhile: the sign-in screen
  await rebuild();
}
// removed devices and people: hidden from the lists (display only: the log, History and the leaderboard keep them)
const setHidden=(ids,hide)=>act(()=>K.api('/api/hidden',{ids,hide}),hide?'Hidden':'Shown again');
const clearRemoved=()=>act(()=>K.api('/api/hidden',{clear_removed:true}),'Removed devices and people cleared from the lists');
const hiddenBar=(any,n)=>isAdmin()&&(any||n)?h('div',{class:'row',style:'margin:6px 0'},
  any?h('button',{class:'ghost',onclick:clearRemoved},'Clear removed'):null,
  n?h('button',{class:'ghost','aria-pressed':String(SHOW_HIDDEN),onclick:()=>{ SHOW_HIDDEN=!SHOW_HIDDEN; show(tab) }},SHOW_HIDDEN?'Leave hidden out':`Show hidden (${n})`):null):null;
const vote=id=>act(()=>K.api(`/api/submissions/${id}/vote`,{}));
const withdraw=async id=>await K.confirm('Withdraw this submission?','It is taken back before anyone decides it.','Withdraw')&&act(()=>K.api(`/api/submissions/${id}/withdraw`,{}),'Withdrawn');
async function createUser(f){
  const r=await act(()=>K.api('/api/users',{username:f.username.value.trim(),role:f.role.value,full_name:f.full_name.value,position:f.position.value}),'Account created');
  if(r) put($('#newlink'),h('div',{class:'warn'},'Give this link to ',h('b',null,f.username.value),` (valid ${r.expires_days} days, works once):`,h('div',{class:'linkbox'},r.link)));
}
const setUser=(id,d)=>act(()=>K.api(`/api/users/${id}`,d),'Updated');
const setSignupCode=code=>act(()=>K.api('/api/signup-code',{code}),code?'Sign-up is on with the new code':'Sign-up is off');
// "Full Name (username, position, role, 2 devices)": who a person without an account is, for the admin to recognise
const whoIs=p=>`${p.full_name} (${[p.username,p.position,p.role,(p.devices?`${p.devices} device${p.devices===1?'':'s'}`:'no device')+(p.removed?`, ${p.removed} removed`:'')].filter(x=>x).join(', ')})`;
function decideSignup(r,action){
  if(action==='reject') return K.confirm(`Reject the request of ${r.full_name} (${r.username})?`,'It is deleted; they have to ask again.','Reject request').then(y=>y&&act(()=>K.api(`/api/signups/${r.id}/reject`,{}),'Request rejected'));
  const p=r.person;
  // never by itself: the admin says the request is that person's own
  const iso=t=>`\u2068${t}\u2069`;   // (a name in its own direction: an Arabic one doesn't turn the sentence)
  if(action==='same') return K.confirm('Approve as the same person?',`This request (sent as “${iso(r.full_name)}”) asks for the username of ${iso(whoIs(p))}.\n\nApproving as the same person lets whoever sent it act as ${iso(p.full_name)}${p.role==='admin'?', an admin':''} on the web: their submissions, their name on every change. Anyone with the sign-up code can send such a request, so check with ${iso(p.full_name)} that it is theirs.`,'Approve as the same person')
    .then(y=>y&&act(()=>K.api(`/api/signups/${r.id}/approve`,{person:p.person}),`Approved: ${p.username} can sign in on the web as the same person`));
  let username=r.username;
  if(r.taken){ username=prompt(`The username ${r.username} exists already. Approve ${r.full_name} with which username? (Tell them: they sign in with it.)`,''); if(!username) return }
  return act(()=>K.api(`/api/signups/${r.id}/approve`,{username}),`Approved: ${username} can sign in now`);
}
// Account requests, several at once. Approve selected approves only the plain ones (the username is free and asked for
// once): the others need their own button, which asks the admin what to do. Reject selected asks once.
function suBar(){
  const all=[...document.querySelectorAll('#signups input.supick')], n=all.filter(c=>c.checked).length, a=$('#suAll');
  if(a){ a.checked=all.length>0&&n===all.length; a.indeterminate=n>0&&n<all.length }
  const N=$('#suN'); if(N) N.textContent=n?`${n} selected`:'None selected';
  for(const b of [$('#suOk'),$('#suNo')]) if(b){ b.disabled=!n||decidingSu; b.textContent=(b.id==='suOk'?'Approve':'Reject')+' selected'+(n?` (${n})`:'') }
}
let decidingSu=false;
async function decideSignups(reqs,action){
  if(decidingSu) return;
  const ids=new Set([...document.querySelectorAll('#signups input.supick:checked')].map(c=>c.dataset.id));
  const L=reqs.filter(r=>ids.has(String(r.id))); if(!L.length){ toast('Nothing selected'); return }
  const of=L.length===1?'1 request':L.length+' requests';
  if(action==='reject'&&!await askDanger(`Reject ${of}?`,`${L.length===1?'It is':'They are'} deleted; the ${L.length===1?'person has':'people have'} to ask again.`,`Reject ${of}`,false)) return;
  const plain=r=>!r.person&&!r.taken&&!(r.same>1), skip=action==='approve'?L.filter(r=>!plain(r)):[];
  let done=0, off=[], out401=null; const bad=[];
  if(decidingSu) return;
  decidingSu=true; for(const b of [$('#suOk'),$('#suNo')]) if(b) b.disabled=true;
  try{
  for(const r of L){
    if(skip.includes(r)) continue;
    try{ await K.api(`/api/signups/${r.id}/${action}`,{}); done++; SU_PICKED.delete(String(r.id)) }
    catch(e){ if(e.status===401){ out401=e; break } if(K.isNetErr(e)){ off=L.slice(L.indexOf(r)).filter(x=>!skip.includes(x)); break } bad.push([r.username,e.message]) }
  }
  }finally{ decidingSu=false }
  const out=[`${action==='approve'?'Approved':'Rejected'} ${done} of ${L.length}.`];
  if(skip.length) out.push(`Not approved: ${skip.map(r=>r.username).join(', ')} (the username is taken or asked for more than once): use ${skip.length===1?'its':'their'} own button.`);
  if(bad.length) out.push('Not done: '+grouped(bad));
  if(out401) out.push('Stopped there. '+out401.message);
  if(off.length) out.push(`Couldn't reach the server: ${off.length} not decided (${off.map(r=>r.username).join(', ')}). They stay ticked; try again when you're back online.`);
  toast(out.join(' '));
  if(out401&&await K.api('/api/me').then(()=>false,x=>x.status===401)){ location.reload(); return }
  await rebuild();
}
const exportBundle=photos=>{ if(!K.native) return true; K.native.saveApi('plant.kksbundle','/api/bundle'+(photos?'?photos=1':'')); return false };
const setPerson=(pid,d)=>act(()=>K.api(`/api/persons/${pid}`,d),'Updated');
const syncNow=address=>act(()=>K.api('/api/sync/now',{address}),'Synced');
const setPlantName=name=>act(async()=>{await K.api('/api/settings/plant',{name}); if(K.cfg) K.cfg.plant_name=name.trim();
  document.title=(name.trim()?name.trim()+' — ':'')+'Walkdown'},name.trim()?'Plant name saved: every device shows it after its next sync':'Plant name removed');
const setRelay=url=>act(()=>K.api('/api/settings/relay',{url}),url?'Relay saved: every device learns it at its next sync':'Relay removed');
async function importBundle(inp){ const f=inp.files[0]; if(!f) return; try{ const r=await K.importBundle(f); toast(`Imported ${r.entries} entries, ${r.photos} photos`); rebuild() }catch(e){ toast(e.message) } }
// ---------- join by invite (QR code, or asked on the Wi-Fi without one): PROTOCOL-v2.md §16 ----------
let lobbyTimer=null;
// Each device waiting is one row, kept as long as what it shows is the same (data-lk; not when it last asked, `seen`,
// which changes with each of its asks, every 2 s), so that
// a press on another row's button is not lost to the list being made again (an admin accepting one, then the next)
async function pollLobby(){
  clearTimeout(lobbyTimer);
  const el=$('#lobby'); if(!el) return;          // left the Devices page
  let r; try{ r=await K.api('/api/join-requests') }catch(e){ if(!el.querySelector('form')) put(el,h('div',{class:'sub'},e.message)); return }   // (not under a form, as below)
  const str=v=>String(v??''), rows=new Map([...el.children].map(x=>[x.dataset.lk,x]));
  // (not under a password being typed for one's own device: once the form is gone)
  if(!el.querySelector('form')){
    put(el,r.requests.length?r.requests.map(q=>{const x=q.request, c=str(q.code), lk=JSON.stringify([q.device,q.code,q.request,q.existing,q.needs_position]);return rows.get(lk)||h('div',{class:'row',style:'margin-top:8px;align-items:center','data-lk':lk,'data-device':str(q.device)},
      h('span',{style:'font-family:var(--mono);font-size:18px;letter-spacing:2px'},K.codeGroups(c)),
      h('span',null,h('b',null,K.userText(x.full_name)),` (${str(x.username)}`,x.position?[', ',K.userText(x.position)]:null,') · “',K.userText(x.label||'?'),'”',
        q.existing?[h('br'),h('span',{class:'sub'},K.userText(q.existing.full_name),` (${str(q.existing.username)}, ${str(q.existing.role)}) already exists: accepting adds this device as theirs.`)]:null,
        q.needs_position?h('div',{class:'warn needs-position'},noPosition(x.full_name)):null),
      h('span',{class:'row'},h('button',{class:'primary',disabled:!!q.needs_position,onclick:e=>{ const b=e.currentTarget.parentNode, row=b.parentNode;
          // (Cancel: the row is made again with its buttons)
          return mineName(q.existing?.username)?ownPassword(b,'Accept',pw=>decideLobby(q.device,'accept',true,pw),()=>{ delete row.dataset.lk; pollLobby() })
            :decideLobby(q.device,'accept',!!q.existing) }},'Accept'),
        h('button',{class:'ghost',onclick:()=>decideLobby(q.device,'refuse')},'Refuse')))})
      :rows.get('none')||h('div',{class:'sub',style:'margin-top:6px','data-lk':'none'},'Nobody is waiting.')) }
  clearTimeout(lobbyTimer); lobbyTimer=setTimeout(pollLobby,2000);   // (one loop, also when a poll was started while another waited)
}
// every new member needs a position (core certify refuses one without): the request has to be sent again with it
const noPosition=name=>`No position (job title) given. Every new member needs one: ask ${String(name??'them')} to send a new request with their position.`;
async function decideLobby(device,action,existing,password){
  try{ const r=await K.api(`/api/join-requests/${encodeURIComponent(device)}`,{action,existing_ok:!!existing,...(password===undefined?{}:{password})}); toast(action==='accept'?`Accepted ${r.username}: their device gets the plant over the Wi-Fi now`:'Refused');
    // its row goes now (with the password form, if it had one); the others stay as they are
    for(const x of $('#lobby')?.children||[]) if(x.dataset.device===device){ x.remove(); break }
    pollLobby() }catch(e){ await failed(e) }
}
// A device for one's own person, on a server, is added only with the account's password (the user, 2026-10-14): a
// stolen sign-in of an admin or the manager must not give its holder a device of theirs, which could then remove
// their other devices. The server decides (by the person the join request names); this only asks in time. The apps
// (peer) ask nothing: there a device speaks for itself. An admin adding somebody else's device keeps the rules as
// they were.
const mineName=u=>K.cfg?.mode==='server'&&u!=null&&String(u).toLowerCase()===String(ME.user.username).toLowerCase();
// the form in `box`: send(password) -> a promise (a wrong password: said, and the form stays); back: Cancel
function ownPassword(box,label,send,back){
  const F=h('form',{class:'inline',onsubmit:e=>{ e.preventDefault(); once(F,()=>send(F.password.value)) }},
    h('input',{type:'password',name:'password',placeholder:'your password','aria-label':'Your password',autocomplete:'current-password',required:true}),
    h('button',{class:'primary'},label),h('button',{class:'ghost',type:'button',onclick:()=>{ put(box); back() }},'Cancel'));
  put(box,F,h('div',{class:'sub'},'This adds a device of your own. Your password, so that nobody who got hold of a sign-in of yours can give themselves a device as you.'));
  F.password.focus();
}
async function qrSvg(text){   // zxing-cpp in WebAssembly (decision 0037), error correction M, quiet zone included
  const {qrWrite}=await import('/kks-wasm.js'), q=await qrWrite(text), n=q.side; let d='';
  for(let y=0;y<n;y++) for(let x=0;x<n;x++) if(q.modules[y*n+x]<128) d+=`M${x},${y}h1v1h-1z`;
  return K.svg('svg',{viewBox:`0 0 ${n} ${n}`,width:280,height:280,'shape-rendering':'crispEdges',role:'img','aria-label':'Invite QR code',
    style:'background:#fff;border-radius:6px;display:block;max-width:100%;height:auto'},K.svg('path',{d,fill:'#000'}));
}
const qrButton=()=>h('button',{class:'primary',style:'margin-top:8px',onclick:()=>startInvite()},'Show QR code');
let inviteTimer=null;
async function startInvite(){
  clearTimeout(inviteTimer);
  let r; try{ r=await K.api('/api/invites',{}) }catch(e){ return toast(e.message) }
  const tok=r.invite.token, box=$('#invite');
  const qr=await qrSvg(r.code);
  put(box,h('div',{class:'row',style:'align-items:flex-start;margin-top:8px'},h('div',null,qr),
    h('div',{style:'flex:1;min-width:220px'},h('div',{class:'sub'},`Plant ${r.invite.plant||''} · reachable at ${r.invite.addrs.join(', ')}`),
      h('div',{id:'invstate',style:'margin:8px 0'},'Waiting for a device to scan it…'),
      h('details',null,h('summary',{class:'sub',style:'cursor:pointer'},'No camera? Copy the code instead'),
        h('textarea',{readonly:true,rows:4,style:'width:100%;font-family:var(--mono);font-size:11px',onclick:e=>e.currentTarget.select()},r.code),' ',
        h('button',{class:'ghost',onclick:()=>navigator.clipboard.writeText(r.code).then(()=>toast('Copied the invite code'))},'Copy')),
      h('button',{class:'ghost',style:'margin-top:8px',onclick:()=>cancelInvite(tok)},'Cancel'))));
  pollInvite(tok);
}
async function pollInvite(tok){
  const el=$('#invstate'); if(!el) return;            // left the Devices page
  let st; try{ st=await K.api(`/api/invites/${tok}`) }catch(e){ el.dataset.ended='1'; el.textContent=e.message; return }
  const str=v=>String(v??''), who=q=>[h('b',null,K.userText(q.full_name)),` (${str(q.username)}`,q.position?[', ',K.userText(q.position)]:null,') · device “',K.userText(q.label||'?'),'”'];
  if(st.state==='open') el.textContent='Waiting for a device to scan it…';
  else if(st.state==='asked'){ if(el.dataset.asked!==st.request.device){ el.dataset.asked=st.request.device;
      put(el,who(st.request),' wants to join.',st.existing?h('div',{class:'sub'},K.userText(st.existing.full_name),` (${str(st.existing.username)}, ${str(st.existing.role)}) already exists: accepting adds this device as theirs. Only if you know it is them.`)
                                                    :h('div',{class:'sub'},'A new person (role: user).'),
        st.needs_position?h('div',{class:'warn needs-position'},noPosition(st.request.full_name)):null,
        h('div',{class:'row',style:'margin-top:6px'},h('button',{class:'primary',disabled:!!st.needs_position,onclick:e=>mineName(st.existing?.username)?ownPassword(e.currentTarget.parentNode,'Accept',
          pw=>decideInvite(tok,'accept',true,pw),()=>{ delete el.dataset.asked; clearTimeout(inviteTimer); pollInvite(tok) }):decideInvite(tok,'accept',!!st.existing)},'Accept'),
        h('button',{class:'ghost',onclick:()=>decideInvite(tok,'refuse')},'Refuse'))) } }
  else { const end={accepted:()=>['Accepted ',who(st.request),'. Their device is syncing the plant now.'],refused:()=>'Refused.',cancelled:()=>'Cancelled.',expired:()=>'Expired. Show a new code if they still need one.'};
    el.dataset.ended='1'; put(el,Object.prototype.hasOwnProperty.call(end,st.state)?end[st.state]():str(st.state)); return }
  clearTimeout(inviteTimer); inviteTimer=setTimeout(()=>pollInvite(tok),1500);   // (one loop, as above)
}
async function decideInvite(tok,action,existing,password){
  try{ await K.api(`/api/invites/${tok}`,{action,existing_ok:!!existing,...(password===undefined?{}:{password})}); clearTimeout(inviteTimer); pollInvite(tok) }catch(e){ await failed(e) }
}
async function cancelInvite(tok){ clearTimeout(inviteTimer); try{ await K.api(`/api/invites/${tok}`,{action:'cancel'}) }catch(e){} put($('#invite'),qrButton()) }
async function importJoin(inp,existing_ok){
  const f=inp.files?inp.files[0]:null, request=inp.request||JSON.parse(await f.text());
  if(inp.files) inp.value='';      // (the same file chosen again is a choice again)
  if(mineName(request?.username)) return ownPassword($('#joinOwn'),'Add this device',
    password=>act(()=>K.api('/api/devices/import-request',{request,existing_ok:true,password}),'Certified a device of yours. Now give it a bundle.'),()=>{});
  try{ const r=await K.api('/api/devices/import-request',{request,existing_ok:!!existing_ok}); toast(`Certified a device for ${r.username}. Now give them a bundle.`); rebuild() }
  catch(e){ if(e.status===409&&e.data?.existing){ const x=e.data.existing;
      if(await K.confirm(`Add this computer as another device of ${x.full_name}?`,`${x.full_name} (${x.username}, ${x.role}) already exists. Only if you know it is them.`,'Add device',{danger:false})) return importJoin({request},true) }
    else toast(e.message) }
}
// a one-time link stays on top of the page it was put on (through rebuilds of it) until another tab is shown (LINK)
const linkBox=(name,r)=>r&&(LINK?.remove(),$('#main').prepend(LINK=h('div',{class:'warn'},'Password link for ',h('b',null,name),` (valid ${r.expires_days} days, works once):`,h('div',{class:'linkbox'},r.link))));
async function resetLink(id,name){
  if(!await K.confirm(`Create a new password link for ${name}?`,'Their current password keeps working until they use it.','Create link',{danger:false})) return;
  linkBox(name,await act(()=>K.api(`/api/users/${id}/reset`,{})));
}
async function signOutUser(u){
  if(!await K.confirm(`Sign ${u.full_name||u.username} (${u.username}${u.role==='admin'?', an admin':''}) out everywhere?`,`Every web sign-in of theirs ends now, in every browser and on every device; one that is offline ends when it next reaches the server, and what that device saved for offline use stays readable on it until then (at most ${ME.offline_days} days). They sign in again with their password.\n\nThis does not change their password and does not remove their devices with the app.`,'Sign out everywhere')) return;
  const r=await act(()=>K.api(`/api/users/${u.id}/sign-out`,{}));
  if(r) toast(r.ended?`${u.username}: ${r.ended} web sign-in${r.ended===1?'':'s'} ended`:`${u.username} was not signed in on the web`);
}
// A form sends once: a second press before the answer does nothing (its answer would replace the first one's)
async function once(f,fn){ const b=f.querySelector('button'); if(b.disabled) return null; b.disabled=true; try{ return await fn() }finally{ b.disabled=false } }
async function signOutOthers(f){
  const r=await once(f,()=>act(()=>K.api('/api/sign-out-others',{password:f.password.value})));
  if(r) toast(r.ended?`Signed out ${r.ended} other session${r.ended===1?'':'s'}`:'No other sessions: you are signed in here only');
}
async function webSignin(u){
  if(!await K.confirm(`Give ${u.full_name||u.username} (${u.username}${u.role==='admin'?', an admin':''}) a web sign-in?`,`You get a one-time link to send them: with it they set a password and use the web app as the same person.`+(u.active?'':' Their devices were all removed: this lets them in again, on the web.'),'Create web sign-in',{danger:false})) return;
  linkBox(u.username,await act(()=>K.api(`/api/persons/${u.person}/account`,{}),'Web sign-in created'));
}
async function revert(rev,force){
  try{ await K.api(`/api/revisions/${rev}/revert`,{force:!!force}); toast('Reverted'); show('history') }
  catch(e){ if(e.status===409&&await K.confirm('Revert anyway?','This item was changed again after that revision: reverting discards the later change.','Revert anyway')) return revert(rev,true); if(e.status!==409) toast(e.message) }
}
const restoreTo=async(hid,rev)=>await K.confirm(hid?`Put all plant data back to how it was right after revision ${rev}?`:'Put all plant data back to how it was before the first logged change?','Later changes stay in History and can be re-applied.','Restore')&&act(()=>K.api('/api/restore',hid?{hid}:{rev:0}),'Restored');
// ---------- updates (M5b): signed GitHub releases, checked daily, installed only when asked ----------
async function renderUpdate(u){
  const el=$('#upd'); if(!el) return;
  try{ u=u||await K.api('/api/update') }catch(e){ put(el,h('p',{class:'sub'},K.isNetErr(e)?'Cannot reach the server.':e.message)); return }   // (server: admins only)
  const mayAct=K.cfg?.mode==='peer'||isManager(), str=v=>String(v??'');
  const out=[h('h3',null,'Updates'),h('div',null,'This is version ',h('b',null,str(u.current)),'.')];
  if(u.staged) out.push(h('div',{class:'warn',style:'margin-top:8px'},`Version ${u.staged} is installed: close Walkdown (Quit) and start it again to use it.`));
  else if(u.busy) out.push(h('div',{class:'sub',style:'margin-top:8px'},`${u.busy==='unpacking'?'Unpacking…':'Downloading…'} this page updates by itself.`));
  else if(u.available){
    let page=null;   // the release page, from the update check: http(s) only
    if(u.page){ page=h('a',{target:'_blank',rel:'noopener'},'What\'s new'); page.href=K.safeUrl(u.page) }
    out.push(h('div',{style:'margin-top:8px'},h('b',null,`Version ${str(u.latest)} is out.`),' ',page),
      u.notes?h('pre',{class:'linkbox',style:'max-height:160px;overflow:auto;white-space:pre-wrap'},u.notes):null,
      u.can_install&&mayAct?[h('div',{class:'row',style:'margin-top:8px'},h('button',{class:'primary',onclick:()=>installUpdate()},'Download and install')),
          h('div',{class:'sub'},'Checked against the release\'s signature before anything is installed; your data stays where it is. It runs from the next start.')]
        :h('div',{class:'sub',style:'margin-top:6px'},u.how==='git'?['This copy runs from source: update it with ',h('span',{class:'mono'},'git pull'),' and restart it.']:'There is no package of it for this system.'));
  } else if(u.latest) out.push(h('div',{class:'sub',style:'margin-top:6px'},'Up to date.'));
  if(u.error) out.push(h('div',{class:'sub del',style:'margin-top:6px'},`Last check: ${u.error}`));
  out.push(h('div',{class:'row',style:'margin-top:8px'},mayAct?h('button',{class:'ghost',onclick:()=>checkUpdate()},'Check now'):null,
    h('span',{class:'sub'},(u.checked?`Checked ${K.ago(u.checked)}`:'Not checked yet')+(u.auto?' · checks by itself once a day':' · automatic checks are off (update_check)'))));
  put(el,h('div',{class:'card'},out));
  if(u.busy) setTimeout(()=>tab==='updates'&&renderUpdate(),1500);
}
async function checkUpdate(){ try{ renderUpdate(await K.api('/api/update/check',{})) }catch(e){ toast(e.message) } }
async function installUpdate(){ try{ renderUpdate(await K.api('/api/update/install',{})) }catch(e){ toast(e.message) } }
async function saveDetails(f){ await act(async()=>{ const r=await K.api('/api/profile',{full_name:f.full_name.value,position:f.position.value});
  ME=await K.api('/api/me').catch(()=>ME); $('#who').replaceChildren(K.userText(ME.user.full_name||ME.user.username),` · ${ME.user.role}`); return r },'Saved') }
async function editDetails(id,name,pos){
  const n=prompt('Full name:',name); if(n===null) return; const p=prompt('Position (optional):',pos); if(p===null) return;
  await act(()=>K.api(`/api/users/${id}`,{full_name:n,position:p}),'Details updated');
}
async function changePw(f){ if(await act(()=>K.api('/api/password',{old:f.old.value,new:f.new.value}),'Password changed. Other devices are signed out.')) f.reset() }
const mgr=async(a,d={})=>(a!=='accept'||await K.confirm('Become the manager?','','Become the manager',{danger:false}))&&act(()=>K.api('/api/manager/'+a,d),{transfer:'Offer sent',accept:'You are now the manager',decline:'Declined',cancel:'Offer cancelled'}[a]).then(r=>{ if(r&&a==='accept') location.reload() });
init();
