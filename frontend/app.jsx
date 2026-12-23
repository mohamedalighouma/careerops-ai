import React, {useState,useEffect} from "react";
import {createRoot} from "react-dom/client";

const date = new Intl.DateTimeFormat("en-GB",{dateStyle:"medium",timeStyle:"short",timeZone:"Europe/Paris"});
const when = value => value ? date.format(new Date(value)) : "Unknown";

const eur=new Intl.NumberFormat("en-IE",{style:"currency",currency:"EUR",minimumFractionDigits:0});
// Keep edits out of the API, receipts, browser storage and URL.
// Bound inputs so even 366 days times the rate in cents times 10,000 is safe.
function cents(value) {
  if (!/^\d{1,7}(?:[.,]\d{1,2})?$/.test(value)) return NaN;
  const [whole, fraction=""] = value.split(/[.,]/);
  return Number(whole)*100 + Number(fraction.padEnd(2,"0"));
}
function days(value) {
  return /^\d{1,3}$/.test(value) && Number(value)<=366 ? Number(value) : NaN;
}
const money=n=>eur.format(n/100);
function Scenario({term}) {
  const [values,set]=useState({});
  const {kind,basis,period,fixed,lower,upper,bonus,ceiling}=term;
  const salary=kind==="salary" && fixed && basis==="gross" && period==="year";
  const client=kind==="client_budget";
  if (!salary && !(basis==="ht" && period==="day" && (client || kind==="supplier_rate"))) return null;
  const initial=String((upper??lower)/100);
  const {ask=initial,fee="0",method="",available="220",leave="20",gap="0",
    expenses="0",portage="0",target="100000"}=values;
  const change=e=>set({...values,[e.target.name]:e.target.value});
  const field=(name,label,value)=><label>{label}
    <input autoComplete="off" inputMode="decimal" name={name} value={value} onChange={change}/>
  </label>;
  const amount=cents(ask);
  const difference=amount-upper;
  const rate=cents(fee);
  const count=days(available)-days(leave)-days(gap);
  const turnover=count*amount;
  const charge=Math.round(turnover*cents(portage)/10000);
  return <details className="scenario">
    <summary>{client?"Estimate supplier rate":"Compare my request"}</summary>
    <p>Private to this page. Illustrative inputs, before taxes and contributions.</p>
    {field("ask",salary?"Requested fixed gross €/year":client?"Client budget HT €/day":"Requested supplier HT €/day",ask)}
    {client ? <>
      <label>Intermediary agreement<select name="method" value={method} onChange={change}>
        <option value="">Choose basis</option>
        <option value="margin">Margin on client budget</option>
        <option value="markup">Markup on supplier rate</option>
      </select></label>
      {field("fee","Intermediary %",fee)}
      <p>{amount>0 && method && rate<10000 ?
        "Estimated supplier HT/day "+money(Math.round(method==="margin"?
          amount*(10000-rate)/10000 : amount*10000/(10000+rate))) :
        "Choose a basis, positive budget and fee below 100%."}</p>
    </> : <>
      <p>{!(amount>0)?"Enter a positive amount with up to two decimals.":
        upper===null?"No disclosed maximum":difference===0?"At disclosed maximum":
        money(Math.abs(difference))+(difference>0?" above":" below")+" disclosed maximum"}</p>
      {salary && amount>0 && bonus!==null && <p>Conditional bonus at request · {ceiling?"up to ":""}
        {money(Math.round(amount*bonus/10000))} · excluded from fixed pay</p>}
      {!salary && <>
        {field("available","Annual working days before leave",available)}
        {field("leave","Holiday days",leave)}
        {field("gap","Unpaid gap days",gap)}
        {field("expenses","Annual expenses €",expenses)}
        {field("portage","Portage % of turnover",portage)}
        {field("target","Annual turnover target HT €",target)}
        {amount>0 && count>0 && cents(portage)<10000 && cents(expenses)>=0 && cents(target)>0 ?
          <p>{count} billable days · turnover HT {money(turnover)} · portage {money(charge)}
          {" · after fee and expenses "}{money(turnover-charge-cents(expenses))}
          {" · minimum supplier HT/day for target "}{money(Math.ceil(cents(target)/count))}</p> :
          <p>Check amounts, positive target, remaining days (1–366) and fee below 100%.</p>}
      </>}
    </>}
    <button type="button" onClick={()=>set({})}>Reset scenario</button>
  </details>
}

function Pay({term}){
  const label={salary:"Salary",supplier_rate:"Supplier rate",client_budget:"Client budget",day_rate:"Day rate · recipient unknown"}[term.kind];
  const band=term.lower===null?"Up to "+money(term.upper):term.upper===null?"From "+money(term.lower):term.lower===term.upper?money(term.lower):money(term.lower)+" – "+money(term.upper);
  return <div className="pay">
    <strong>{label} · {band} / {term.period}</strong>
    <div>{term.basis?.toUpperCase() ?? "Basis unknown"}{term.fixed?" · fixed":""}{term.payments?" · "+term.payments+" payments":""}
    {term.bonus!==null && <span> · separate bonus {term.ceiling?"up to ":""}{term.bonus/100}%</span>}</div>
    <details><summary>Stated pay evidence</summary>
      <blockquote>{term.evidence}</blockquote>
      <p>Original posting · observed {when(term.observed)} (Paris time) · {term.version}</p>
    </details>
    <Scenario term={term}/>
  </div>
}

