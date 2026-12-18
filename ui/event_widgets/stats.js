const id=new URLSearchParams(location.search).get("id")||"clock";
const labels={clock:"AKTUELLE UHRZEIT",followers:"FOLLOWER",subscribers:"SUBSCRIBER",new_followers:"NEUE FOLLOWER",new_subscribers:"NEUE SUBSCRIBER"};
const value=document.querySelector("strong"), badge=document.querySelector("small");
document.querySelector("label").textContent=labels[id]||"UNBEKANNT";
const fmt=new Intl.DateTimeFormat("de-AT",{timeZone:"Europe/Vienna",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"});
async function preview(){
    try{
        const r=await fetch("midnight_rose_event_state.json",{cache:"no-store",signal:AbortSignal.timeout(1500)});
        if(!r.ok)return null;
        const s=await r.json(), age=Date.now()/1000-s.generated_at;
        return s.preview?.enabled===true&&age>=-1&&age<4?s.preview:null;
    }catch{return null}
}
async function update(){
    try{
        const p=await preview();
        if(id==="clock"){
            badge.textContent=p?"TEST MODE":"";
            value.textContent=fmt.format(p?new Date(p.time):new Date());
            return;
        }
        let data;
        if(p)data=p.stats;
        else{
            const r=await fetch("stats.json",{cache:"no-store",signal:AbortSignal.timeout(1500)});
            if(!r.ok)throw Error();
            data=await r.json();
            if(data.test===true)throw Error("Legacy-Testdaten deaktiviert");
        }
        badge.textContent=p?"TEST MODE":"";
        const n=data[id];
        value.textContent=Number.isInteger(n)&&n>=0?(id.startsWith("new_")?"+":"")+n.toLocaleString("de-AT"):"—";
    }catch{
        badge.textContent="OFFLINE";value.textContent="—";
    }finally{
        setTimeout(update,id==="clock"?500:750);
    }
}
update();
