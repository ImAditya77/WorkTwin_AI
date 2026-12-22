import {useState,useEffect} from 'react'
import {Activity,ArrowRight,CheckCircle2,ShieldCheck} from 'lucide-react'
import {request} from './Studio'
import './runs.css'

type Fields=Record<string,string>
type Workflow={id:string,version:number,state:string,plan:{name:string}}
type Run={id:string,name:string,workflow:string,version:number,state:string,actions:number,
  events:{message:string,at:string}[],fields:Fields,extracted:Fields,portal?:Fields,
  review?:string,decision?:string,record_id?:string}
const ended=['paused','completed','rejected','cancelled','failed']
const key=(v:Workflow)=>v.id+'/'+v.version
const source=(r:Run)=>'/api/runs/'+r.id+'/source'

export default function Runs({files,initial}:{files:string[],initial:string}){
  const [labels,setLabels]=useState<Fields>({})
  const [plans,list]=useState<Workflow[]>([])
  const [workflow,choose]=useState('')
  const [sample,pick]=useState(initial)
  const [pdf,load]=useState<File>()
  const [fields,show]=useState<Fields>({})
  const [valid,validate]=useState(false)
  const [run,setRun]=useState<Run|null>()
  const [busy,wait]=useState(false)
  const [online,connect]=useState(false)
  const [error,warn]=useState('')
  const [checked,confirm]=useState('')
  const [issues,flag]=useState<string[]>([])
  const active=run&&!ended.includes(run.state)
  const reviewing=run?.state==='awaiting_approval'

  useEffect(()=>{
    request('studio').then(data=>{
      setLabels(data.labels)
      const approved=data.versions.filter((v:Workflow)=>v.state==='approved')
      list(approved)
      if(approved.length)choose(key(approved[0]))
    }).catch(()=>warn('Cannot load workflow versions.'))
    const stream=new EventSource('/api/runs/live')
    stream.onmessage=e=>{setRun(JSON.parse(e.data));connect(true)}
    stream.onerror=()=>connect(false)
    return ()=>stream.close()
  },[])

  async function perform(action:()=>Promise<void>){
    wait(true);warn('')
    try{await action()}catch(e){warn((e as Error).message)}finally{wait(false)}
  }
  function preview(file?:File){
    perform(async()=>{
      load(undefined);validate(false);flag([])
      const name=sample||files[0]
      const input=file??new File([await (await fetch('/samples/'+name)).blob()],name)
      if(input.size>2097152)throw Error('Choose a PDF up to 2 MiB.')
      const form=new FormData()
      form.append('file',input)
      const result=await request('studio/extract',form)
      load(input);show(result.fields);flag(result.issues);validate(!result.issues.length)
    })
  }
  function start(){
    if(!pdf||!workflow||!valid)return
    perform(async()=>{
      const form=new FormData()
      const [id,version]=workflow.split('/')
      form.append('workflow',id);form.append('version',version)
      form.append('file',pdf);form.append('fields',JSON.stringify(fields))
      const result=await request('runs',form)
      setRun(await request('runs/'+result.id))
      load(undefined);confirm('')
    })
  }
  function decide(choice:string){
    if(!run)return
    perform(async()=>{
      await request('runs/'+run.id+'/decision',{choice,review:run.review??''})
      confirm('')
      if(choice==='edit'){
        const blob=await (await fetch(source(run))).blob()
        load(new File([blob],'Reviewed invoice.pdf'))
        choose(run.workflow+'/'+run.version);show(run.fields);validate(false);flag([])
      }
      setRun(await request('runs/'+run.id))
    })
  }

  return <main className="studio execution">
    <header><div><small>SIMULATED LEDGER</small><h1>Run invoice</h1></div>
      <span className="connection"><Activity size={16}/>{online?'Live updates':'Connecting…'}</span></header>
    {error&&<p role="alert">{error}</p>}
    {run!==undefined&&<div className="columns">
      <div className="card">
      {!active?<><h2>Prepare a run</h2>
        {!plans.length?<><p>Approve a workflow before using the browser executor.</p><a className="portal" href="#studio">Open Workflow Studio <ArrowRight size={17}/></a></>:<>
        <label>Approved workflow<select value={workflow} onChange={e=>choose(e.target.value)} disabled={busy}>
          {plans.map(v=><option key={key(v)} value={key(v)}>{v.plan.name} · {v.id.slice(0,6)} · v{v.version}</option>)}</select></label>
        <p>Preview a library invoice or choose a synthetic WorkTwin PDF.</p>
        <div className="bar"><select aria-label="Choose sample" disabled={busy} value={sample||files[0]||''} onChange={e=>{pick(e.target.value);load(undefined)}}>
          {files.map(f=><option key={f}>{f}</option>)}</select>
          <button disabled={busy||!files.length} onClick={()=>preview()}>Preview sample</button></div>
        <input aria-label="Upload run invoice" disabled={busy} type="file" accept="application/pdf" onChange={e=>{const file=e.target.files?.[0];if(file)preview(file);e.target.value=''}}/>
        {pdf&&<><h3>{pdf.name}</h3><div className="fields">{Object.entries(labels).map(([k,label])=><label key={k}>{label}
          <input disabled={busy} value={fields[k]??''} onChange={e=>{show({...fields,[k]:e.target.value});validate(false);flag([])}}/></label>)}</div>
          {issues.map((msg,i)=><p role="alert" key={i}>{msg}</p>)}
          {valid?<><strong className="valid"><ShieldCheck size={18}/>Invoice validated</strong>
          <p>Chromium will fill the form and stop for your approval. The PDF and run log stay on this computer.</p>
          <button className="portal" disabled={busy||!online} onClick={start}>Start run <ArrowRight size={16}/></button></>:
          <button disabled={busy} onClick={()=>perform(async()=>{
            const result=await request('studio/validate',fields)
            show(result.fields);flag(result.issues);validate(!result.issues.length)
          })}>Validate changes</button>}</>}
        </>}
      </>:<><h2>{reviewing?'Review submission':'Invoice in progress'}</h2>
      <a href={source(run)} target="_blank" rel="noreferrer">Open original PDF ↗</a>
      <p>{run.name} · v{run.version}</p>
      <table><thead><tr><th>Field</th><th>Extracted</th><th>{run.portal?'Portal':'Expected'}</th></tr></thead>
      <tbody>{Object.entries(labels).map(([k,label])=><tr key={k}><th>{label}</th><td>{run.extracted[k]||'—'}</td>
        <td className={run.extracted[k]!==run.fields[k]?'changed':''}>{(run.portal??run.fields)[k]||'—'}</td></tr>)}</tbody></table>
      {reviewing&&<>
        <p>All portal fields match the validated values. Corrections are highlighted. Approval saves this one invoice.</p>
        <label className="confirm"><input type="checkbox" checked={checked===run.id} onChange={e=>confirm(e.target.checked?run.id:'')}/>I checked the source and ledger values.</label>
        <div className="bar"><button className="portal" disabled={busy||!online||checked!==run.id} onClick={()=>decide('approve')}>Approve and submit</button>
        <button disabled={busy} onClick={()=>decide('edit')}>Edit</button>
        <button disabled={busy} onClick={()=>decide('reject')}>Reject</button></div>
      </>}
      </>}
      </div>
      <div className="card">
        <h2>Execution log</h2>
        {!run?<p>Actions and approval requests will appear here when a run starts.</p>:<>
          <div className="bar"><strong className="status">{run.state.replaceAll('_',' ')}</strong><small>{run.actions} / 40 actions</small></div>
          <p>{run.fields.invoice_number} · {run.name} v{run.version} · Run {run.id.slice(0,8)}</p>
          {['running','queued','awaiting_approval','approved'].includes(run.state)&&<button disabled={busy} onClick={()=>decide('cancel')}>Cancel run</button>}
          {run.state==='completed'&&<strong className="valid"><CheckCircle2 size={18}/>Saved record verified</strong>}
          {run.state==='paused'&&<p role="alert">{run.events.at(-1)?.message} Check the ledger before starting another run.</p>}
          {!active&&<a href={'/api/runs/'+run.id} download={'run-'+run.id+'.json'}>Download run report</a>}
          <ol>{run.events.slice().reverse().map((event,i)=><li key={i}><time>{new Date(event.at).toLocaleTimeString()}</time>{event.message}</li>)}</ol>
        </>}
      </div>
    </div>}
  </main>
}
