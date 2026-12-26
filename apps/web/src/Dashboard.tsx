import {useState,useEffect,useRef} from 'react'
import {ArrowRight,CheckCircle2,ChevronRight,Clock3,Download,Files,Play,Search,ShieldCheck,TriangleAlert,Workflow,X} from 'lucide-react'
import {request} from './Studio'
import './dashboard.css'

type Fields=Record<string,string>
type Row={id:string,name:string,workflow:string,version:number,fields:Fields,state:string,actions:number,elapsed?:number,started:string,updated:string}
type Event={at:string,state:string,message:string}
type Detail=Row&{events:Event[],extracted:Fields,portal?:Fields,actual?:Fields,decision?:string,record_id?:string,
  evidence?:{status:string,checked_at:string,actual?:Fields}[]}
type Audit={timing?:{execution_seconds:number|null,decision_seconds:number|null,closed_reviews:number},run:Detail,decisions:{at:string,decision:string,operator:string}[],labels:Fields}
type Plan={id:string,version:number,state:string,plan:{name:string}}
type Data={rows:Row[],plans:Plan[],labels:Fields,limited:boolean}
const label=(state:string)=>state.replaceAll('_',' ')
const pretty=(date:string)=>new Date(date).toLocaleString(undefined,{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})
const amount=(fields:Fields)=>new Intl.NumberFormat(undefined,{style:'currency',currency:fields.currency}).format(Number(fields.total))
const key=(v:Plan)=>v.id+'/'+v.version
const done=['completed','cancelled','rejected','failed','paused']
const stateLabel=(state:string)=>state==='awaiting_approval'?'Awaiting approval':label(state)
const reportUrl=(id:string,limited:boolean)=>limited?'/api/runs/'+id:'/api/dashboard/'+id+'/audit'

async function readData():Promise<Data>{
  const [response,library]=await Promise.all([fetch('/api/dashboard',{cache:'no-store'}),request('studio')])
  const limited=response.status===404
  if(!limited&&!response.ok)throw Error('Cannot load history.')
  let rows:Row[]=[]
  if(limited){
    // An older running server may still own a human approval. Keep that session intact.
    const last:Detail|null=await request('runs')
    if(last)rows=[{...last,started:last.events[0].at,updated:last.events.at(-1)!.at}]
  }else rows=await response.json()
  return {rows,limited,labels:library.labels,plans:library.versions}
}

function Badge({state}:{state:string}){
  return <span className={'badge '+state}>{stateLabel(state)}</span>
}

function Report({id,data,close}:{id:string,data:Data,close:()=>void}){
  const [audit,show]=useState<Audit>()
  const [error,warn]=useState(false)
  const dialog=useRef<HTMLDialogElement>(null)
  const updated=data.rows.find(r=>r.id===id)?.updated
  useEffect(()=>{
    const el=dialog.current!
    el.showModal()
    return ()=>el.close()
  },[])
  useEffect(()=>{
    let stale=false
    fetch(reportUrl(id,data.limited),{cache:'no-store'}).then(async r=>{
      if(!r.ok)throw Error()
      const result=await r.json()
      if(!stale){show(data.limited?{run:result,decisions:[],labels:data.labels}:result);warn(false)}
    }).catch(()=>{if(!stale)warn(true)})
    return ()=>{stale=true}
  },[id,updated,data.limited])
  const run=audit?.run
  const actual=run?.actual??run?.evidence?.at(-1)?.actual
  return <dialog ref={dialog} aria-label="Run audit" onCancel={close}>
    <header><small>RUN AUDIT</small><button aria-label="Close audit" onClick={close}><X size={20}/></button></header>
    {error?<p role="alert">Could not retrieve the audit. Reopen the report to retry.</p>:!run||!audit?<p>Loading audit…</p>:<>
      <header><h2>{run.fields.invoice_number} · {run.fields.vendor}</h2><Badge state={run.state}/></header>
      <p>Run {run.id} · {run.actions} actions</p>
      {audit.timing&&<div className="auditTiming">
        <div>Automated execution<b>{audit.timing.execution_seconds==null?'Pending':audit.timing.execution_seconds.toFixed(2)+' s'}</b></div>
        <div>Operator decision time<b>{audit.timing.decision_seconds==null?'No decision yet':audit.timing.decision_seconds.toFixed(2)+' s'}</b></div>
        <div>Completed reviews<b>{audit.timing.closed_reviews}</b></div>
      </div>}
      <div className="auditlinks"><a href={'#studio/'+run.workflow+'/'+run.version}>{run.name} v{run.version}</a>
      <a href={'/api/runs/'+run.id+'/source'} target="_blank" rel="noreferrer">Source PDF ↗</a>
      <a download={'worktwin-'+run.id+'.json'} href={reportUrl(run.id,data.limited)}><Download size={15}/>Download JSON</a></div>
      {run.record_id&&<p>Ledger record ID · {run.record_id}</p>}
      <h3>Field comparison</h3>
      <div className="tablewrap"><table><thead><tr>{['Field','Extracted','Validated','Portal','Saved'].map(h=><th key={h}>{h}</th>)}</tr></thead>
      <tbody>{Object.entries(audit.labels).map(([name,title])=><tr key={name}><th>{title}</th>
        {[run.extracted,run.fields,run.portal,actual].map((values,i)=><td key={i} className={values&&values[name]!==run.fields[name]?'diff':''}>{values?.[name]||'—'}</td>)}</tr>)}</tbody></table></div>
      <h3>Operator decisions</h3>
      {audit.decisions.length?audit.decisions.map((item,i)=><p key={i}>{pretty(item.at)} · {item.operator} · {item.decision}</p>):<p>{run.decision??'No decision recorded'}</p>}
      {!!run.evidence?.length&&<><h3>Verification checks</h3>{run.evidence.map((v,i)=><p key={i}>{pretty(v.checked_at)} · {v.status}</p>)}</>}
      <h3>Execution timeline</h3>
      <ol className="timeline">{run.events.map((event,i)=><li key={i}><time>{new Date(event.at).toLocaleTimeString()}</time><span>{event.message}</span></li>)}</ol>
    </>}
  </dialog>
}

