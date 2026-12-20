/* small helpers shared by both pages */
function $(id){return document.getElementById(id)}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}
function ago(sec){
  if(sec===null||sec===undefined) return "not yet";
  if(sec<1.5) return "just now";
  if(sec<90) return Math.round(sec)+"s ago";
  if(sec<5400) return Math.round(sec/60)+" min ago";
  return Math.round(sec/3600)+" h ago";
}
function liveStatus(onStatus,onLost){
  let ws,timer;
  function open(){
    ws=new WebSocket((location.protocol==="https:"?"wss://":"ws://")+location.host+"/ws/dashboard");
    ws.onmessage=e=>{const d=JSON.parse(e.data); if(d.type==="status") onStatus(d)};
    ws.onclose=()=>{onLost(); clearTimeout(timer); timer=setTimeout(open,1000)};
    ws.onerror=()=>ws.close();
  }
  open();
}
async function api(path,body){
  const r=await fetch(path,{method:body===undefined?"GET":"POST",headers:{"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body)});
  let data={}; try{data=await r.json()}catch(e){}
  return {ok:r.ok,data};
}
