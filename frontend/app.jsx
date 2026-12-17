import React, {useState,useEffect} from "react";
import {createRoot} from "react-dom/client";

const date = new Intl.DateTimeFormat("en-GB",{dateStyle:"medium",timeStyle:"short",timeZone:"Europe/Paris"});
const when = value => value ? date.format(new Date(value)) : "Unknown";

function Card({item,selected,toggle}) {
  const valid=/^https:\/\/jobs\.lever\.co\/[a-zA-Z0-9_-]+\/[a-zA-Z0-9_-]+$/.test(item.url);
  return <article>
    <div className="line"><span className="company">{item.company} · {item.siren}</span>
      <strong>{item.points} / 100 points</strong></div>
    <h2>{item.title}</h2>
    {toggle && <label className="toggle"><input type="checkbox" checked={selected} onChange={toggle} aria-label={"Select "+item.title}/> Include in internal digest</label>}
    <p>{item.distance===null?"Distance unknown":item.distance+" km from Montpellier"} · {item.direct===null?"Employer type unknown":item.direct?"Direct employer":"Intermediated"} · Pay unknown</p>
    {item.conflict && <p className="check">Employer evidence disputed · {item.conflict.replaceAll("_"," ")}</p>}
    <div className="tags">{item.skills.map((skill,i)=><span key={i} className={skill.status}>{skill.names.join(" or ")} · {skill.level} · {skill.status}</span>)}</div>
    {!!item.verify.length && <p className="check">Verify {item.verify.join(", ").replaceAll("_"," ")}</p>}
    <details><summary>Score and evidence · {item.known}/100 known weight</summary>
      <dl>{item.breakdown.map(b=><div key={b.field}><dt>{b.field.replaceAll("_"," ")}</dt><dd>{b.points}/{b.weight}{!b.known && " · unknown"}</dd></div>)}</dl>
      <p>Published {when(item.published)} · First seen {when(item.firstSeen)} · Observed {when(item.checked)} (Paris time)</p>
      <p>Competition, exact location and hiring forecast unknown.</p>
    </details>
    {valid && <a href={item.url} target="_blank" rel="noopener noreferrer">Original posting ↗</a>}
  </article>
}

function App(){
  const [query,setQuery]=useState("DevOps");
  const [days,setDays]=useState(7);
  const [direct,setDirect]=useState(true);
  const [data,setData]=useState(null);
  const [lane,setLane]=useState("primary");
  const [selected,setSelected]=useState([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState(false);
  async function load(record=false){
    if(!record)setSelected([]);
    setBusy(true);setError(false);setData(null);
    try {
      const res=await fetch("/api/radar",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query,days,direct,record,selected_jobs:record?selected:undefined,preview:record?data.preview:null})});
      if(res.status===409){setError("Shortlist changed. Search again to review the latest results.");return;}
      if(!res.ok)throw Error();
      const body=await res.json();
      setData(body);setLane(body.primary.length?"primary":"review");
    } catch {setError("Search unavailable. Check the local fixture service and try again.");}
    finally {setBusy(false);}
  }
  useEffect(()=>{load()},[]);
  return <>
    <header><b><span className="mark">◎</span> CareerOps AI</b><span className="badge">Synthetic fixtures · No delivery</span></header>
    <section><small>MONTPELLIER &nbsp; / &nbsp; 30 KM</small><h1>Job Radar</h1>
    <form onSubmit={e=>{e.preventDefault();load()}} onChange={()=>setData(null)}>
      <fieldset disabled={busy}>
      <label className="grow">Search job titles<input required maxLength={256} value={query} onChange={e=>setQuery(e.target.value)}/></label>
      <label>Published within<select value={days} onChange={e=>setDays(Number(e.target.value))}>{[1,7,30,90].map(n=><option key={n} value={n}>{n} {n===1?"day":"days"}</option>)}</select></label>
      <label className="toggle"><input type="checkbox" checked={direct} onChange={e=>setDirect(e.target.checked)}/> Direct only</label>
      <button disabled={!query.trim()}>Search</button>
      </fieldset>
    </form></section>
    {busy && <p role="status">Checking current postings…</p>}
    {error && <p role="alert">{error}</p>}
    {data && <>
      <nav aria-label="Results">{(direct?["primary","review"]:["primary","review","alerts"]).map(k=><button key={k} aria-pressed={lane===k} onClick={()=>setLane(k)}>{k==="primary"?"Shortlist":k==="review"?"Needs review":"Unverified alerts"} ({data[k].length})</button>)}
      <button className="record" disabled={lane!=="primary"||!selected.length} onClick={()=>load(true)}>Record selected</button></nav>
      {data.recorded!==null && <p role="status">New internal receipts · {data.recorded}. Nothing sent.</p>}
      {data[lane].map(item=>lane==="alerts"?<article key={item.id}>
        <span className="company">Gmail fixture · Publisher {item.publisher}</span>
        <h2>{item.title}</h2><p>Montpellier · Employer unverified · Publication date unknown</p>
        <p>Observed {when(item.observed)} (Paris time). Alerts use the observation window and cannot be recorded.</p>
        <code>{item.url}</code>
      </article>:<Card key={item.id} item={item} selected={selected.includes(item.id)}
        toggle={lane==="primary"?()=>setSelected(prev=>prev.includes(item.id)?prev.filter(id=>id!==item.id):[...prev,item.id]):null}/>)}
      {!data[lane].length && <p>No eligible results in this group.</p>}
    </>}
    <footer>Ranking points reflect evidence coverage and preferences. They do not predict interview chances.</footer>
  </>
}
createRoot(document.getElementById("root")).render(<App/>);
