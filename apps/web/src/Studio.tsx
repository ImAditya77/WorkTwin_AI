import {useEffect,useState} from 'react'
import {ArrowUp,ArrowDown,Check,FileSearch,ShieldCheck} from 'lucide-react'
import './studio.css'

type Fields=Record<string,string>
type Version={id:string,version:number,state:string,created:string,plan:{
  name:string,order:string[],observed:string[],strategy:string,demo:string,usage:{model?:string,tokens?:number,latency_ms?:number}
}}
type Library={labels:Fields,provider?:string,versions:Version[]}
export type Review={category:string,payable:string,usage:{model:string,tokens:number,latency_ms:number}}
type Preview={fields:Fields,issues:string[],review?:Review}

export function ReviewOption({provider,enabled,toggle,busy}:{provider?:string,enabled:boolean,toggle:(v:boolean)=>void,busy:boolean}){
  if(!provider)return null
  return <label className="confirm"><input type="checkbox" disabled={busy} checked={enabled} onChange={e=>toggle(e.target.checked)}/>
    Send description, subtotal, tax and total to the {provider} AI model on preview.</label>
}

export function ReviewResult({review}:{review?:Review}){
  if(!review)return null
  return <div role="status"><strong>{review.category==='unknown'?'Category needs manual review':'AI suggestion \u00b7 '+review.category}</strong>
    <p>Payable amount matches {review.payable}. Category is advisory and stays out of the ledger.</p>
    <small>{review.usage.model} &middot; {review.usage.tokens} tokens &middot; {review.usage.latency_ms} ms</small></div>
}
const versionKey=(v:Version)=>v.id+'/'+v.version

