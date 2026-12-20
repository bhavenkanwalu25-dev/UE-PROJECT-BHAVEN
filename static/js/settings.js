let cfg=null, built=false;
const IDS=["OBS1","OBS2","OBS3","OBS4","OBS5","OBS6"];
function sourceChanged(){
  const v=$("source").value;
  $("atemSettings").style.display=v==="vmix"?"none":"block";
  $("vmixSettings").style.display=v==="vmix"?"block":"none";
}
function fill(c){
  cfg=c;
  $("source").value=c.source||"atem";
  $("mode").value=c.atem.mode; $("atemIp").value=c.atem.ip; $("me").value=String(c.atem.me);
  $("vmixIp").value=c.vmix?.ip||""; $("vmixPort").value=c.vmix?.port||8088; $("vmixOutput").value="Main Mix (Program / Preview)";
  $("bind").value=c.server.bind; $("adv").value=c.server.advertised_ip; $("port").value=c.server.port;
  $("hbI").value=c.heartbeat.interval; $("hbT").value=c.heartbeat.timeout;
  $("mapRows").innerHTML=IDS.map(id=>{
    const o=c.observers[id];
    const opts=Array.from({length:40},(_,i)=>`<option value="${i+1}" ${o.input===i+1?"selected":""}>Input ${i+1}</option>`).join("");
    return `<tr id="row-${id}"><td class="id">${id}</td><td><select data-in="${id}">${opts}</select></td>
      <td><input data-vmix="${id}" value="${esc(o.vmix_input||"")}" placeholder="vMix input number or key"></td>
      <td><input data-camera="${id}" value="${esc(o.camera_name||id)}" placeholder="e.g. CAM 1"></td>
      <td><input data-pc="${id}" value="${esc(o.pc_ip||"")}" placeholder="PC IP, just a note"></td><td id="live-${id}">...</td></tr>`}).join("");
  $("mapRows").onchange=checkDups; $("source").onchange=sourceChanged; sourceChanged(); checkDups(); built=true;
}
function checkDups(){
  const seen={}; IDS.forEach(id=>{const v=document.querySelector(`[data-in="${id}"]`).value;(seen[v]=seen[v]||[]).push(id)});
  IDS.forEach(id=>$("row-"+id).classList.remove("dup"));
  const msgs=[];
  Object.entries(seen).forEach(([inp,ids])=>{if(ids.length>1){ids.forEach(id=>$("row-"+id).classList.add("dup"));msgs.push(`ATEM Input ${inp} is assigned to ${ids.join(" and ")}.`)}});
  $("dupMsg").innerHTML=msgs.map(m=>`<div class="msg warn">${m}</div>`).join("");
}
function collect(){
  const o={};
  IDS.forEach(id=>o[id]={input:+document.querySelector(`[data-in="${id}"]`).value,
    vmix_input:document.querySelector(`[data-vmix="${id}"]`).value.trim(),
    camera_name:document.querySelector(`[data-camera="${id}"]`).value,
    pc_ip:document.querySelector(`[data-pc="${id}"]`).value});
  return {source:$("source").value,atem:{mode:$("mode").value,ip:$("atemIp").value,me:+$("me").value},
    vmix:{ip:$("vmixIp").value,port:+$("vmixPort").value,output:"Output 1"},
    server:{bind:$("bind").value,advertised_ip:$("adv").value,port:$("port").value},
    heartbeat:{interval:$("hbI").value,timeout:$("hbT").value},observers:o};
}
function show(kind,lines){$("result").innerHTML=lines.map(l=>`<div class="msg ${kind}">${esc(l)}</div>`).join("")}
$("save").onclick=async()=>{
  const r=await api("/api/config",collect());
  if(!r.ok){show("err",r.data.errors||["Couldn't save."]);return}
  show("ok",["Saved. Your settings will still be here after a restart."]);
  (r.data.warnings||[]).forEach(w=>$("result").insertAdjacentHTML("beforeend",`<div class="msg warn">${esc(w)}</div>`));
  if(r.data.restart_needed)$("result").insertAdjacentHTML("beforeend",'<div class="msg warn">You changed the server address or port. Press Restart server.</div>');
};
$("discoverAtem").onclick=async()=>{
  $("discoverAtem").disabled=true;$("discoverAtem").textContent="Searching...";
  try{const r=await api("/api/atem/discover",{});
    if(r.ok&&r.data.ok&&r.data.candidates.length){const choices=r.data.candidates;
      if(choices.length===1)$("atemIp").value=choices[0];
      else{const picked=prompt("Possible ATEM devices found:\n"+choices.join("\n")+"\n\nEnter the correct IP address:",choices[0]);if(picked!==null)$("atemIp").value=picked.trim();}}
    show(r.ok&&r.data.ok&&r.data.candidates.length?"ok":"warn",[r.data.message||"Discovery finished."]);
  }catch(e){show("err",["ATEM discovery failed. Enter the IP manually."]);}
  finally{$("discoverAtem").disabled=false;$("discoverAtem").textContent="Find ATEM on this LAN";}
};
$("reconnect").onclick=async()=>{await api("/api/atem/reconnect",{});show("ok",["Reconnecting to selected switching source."])};
$("restart").onclick=async()=>{const r=await api("/api/server/restart",{});show("ok",[r.data.message||"Restarting."])};
liveStatus(s=>{
  const a=s.atem, v=s.vmix||{}, sv=s.server;
  $("atemLine").textContent=s.source==="vmix"?"ATEM is not the selected source.":(a.online?(a.source==="simulator"?"Simulator is running. Tallies are pretend.":"Connected. Program "+a.program_label+", Preview "+a.preview_label+"."):(a.error||"Not connected."));
  $("vmixLine").textContent=s.source==="vmix"?(v.online?`Connected to vMix main mix. Program: ${v.program??"—"}, Preview: ${v.preview??"—"}. ${v.inputs?.length||0} inputs discovered.`:(v.error||"Not connected to vMix.")):"";
  $("vmixInputs").textContent=(s.source==="vmix"&&v.online)?("Discovered inputs: "+(v.inputs||[]).map(x=>`${x.number}: ${x.title} [${x.type}] — key ${x.key}`).join(" | ")):"";
  $("srvLine").textContent=sv.running?`Running. Observers should use ${sv.ip} and port ${sv.port}.`:(sv.error||"Not running.");
  s.observers.forEach(o=>{const el=$("live-"+o.id);if(el)el.textContent=({online:"Connected",late:"Slow heartbeat",offline:"Disconnected",never:"Not seen yet"})[o.connection]+(o.age!==null?", "+ago(o.age):"")});
  $("banners").innerHTML=s.source==="simulator"?'<div class="banner sim">SIMULATOR MODE. Tallies are made up for testing.</div>':"";
  if(!built)api("/api/config").then(r=>{if(r.ok&&!built)fill(r.data)});
},()=>{});

$("assignBtn").onclick=async()=>{
  const r=await api("/api/observer/assign",{from:$("assignFrom").value,to:$("assignTo").value});
  $("assignResult").textContent=r.ok?(r.data.message||"Reassignment sent."):(r.data.error||"Reassignment failed.");
};