function Comparison({data}) {
  const {market,attempts,examples}=data;
  const unit=market.contract==="CDI"?"fixed gross €/year":"supplier HT €/day";
  const estimate=attempts.at(-1).estimate;
  const anchor=React.useId();
  return <details>
    <summary>Synthetic comparisons · {unit}</summary>
    <p>{market.role} · {market.experience} · {market.responsibility} · {market.contract} · {market.remote?"remote":"on site"}</p>
    {attempts.map((row,i)=><div key={i}>
      <strong>{i?"Fallback · ":""}{row.area}</strong>
      <p>{when(row.since)} – {when(row.as_of)} (Paris)</p>
      <p>{row.disclosed}/{row.total} disclose pay · {row.open_bounds} open bounds · {row.usable} usable · {row.employers} employers</p>
    </div>)}
    {estimate ? <p>Median bounds {money(estimate.median_low)} – {money(estimate.median_high)} · {unit}
      {" · employer-balanced midpoint "}{money(estimate.employer_median)}</p> :
      <p>Insufficient evidence. Requires 20 usable vacancies across 5 employers.</p>}
    {!!examples.length && <details>
      <summary>Comparable fixtures ({examples.length} shown)</summary>
      {examples.map((row,i)=><a key={i} href={"#"+anchor+i}>Example {i+1} </a>)}
      {examples.map((row,i)=><p key={i} id={anchor+i}>Vacancy {row.id} · {row.employer} · {when(row.date)} · {money(row.low)} – {money(row.high)} · {unit}</p>)}
    </details>}
  </details>
}

function Crowding({data}) {
  if(!data) return <p>Concurrence observée · indéterminée (aucune mesure comparable)</p>;
  const {result:r,scope,hours,measured}=data;
  const labels={unknown:"indéterminée",low:"faible",moderate:"modérée",high:"forte"};
  const metric={submissions:"candidatures envoyées",unique_completed:"candidats uniques",clicks:"clics",starts:"débuts",views:"vues",uncertain:"compteur incertain"};
  return <div lang="fr">
    <strong>Concurrence observée · {labels[r.competition]}</strong>
    <p>Intérêt sur la plateforme · {labels[r.interest]}</p>
    <details><summary>{scope.platform} · {metric[scope.metric]} à {hours} h · {when(measured)} (Paris)</summary>
      <p>Compteur · {r.reason==="invalid or stale counter" || data.low==null?"indisponible":data.high==null?data.low+"+":data.low===data.high?data.low:data.low+" – "+data.high}</p>
      <p>{scope.remote?"Télétravail France":"Sur site"} · {scope.family} · {scope.seniority} · {scope.contract} · {scope.seats} poste(s) · {scope.version}</p>
      <p>{r.area} · {r.days} jours · {r.usable}/{r.population} exploitables · {r.employers} employeurs</p>
      {r.population>0 && <p>Couverture exploitable · {Math.round(100*r.usable/r.population)} %</p>}
      <p>Qualité des données · {r.reason==="matched"?"seuil atteint":r.reason==="unstable cohort"?"comparaison instable":"insuffisante"}
        {r.percentiles && " · rang centile "+r.percentiles.map(x=>Number(x.toFixed(1))).join(" – ")}</p>
      {r.sensitivity && <p>Sensibilité aux données manquantes et au retrait d’un employeur · {r.sensitivity.map(x=>Number(x.toFixed(1))).join(" – ")} centiles</p>}
    </details>
  </div>
}

function Card({item,selected,toggle}) {
  const valid=/^https:\/\/jobs\.lever\.co\/[a-zA-Z0-9_-]+\/[a-zA-Z0-9_-]+$/.test(item.url);
  return <article>
    <div className="line"><span className="company">{item.company} · {item.siren}</span>
      <strong>{item.points} / 100 points</strong></div>
    <h2>{item.title}</h2>
    {toggle && <label className="toggle"><input type="checkbox" checked={selected} onChange={toggle} aria-label={"Select "+item.title}/> Include in internal digest</label>}
    <p>{item.workplace==="remote"?"Remote in France · ":item.workplace==="france"?"France · ":""}{item.distance===null?"Distance unknown":item.distance+" km from Montpellier"} · {item.direct===null?"Employer type unknown":item.direct?"Direct employer":"Intermediated"}</p>
    {item.terms.length?item.terms.map((term,i)=><Pay key={JSON.stringify([i,term])} term={term}/>):<p>Pay unknown</p>}
    {item.comparison && <Comparison data={item.comparison}/>}
    {item.conflict && <p className="check">Employer evidence disputed · {item.conflict.replaceAll("_"," ")}</p>}
    <Crowding data={item.crowding}/>
    <div className="tags">{item.skills.map((skill,i)=><span key={i} className={skill.status}>{skill.names.join(" or ")} · {skill.level} · {skill.status}</span>)}</div>
    {!!item.verify.length && <p className="check">Verify {item.verify.join(", ").replaceAll("_"," ")}</p>}
    <details><summary>Score and evidence · {item.known}/100 known weight</summary>
      <dl>{item.breakdown.map(b=><div key={b.field}><dt>{b.field.replaceAll("_"," ")}</dt><dd>{b.points}/{b.weight}{!b.known && " · unknown"}</dd></div>)}</dl>
      <p>Published {when(item.published)} · First seen {when(item.firstSeen)} · Observed {when(item.checked)} (Paris time)</p>
      <p>Exact location and hiring forecast unknown.</p>
    </details>
    {valid && <a href={item.url} target="_blank" rel="noopener noreferrer">Original posting ↗</a>}
  </article>
}

