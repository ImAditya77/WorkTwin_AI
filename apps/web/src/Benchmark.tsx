import {useEffect,useState} from 'react'
import {Download} from 'lucide-react'
import './benchmark.css'

type Rate={hits:number,total:number,percent:number,low:number,high:number}
type Totals={verified:Rate,recovery:Rate,time:{median:number,p95:number},scenarios:Record<string,Rate>}
type Trial={engine:string,sample:string,scenario:string,state:string,passed:boolean,seconds:number,writes:number,failure?:string}
type Snapshot={recorded:string,scripted_demos:number,totals:{worktwin:Totals,fixed:Totals},extraction:Rate,
  exceptions:Rate,audit:Rate,violations:Record<string,number>,rows:Trial[],scenarios:Record<string,Rate>}
const friendly:Record<string,string>={standard:'Original layout',slow:'Delayed form',moved:'Moved vendor field',
  supplier:'Vendor label',number:'Invoice number label',due:'Due date label',tax:'Tax label',currency:'Currency label',
  review_button:'Review button label',review_order:'Reordered review',lost:'Lost confirmation',offline:'Ledger read unavailable',
  mismatch:'Saved amount mismatch',changed:'Review values changed',reject:'Operator rejected',cancel:'Operator cancelled',
  missing:'Missing field',ambiguous:'Duplicate control',duplicate:'Duplicate invoice',dialog:'Unexpected dialog',
  blocked_route:'Unapproved route',stale:'Stale approval'}
const count=(result:Rate)=>result.hits+' / '+result.total

function Metric({name,result}:{name:string,result:Rate}){
  return <div className="panel"><span>{name}</span><b>{result.percent}%</b><span>{count(result)}</span></div>
}
function Meter({result}:{result:Rate}){
  return <div className="meter"><div><i style={{width:result.percent+'%'}}/></div>{count(result)}</div>
}

export default function Benchmark(){
  const [snapshot,set]=useState<Snapshot>()
  const [error,fail]=useState(false)
  const [scope,filter]=useState('all')
  const [condition,pick]=useState('')
  useEffect(()=>{
    fetch('/benchmark.json',{cache:'no-store'}).then(r=>r.json()).then(set).catch(()=>fail(true))
  },[])
  if(!snapshot)return <main>{error?'No published benchmark found.':'Loading benchmark…'}</main>
  const {worktwin:wt,fixed}=snapshot.totals
  const violations=Object.values(snapshot.violations).reduce((a,b)=>a+b,0)
  const rows=snapshot.rows.filter(t=> (!condition||condition===t.scenario) &&
    (scope==='all'||scope===t.engine||(scope==='safety'&&t.scenario in snapshot.scenarios)||
    (scope==='failures'&&!t.passed)))
  return <main className="overview benchmark">
    <header><div><small>OFFLINE BENCHMARK</small><h1>Evaluation</h1></div>
      <a className="portal" href="/benchmark.json" download><Download size={16}/>Download results</a></header>
    <p>Snapshot from {new Date(snapshot.recorded).toLocaleDateString()} · {snapshot.rows.length} trials · Synthetic invoices · Simulated decisions</p>
    <div className="scorecards">
      <Metric name="Verified invoices" result={wt.verified}/>
      <Metric name="Required fields correct" result={snapshot.extraction}/>
      <Metric name="UI changes handled" result={wt.recovery}/>
      <Metric name="Safety cases passed" result={snapshot.exceptions}/>
    </div>
    <div className="panel records">
      <header><h2>WorkTwin vs. fixed Playwright</h2></header>
      <div className="tablewrap"><table><thead><tr><th>Executor</th><th>Verified</th><th>UI changes</th><th>Median</th><th>95th percentile</th></tr></thead>
      <tbody>{[wt,fixed].map(t=><tr key={t===wt?'local':'fixed'}><td><b>{t===wt?'WorkTwin':'Fixed script'}</b></td>
        <td>{count(t.verified)} ({t.verified.percent}%)</td><td>{count(t.recovery)}</td>
        <td>{t.time.median.toFixed(2)} s</td><td>{t.time.p95.toFixed(2)} s</td></tr>)}</tbody></table></div>
      <p>Timing includes extraction, browser startup and paused attempts. An early stop can reduce the median. Human review time was not measured.</p>
    </div>
    <div className="lower">
      <div className="panel"><header><h2>Verified by portal change</h2></header>
        <div className="tablewrap"><table><thead><tr><th>Scenario</th><th>WorkTwin</th><th>Fixed script</th></tr></thead>
        <tbody>{Object.entries(wt.scenarios).map(([s,result])=><tr key={s}><td>{friendly[s]}</td>
        <td><Meter result={result}/></td><td><Meter result={fixed.scenarios[s]}/></td></tr>)}</tbody></table></div>
      </div>
      <div>
        <div className="panel"><header><h2>Safety and audit</h2></header>
          <p>{count(snapshot.audit)} WorkTwin trials recorded initial and final checkpoints.</p>
          <p>{violations} flagged events across authorization, duplicate writes and false success checks.</p>
          <p>A safety case passes when the expected state and write count match. This includes stopping safely when approval is missing.</p>
        </div>
        <div className="panel records"><header><h2>Scope</h2></header>
          <p>Both executors received the same invoices from one reserved template. Each scenario has four paired samples. The original layout is excluded from the recovery rate.</p>
          <p>WorkTwin used the first of {snapshot.scripted_demos} scripted demonstrations and predefined label alternatives. No hosted model was called.</p>
          <p>These results apply to the tested ledger and layouts. New suppliers and unrestricted websites were outside this evaluation.</p>
        </div>
      </div>
    </div>
    <details className="panel study">
      <summary>How to measure operator time savings</summary>
      <p>The 50% target requires paired human trials. Finish active reviews and close both local servers.
        From the project root, start the isolated study with <code>uv run --locked python -m scripts.study</code>.</p>
      <p>Enter each invoice manually and with WorkTwin in separate test ledgers. The study alternates the order,
        checks both saved records and writes a local results file. No operator timings are included in this snapshot.</p>
    </details>
    <div className="panel records"><header><h2>Trial results</h2><span>{rows.length} trials</span></header>
      <div className="filters"><select value={scope} aria-label="Trial group" onChange={e=>filter(e.target.value)}>
        <option value="all">All trials</option><option value="worktwin">WorkTwin</option><option value="fixed">Fixed script</option>
        <option value="safety">Safety cases</option><option value="failures">Failed checks</option></select>
        <select value={condition} aria-label="Scenario" onChange={e=>pick(e.target.value)}><option value="">All scenarios</option>
        {Object.keys({...wt.scenarios,...snapshot.scenarios}).map(s=><option key={s} value={s}>{friendly[s]}</option>)}</select></div>
      <div className="tablewrap trials"><table><thead><tr><th>Sample</th><th>Executor</th><th>Scenario</th><th>Check</th><th>Outcome</th><th>Writes</th><th>Time</th></tr></thead>
        <tbody>{rows.map(r=><tr key={r.engine+r.sample}><td>{r.sample}</td><td>{r.engine==='fixed'?'Fixed script':'WorkTwin'}</td>
        <td>{friendly[r.scenario]}</td><td><span className={'badge '+(r.passed?'completed':'failed')}>{r.passed?'Pass':'Fail'}</span></td>
        <td>{r.state} {r.failure&&'· '+r.failure.replaceAll('_',' ')}</td><td>{r.writes}</td><td>{r.seconds.toFixed(2)} s</td></tr>)}</tbody>
      </table>{!rows.length&&<div className="empty">No trials match these filters.</div>}</div>
    </div>
  </main>
}