function Activity({rows}:{rows:Row[]}){
  const days=Array.from({length:7},(_,i)=>{
    const date=new Date()
    date.setDate(date.getDate()-6+i)
    const runs=rows.filter(r=>new Date(r.started).toDateString()===date.toDateString())
    return {date,count:runs.length,verified:runs.filter(r=>r.state==='completed').length}
  })
  const max=Math.max(1,...days.map(day=>day.count))
  return <div className="panel"><header><h2>Run activity</h2><span className="legend">Last 7 days</span></header>
    <div className="bars">{days.map(d=><div key={d.date.toDateString()} title={d.count+' started, '+d.verified+' verified'}>
      <b>{d.count}</b><div className="barfill" style={{height:d.count*80/max+'px'}}><div style={{height:d.verified*80/max+'px'}}/></div>
      <span>{d.date.toLocaleDateString(undefined,{weekday:'short'})}</span></div>)}</div>
    <div className="legend"><i/>Verified <i/>Other runs</div></div>
}

export default function Dashboard({history,route}:{history:boolean,route:string}){
  const [data,set]=useState<Data>()
  const [error,warn]=useState(false)
  const [search,query]=useState('')
  const [state,filter]=useState('')
  const [page,change]=useState(0)
  const [detail,open]=useState('')
  useEffect(()=>{
    let stale=false
    let timer:number
    async function refresh(){
      try{const next=await readData();if(!stale){set(next);warn(false)}}catch{if(!stale)warn(true)}
      if(!stale)timer=window.setTimeout(refresh,5000)
    }
    refresh()
    return ()=>{stale=true;clearTimeout(timer)}
  },[])
  useEffect(()=>{query('');filter(route.split('/')[1]??'');change(0);open('')},[route])
  const rows=data?.rows??[]
  const plans=data?.plans.filter((v,i,list)=>list.findIndex(p=>p.id===v.id)===i)??[]
  const current=rows.find(r=>!done.includes(r.state))
  const verified=rows.filter(r=>r.state==='completed').length
  const pending=rows.filter(r=>r.state==='awaiting_approval').length
  const exceptions=rows.filter(r=>r.state==='paused').length
  const filtered=rows.filter(r=>(!state||r.state===state)&&[r.fields.vendor,r.fields.invoice_number,r.id,r.name].join(' ').toLowerCase().includes(search.trim().toLowerCase()))
  const last=Math.max(0,Math.ceil(filtered.length/10)-1)
  const index=Math.min(last,page)
  const visible=history?filtered.slice(index*10,index*10+10):rows.slice(0,5)
  const metrics=[
    ['Total runs',rows.length,Files,'#history'],
    ['Verified',verified,CheckCircle2,'#history/completed'],
    ['Awaiting approval',pending,Clock3,'#history/awaiting_approval'],
    ['Paused',exceptions,TriangleAlert,'#history/paused']
  ] as const
  return <main className="overview">
    <header><div><small>SIMULATED LEDGER</small><h1>{history?'Run history':'Dashboard'}</h1></div>
      <a href="#runs" className="portal"><Play size={16}/>{current?'Open live run':'Run invoice'}</a></header>
    {error&&<p role="alert">Dashboard refresh failed. Retrying automatically.</p>}
    {!data?<p>Loading workspace…</p>:<>
    {data.limited&&<p role="status">Latest run only. Full history becomes available after the dashboard server restarts.</p>}
    {!history&&<div className="metrics">{metrics.map(([title,value,Icon,url])=><a key={title} href={url}>
      <span><Icon size={18}/>{title}</span><b>{value}</b></a>)}</div>}
    {current&&<div className="attention">
      <ShieldCheck size={26}/><div><b>{pending?'Submission needs your approval':'Run in progress'}</b>
      <span>{current.fields.invoice_number} · {current.fields.vendor} · {amount(current.fields)}</span></div>
      <a href="#runs">{pending?'Review invoice':'View progress'} <ArrowRight size={16}/></a></div>}
    {!current&&exceptions>0&&<div className="attention"><TriangleAlert/><b>{exceptions} paused {exceptions===1?'run':'runs'}</b><a href="#runs">Review exceptions <ArrowRight size={16}/></a></div>}
    <div className="panel records">
      <header><h2>{history?'All runs':'Recent runs'}</h2>{!history&&<a href="#history">View history <ArrowRight size={15}/></a>}</header>
      {history&&<div className="filters">
        <label><Search size={17}/><input type="search" placeholder="Search invoices, vendors or workflows" aria-label="Search runs" value={search} onChange={e=>{query(e.target.value);change(0)}}/></label>
        <select aria-label="Filter by status" value={state} onChange={e=>{filter(e.target.value);change(0)}}>
          <option value="">All statuses</option>{[...new Set([...rows.map(r=>r.state),state].filter(Boolean))].map(s=><option key={s} value={s}>{stateLabel(s)}</option>)}</select></div>}
      {visible.length?<div className="tablewrap"><table className="runList"><thead><tr><th>Invoice</th><th>Workflow</th><th>Amount</th><th>Status</th><th>Updated</th><th>Audit</th></tr></thead>
        <tbody>{visible.map(r=><tr key={r.id}><td><b>{r.fields.invoice_number}</b><span>{r.fields.vendor}</span></td>
        <td><a href={'#studio/'+r.workflow+'/'+r.version}>{r.name} · v{r.version}</a></td>
        <td>{amount(r.fields)}</td><td><Badge state={r.state}/></td><td>{pretty(r.updated)}</td>
        <td><button aria-label={'Audit '+r.fields.invoice_number} onClick={()=>open(r.id)}><ChevronRight size={18}/></button></td></tr>)}</tbody></table></div>:
        <div className="empty">{rows.length?'No matching runs.':'No runs yet.'}
          {!rows.length&&(!plans.length?<><p>Start with a scripted demonstration, then review and approve the workflow in Studio.</p>
            <a href="#record">Open demonstrations <ArrowRight size={15}/></a></>:<p>Choose an approved workflow and preview a synthetic invoice. Submission needs your approval.</p>)}</div>}
      {history&&<footer>{filtered.length} results <button disabled={!index} onClick={()=>change(index-1)}>Previous</button>
        {index+1} / {last+1}<button disabled={index===last} onClick={()=>change(index+1)}>Next</button></footer>}
    </div>
    {!history&&<div className="lower">
      <div className="panel"><header><h2>Workflows</h2><a href="#studio">Open studio <ArrowRight size={15}/></a></header>
        {plans.length?plans.map(p=><div className="plan" key={p.id}><Workflow size={18}/><a href={'#studio/'+key(p)}>{p.plan.name} · v{p.version}</a>
          <Badge state={p.state}/>{p.state==='approved'&&<a href={'#runs/'+key(p)}>Run</a>}</div>):
          <div className="empty"><a href="#record">Record your first demonstration →</a></div>}</div>
      {!data.limited&&<Activity rows={rows}/>}
    </div>}
    {detail&&<Report id={detail} data={data} close={()=>open('')}/>}
    </>}
  </main>
}