function App(){ const [prioritize,setPrioritize]=useState(false);
  const [query,setQuery]=useState("DevOps");
  const [days,setDays]=useState(7);
  const [minimum,setMinimum]=useState("");
  const [region,setRegion]=useState("montpellier");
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
      const res=await fetch("/api/radar",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query,days,direct,region,minimum_eur:minimum?Number(minimum):null,record,selected_jobs:record?selected:undefined,preview:record?data.preview:null})});
      if(res.status===409){setError("Shortlist changed. Search again to review the latest results.");return;}
      if(!res.ok)throw Error();
      const body=await res.json();
      setData(body);setLane(body.primary.length?"primary":"review");
    } catch {setError("Search unavailable. Check the local fixture service and try again.");}
    finally {setBusy(false);}
  }
  useEffect(()=>{load()},[]);
  const [now,setNow]=useState(Date.now);
  useEffect(()=>{
    const timer=setInterval(()=>setNow(Date.now()),10000);
    return ()=>clearInterval(timer);
  },[]);
  return <>
    <header><b><span className="mark">◎</span> CareerOps AI</b><span className="badge">Synthetic fixtures · No delivery</span></header>
    <section><small>{{montpellier:"MONTPELLIER / 30 KM",france:"FRANCE",remote:"FRANCE / REMOTE"}[region]}</small><h1>Job Radar</h1>
    <form onSubmit={e=>{e.preventDefault();load()}} onChange={()=>setData(null)}>
      <fieldset disabled={busy}>
      <label className="grow">Search job titles<input required maxLength={256} value={query} onChange={e=>setQuery(e.target.value)}/></label>
      <label>Search area<select value={region} onChange={e=>setRegion(e.target.value)}>
        <option value="montpellier">Montpellier +30 km</option>
        <option value="france">France (all)</option>
        <option value="remote">France remote only</option>
      </select></label>
      <label>Published within<select value={days} onChange={e=>setDays(Number(e.target.value))}>{[1,7,30,90].map(n=><option key={n} value={n}>{n} {n===1?"day":"days"}</option>)}</select></label>
      <label>Fixed gross €/year<input type="number" min="1" max="99999999" step="1" placeholder="Minimum" value={minimum} onChange={e=>setMinimum(e.target.value)}/></label>
      <label className="toggle"><input type="checkbox" checked={direct} onChange={e=>setDirect(e.target.checked)}/> Direct only</label>
      <button disabled={!query.trim()}>Search</button>
      </fieldset>
    </form></section>
    {busy && <p role="status">Checking current postings…</p>}
    {error && <p role="alert">{error}</p>}
    {data && <>
      <nav aria-label="Results">{(direct||region==="remote"?["primary","review","deferred"]:["primary","review","deferred","alerts"]).map(k=><button key={k} aria-pressed={lane===k} onClick={()=>setLane(k)}>{k==="primary"?"Shortlist":k==="review"?"Needs review":k==="deferred"?"More matches":"Unverified alerts"} ({data[k].length})</button>)}
      <button className="record" disabled={lane!=="primary"||!selected.length} onClick={()=>load(true)}>Record selected</button></nav>
      {data.recorded!==null && <p role="status">New internal receipts · {data.recorded}. Nothing sent.</p>}
      {lane==="deferred" && <p>These matches exceeded the shortlist limit of 10 total or 2 per employer. They are excluded from receipts.</p>}
      <label className="toggle"><input type="checkbox" checked={prioritize} onChange={e=>setPrioritize(e.target.checked)}/>Prioriser les scores ≥ 70 avec faible concurrence</label>
      {data[lane].map(item=>item.crowding && Date.parse(item.crowding.expires)<=now ? {...item,crowding:null} : item).sort((a,b)=>{
        const preferred=item=>Number(item.points>=70 && item.crowding?.result.competition==="low");
        return prioritize?preferred(b)-preferred(a):0;
      }).map(item=>lane==="alerts"?<article key={item.id}>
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
