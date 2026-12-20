const STATE_WORD={PROGRAM:"PROGRAM",PREVIEW:"PREVIEW",NOT_LIVE:"NOT LIVE",ATEM_OFFLINE:"SWITCHER OFFLINE"};
const CONN_WORD={online:"Tuned in",late:"Heartbeat is slow",offline:"Dropped off",never:"Hasn't checked in yet"};
let simBuilt=false, lost=false;

function chip(id,cls){const c=$(id);c.className="chip "+cls}

function render(s){
  lost=false;
  const a=s.atem, sv=s.server, banners=[];
  const isVmix=s.source==="vmix";
  const sourceName=isVmix?"vMix":(a.source==="simulator"?"Simulator":"ATEM");
  if(isVmix) banners.push('<div class="banner sim">vMix mode: reading the standard vMix API main Program and Preview. Other vMix outputs are not independently tallied by this version.</div>');
  if(a.source==="simulator") banners.push('<div class="banner sim">SIMULATOR MODE. These tallies are made up for testing. They are not coming from a real switcher.</div>');
  if(sv.restart_needed) banners.push('<div class="banner warn">The server address or port changed. Restart the server on the Wire it up page to use it.</div>');
  Object.entries(s.duplicates).forEach(([inp,ids])=>banners.push(`<div class="banner warn">Input ${inp} is shared by ${ids.join(" and ")}. They'll light up together.</div>`));
  $("banners").innerHTML=banners.join("");

  if(a.online){chip("chipAtem","good");$("atemT").textContent=sourceName+" is connected";$("atemS").textContent=isVmix?((a.ip||"")+":"+(a.port||8088)+" • main Program/Preview • "+(a.inputs||[]).length+" inputs found"):(a.source==="simulator"?"Pretend switcher is running":""+(a.ip?a.ip+" • ":"")+"tally from M/E "+a.me)}
  else{chip("chipAtem","bad");$("atemT").textContent=sourceName+" is offline";$("atemS").textContent=a.error||"Waiting for switcher connection..."}
  if(sv.running){chip("chipServer","good");$("srvT").textContent="Server is open";$("srvS").textContent="Observers connect to "+sv.ip+" on port "+sv.port}
  else{chip("chipServer","bad");$("srvT").textContent="Server is closed";$("srvS").textContent=sv.error||"Restart it from Wire it up"}
  const n=s.connected_count;
  chip("chipObs",n===6?"gold":(n===0?"bad":"good"));
  $("obsT").textContent=n+" of 6 observers tuned in";
  $("obsS").textContent=n===6?"Everyone showed up.":(n===0?"Nobody has checked in yet.":"Waiting on "+s.observers.filter(o=>o.connection!=="online"&&o.connection!=="late").map(o=>o.id).join(", "));

  const pgm=$("scrPgm"),pvw=$("scrPvw");
  if(a.online){
    pgm.className="screen pgm";pvw.className="screen pvw";
    const inputTitle=n=>{const x=(a.inputs||[]).find(i=>String(i.number)===String(n));return x?(x.title||("Input "+n)):"Input "+n};
    $("pgmBig").textContent=a.program===null?"—":(isVmix?inputTitle(a.program).slice(0,24):a.program_label.replace("Input ",""));$("pgmNote").textContent=a.program===null?"No Program input reported.":(isVmix?"vMix input "+a.program+" • "+inputTitle(a.program):a.program<=40?"Input "+a.program+" is what the world sees.":a.program_label+" is on the air.");
    $("pvwBig").textContent=a.preview===null?"—":(isVmix?inputTitle(a.preview).slice(0,24):a.preview_label.replace("Input ",""));$("pvwNote").textContent=a.preview===null?"Nothing is lined up yet.":(isVmix?"vMix input "+a.preview+" • "+inputTitle(a.preview):(a.preview<=40?"Input "+a.preview+" is lined up and waiting.":a.preview_label+" is lined up."));
  }else{
    pgm.className="screen dim";pvw.className="screen dim";
    $("pgmBig").textContent="?";$("pvwBig").textContent="?";
    $("pgmNote").textContent="The switcher went quiet, so we won't guess.";$("pvwNote").textContent="Tallies stay offline until it talks again.";
  }

  $("cards").innerHTML=s.observers.map(o=>{
    const gone=o.connection==="offline"||o.connection==="never";
    const cls=gone?"gone":o.state;
    const word=gone?"DISCONNECTED":STATE_WORD[o.state];
    const cam=o.camera_name?`<div class="meta">${esc(o.camera_name)}</div>`:"";
    const would=gone&&a.online?`<div class="meta">It would show ${STATE_WORD[o.state]} right now.</div>`:"";
    const hb=o.age===null?"No heartbeat yet":"Last heartbeat "+ago(o.age);
    return `<article class="card ${cls}">
      <div class="id">${o.id}</div>${cam}
      <div class="st">${word}</div>${would}
      <div class="meta">${isVmix?`Watching vMix: ${esc((a.inputs||[]).find(x=>String(x.number)===String(o.vmix_input_number))?.title||o.vmix_input_label||("Input "+(o.vmix_input_number||"not mapped")))}${o.vmix_input_number?" (#"+esc(o.vmix_input_number)+")":""}`:`Watching ATEM input ${o.input}`}${o.remote_ip?", PC at "+esc(o.remote_ip):(o.pc_label?", PC "+esc(o.pc_label):"")}</div>
      <div class="conn ${o.connection}"><i></i>${CONN_WORD[o.connection]}</div>
      <div class="meta">${hb}</div></article>`}).join("");

  $("boardFine").textContent=isVmix?"This board follows the standard vMix API main Program and Preview inputs. Only the six mapped vMix inputs can trigger observer tally. Independent tally states for other vMix outputs are not exposed by this integration. If an input is on both buses, Program wins.":"This board follows the selected ATEM M/E Program and Preview buses. If an input is on both buses, Program wins. It cannot verify what the stream or recorder is actually sending.";

  const sim=$("simBox");
  sim.hidden=a.source!=="simulator";
  if(!sim.hidden&&!simBuilt){
    simBuilt=true;
    for(let i=1;i<=40;i++){
      $("simPgm").insertAdjacentHTML("beforeend",`<button class="red" data-p="${i}">On air ${i}</button>`);
      $("simPvw").insertAdjacentHTML("beforeend",`<button data-v="${i}">Up next ${i}</button>`);
    }
    $("simPgm").onclick=e=>{if(e.target.dataset.p)api("/api/sim",{program:+e.target.dataset.p})};
    $("simPvw").onclick=e=>{if(e.target.dataset.v)api("/api/sim",{preview:+e.target.dataset.v})};
    $("simOff").onclick=()=>api("/api/sim",{online:false});
    $("simOn").onclick=()=>api("/api/sim",{online:true});
  }
}

liveStatus(render,()=>{
  if(lost) return; lost=true;
  $("banners").innerHTML='<div class="banner lost">Lost touch with the controller. Trying again every second...</div>';
});