export async function request(path:string,body?:unknown){
  const response=await fetch('/api/'+path,body===undefined?{cache:'no-store'}:
    body instanceof FormData?{method:'POST',body}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  const data=await response.json()
  if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Check the fields and try again.')
  return data
}

function InvoicePreview({provider,labels,files,initial,onPreview}:{provider?:string,labels:Fields,files:string[],initial:string,onPreview:(p:Fields)=>void}){
  const [sample,choose]=useState(initial)
  const [ai,toggle]=useState(false)
  const [preview,show]=useState<Preview>()
  const [source,setSource]=useState('')
  const [error,warn]=useState('')
  const [busy,wait]=useState(false)
  const [dirty,mark]=useState(false)
  async function read(file?:File,validate=false){
    wait(true);warn('');onPreview({})
    try{
      let result:Preview
      if(validate)result=await request('studio/validate',preview?.fields)
      else{
        show(undefined)
        const data=new FormData()
        const name=sample||files[0]
        if(file&&file.size>2097152)throw Error('Choose a PDF up to 2 MiB.')
        data.append('file',file??await (await fetch('/samples/'+name)).blob(),file?.name??name)
        if(ai&&provider)data.append('ai',provider)
        setSource(file?.name??name)
        result=await request('studio/extract',data)
      }
      show(result);mark(false)
      if(!result.issues.length)onPreview(result.fields)
    }catch(e){warn((e as Error).message)}finally{wait(false)}
  }
  return <div className="card">
    <h2><FileSearch size={20}/> Invoice preview</h2>
    <p>Choose a sample or upload a synthetic WorkTwin PDF. The workspace processes files on its server.</p>
    <ReviewOption provider={provider} busy={busy} enabled={ai} toggle={toggle}/>
    <div className="bar"><select aria-label="Sample invoice" value={sample||files[0]||''} onChange={e=>choose(e.target.value)}>
      {files.map(f=><option key={f}>{f}</option>)}</select>
      <button disabled={busy||!files.length} onClick={()=>read()}>Extract fields</button></div>
    <input aria-label="Upload synthetic PDF" type="file" accept="application/pdf" disabled={busy} onChange={e=>{
      const f=e.target.files?.[0];if(f)read(f);e.target.value=''
    }}/>
    {error&&<p role="alert">{error}</p>}
    {preview&&<><h3>{source}</h3>{!dirty&&<ReviewResult review={preview.review}/>}
      {dirty?<p>Validate your changes to update the mappings.</p>:preview.issues.length?
        preview.issues.map((issue,i)=><p role="alert" key={i}>{issue}</p>):<strong className="valid"><Check size={16}/>Invoice validated</strong>}
      <div className="fields">{Object.entries(labels).map(([k,label])=><label key={k}>{label}
        <input disabled={busy} value={preview.fields[k]??''} onChange={e=>{
          show({...preview,fields:{...preview.fields,[k]:e.target.value}});onPreview({});mark(true)
        }}/></label>)}</div>
      <button disabled={busy} onClick={()=>read(undefined,true)}>Validate changes</button>
      <p>Preview edits are temporary. Workflows store field names only.</p></>}
  </div>
}

function Editor({current,latest,labels,values,save,busy}:{current:Version,latest:boolean,labels:Fields,values:Fields,save:(path:string,body:unknown)=>void,busy:boolean}){
  const plan=current.plan
  const [name,rename]=useState(plan.name)
  const [order,setOrder]=useState(plan.order)
  const [confirmed,confirm]=useState(false)
  const edited=name!==plan.name||order.join()!==plan.order.join()
  function move(i:number,j:number){
    const copy=order.slice()
    ;[copy[i],copy[j]]=[copy[j],copy[i]]
    setOrder(copy);confirm(false)
  }
  return <div className="card">
    <small>{current.state.toUpperCase()} · V{current.version} · {plan.strategy.toUpperCase()}</small>
    <p>Demo {plan.demo.slice(0,8)} · {new Date(current.created).toLocaleString()}</p>
    {plan.usage.model&&<p>{plan.usage.model} · {plan.usage.tokens} tokens · {plan.usage.latency_ms} ms</p>}
    <label>Workflow name<input maxLength={80} value={name} disabled={!latest||busy} onChange={e=>{rename(e.target.value);confirm(false)}}/></label>
    <h3>1. Open New invoice in the test ledger</h3>
    <h3>2. Fill these fields in order</h3>
    <p>Inferred fields were untouched in the recording. Review their placement. Empty optional fields are skipped.</p>
    {order.map((k,i)=><div className="mapping" key={k}>
      <span>{i+1}</span><div><b>{labels[k]}</b> {!plan.observed.includes(k)&&<em>Inferred</em>}
      <code>invoice.{k}</code>
      {values[k]&&<span>{values[k]}</span>}</div>
      {latest&&<><button aria-label={'Move '+labels[k]+' up'} disabled={busy||i===0} onClick={()=>move(i,i-1)}><ArrowUp size={15}/></button>
      <button aria-label={'Move '+labels[k]+' down'} disabled={busy||i===order.length-1} onClick={()=>move(i,i+1)}><ArrowDown size={15}/></button></>}
    </div>)}
    <h3>3. Review and request approval</h3>
    <p>Only the simulated ledger is allowed. Each submission needs a separate human decision.</p>
    <h3>4. Submit once and verify</h3>
    <p>Require one saved record matching the invoice. Pause on uncertainty.</p>
    {!latest?<p>Historical version · Read only</p>:edited?
      <button className="portal" disabled={busy||!name.trim()} onClick={()=>save(versionKey(current)+'/edit',{name,order})}>Save revised draft</button>:
      current.state==='approved'?<><strong className="valid"><ShieldCheck/>Approved workflow</strong><a href="#runs">Run invoice →</a></>:<>
      <label className="confirm"><input type="checkbox" checked={confirmed} onChange={e=>confirm(e.target.checked)}/>I reviewed the mappings and permissions.</label>
      <button className="portal" disabled={!confirmed||busy} onClick={()=>save(versionKey(current)+'/approve',{approve:true})}>Approve workflow</button></>}
  </div>
}

export default function Studio({files,initial}:{files:string[],initial:string}){
  const [lib,setLib]=useState<Library>()
  const [demos,list]=useState<string[]>([])
  const [demo,choose]=useState('')
  const [hosted,enable]=useState(false)
  const [current,select]=useState<Version>()
  const [busy,wait]=useState(false)
  const [error,warn]=useState('')
  const [values,preview]=useState<Fields>({})
  useEffect(()=>{
    Promise.all([request('studio'),request('demos')]).then(([library,recordings])=>{
      setLib(library);list(recordings.saved)
      const id=location.hash.split('/')[1]
      choose(recordings.saved.includes(id)?id:recordings.saved[0]??'')
      const requested=location.hash.split('/').slice(1).join('/')
      select(library.versions.find((v:Version)=>versionKey(v)===requested)??library.versions[0])
    }).catch(()=>warn('Cannot load the studio. Check the dashboard server.'))
  },[])
  async function save(path:string,body:unknown){
    wait(true);warn('')
    try{
      const version=await request('studio/'+path,body)
      setLib(old=>old&&({...old,versions:[version,...old.versions]}));select(version)
    }catch(e){warn((e as Error).message)}finally{wait(false)}
  }
  return <main className="studio"><small>SIMULATION WORKSPACE</small><h1>Workflow studio</h1>
    <p>Draft a reusable invoice workflow. Approval here never submits an invoice.</p>
    {error&&<p role="alert">{error}</p>}
    {lib&&<div className="columns">
      <div><div className="card"><h2>Learn from a demonstration</h2>
      {demos.length?<><div className="bar"><select aria-label="Recording" value={demo} onChange={e=>choose(e.target.value)}>
        {demos.map(id=><option key={id} value={id}>{id==='00000000000000000000000000000001'?'Scripted sample':'Demo '+id.slice(0,8)}</option>)}</select>
        <button className="portal" disabled={busy} onClick={()=>save('draft',{demo,ai:hosted?lib.provider:undefined})}>Generate draft</button></div>
        {lib.provider?<label className="confirm"><input type="checkbox" checked={hosted} onChange={e=>enable(e.target.checked)}/>Send action names and field identifiers to the {lib.provider} AI model for ordering.</label>:<p>Local drafting · No AI model configured</p>}</>:<a href="#record">Record your first demonstration →</a>}
      </div><InvoicePreview provider={lib.provider} labels={lib.labels} files={files} initial={initial} onPreview={preview}/></div>
      <div><div className="card"><h2>Workflow library</h2>
      {current?<select aria-label="Workflow version" disabled={busy} value={versionKey(current)} onChange={e=>select(lib.versions.find(v=>versionKey(v)===e.target.value))}>
        {lib.versions.map(v=><option key={versionKey(v)} value={versionKey(v)}>{v.plan.name} · {v.id.slice(0,6)} · v{v.version} · {v.state}</option>)}</select>:<p>Generate a draft to inspect its steps and field mappings.</p>}</div>
      {current&&<Editor key={versionKey(current)} current={current} latest={lib.versions.find(v=>v.id===current.id)?.version===current.version}
       labels={lib.labels} values={values} save={save} busy={busy}/>}</div>
    </div>}
  </main>
}
