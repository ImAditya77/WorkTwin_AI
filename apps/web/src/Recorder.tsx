import {useState,useEffect} from 'react'
import {Circle,Square,Check,Play,Pause,ShieldCheck,Trash2} from 'lucide-react'
import './recorder.css'

type Step={label:string,role:string,action:string,at:string,image?:string,controls:{label:string}[]}
type Demo={id:string,state:string,started:string,issue:string,events:Step[],saved:string[],desktop?:boolean}
const actions:Record<string,string>={navigate:'Opened',click:'Clicked',change:'Changed'}
const clock=(at:string)=>new Date(at).toLocaleTimeString()

async function api(path='',post=false){
  const r=await fetch('/api/demos'+path,{cache:'no-store',...(post?{method:'POST',headers:{'Content-Type':'application/json'},
    body:path==='/start'?JSON.stringify({consent:true}):undefined}:{})})
  if(!r.ok) throw Error((await r.json()).detail||'Request failed')
  return r.json()
}

function Timeline({events}:{events:Step[]}){
  const [index,go]=useState(0)
  const [playing,play]=useState(false)
  const step=events[index]
  const frame=events.slice(0,index+1).reverse().find(e=>e.action==='navigate')
  useEffect(()=>{
    if(!playing)return
    document.getElementById('step-'+index)?.scrollIntoView({block:'nearest'})
    const t=setTimeout(()=>index+1<events.length?go(index+1):play(false),1300)
    return ()=>clearTimeout(t)
  },[index,playing,events.length])
  if(!step)return null
  return <article>
    <aside><button className="portal" onClick={()=>{if(index===events.length-1)go(0);play(!playing)}}>
      {playing?<Pause size={16}/>:<Play size={16}/>}{playing?'Pause':'Play timeline'}</button>
      <p>{events.length} steps · Preview only</p>
      <div className="list">{events.map((e,i)=><button key={i} id={'step-'+i} aria-pressed={index===i} onClick={()=>{play(false);go(i)}}>
        {i+1} <span>{actions[e.action]} {e.label}</span></button>)}</div></aside>
    <section><div>{step.label} <small>{clock(step.at)} · {step.role}</small></div>
      {frame?.image?<img alt={'Redacted checkpoint for '+frame.label} src={'data:image/png;base64,'+frame.image}/>:<p>No checkpoint for this page.</p>}
      <p>Page at entry · {frame?.label}</p>
      {!!frame?.controls.length&&<p>Fields · {frame.controls.map(c=>c.label).join(', ')}</p>}
    </section>
  </article>
}

export default function Recorder(){
  const [active,set]=useState<Demo>()
  const [archive,open]=useState<Demo>()
  const [consent,agree]=useState(false)
  const [busy,wait]=useState(false)
  const [error,warn]=useState('')
  const demo=archive??active
  const live=active?.state==='starting'||active?.state==='recording'
  useEffect(()=>{
    let cancelled=false
    let timer:number
    async function refresh(){
      try{
        const d=await api()
        if(cancelled)return
        set(d)
        if(['starting','recording'].includes(d.state))timer=window.setTimeout(refresh,800)
      }catch{if(!cancelled)warn('Dashboard unavailable. Reload to reconnect.')}
    }
    if(!busy)refresh()
    return ()=>{cancelled=true;clearTimeout(timer)}
  },[busy])
  async function act(action:string,key?:string){
    wait(true);warn('')
    try{
      if(key)open(await api('/'+key))
      else{
        if(action==='start'&&!consent)return
        await api(action==='start'?'/start':'/'+active?.id+'/'+action,true)
        agree(false)
      }
    }catch(e){warn((e as Error).message)}finally{wait(false)}
  }
  return <main className="demos">
    <header><div><small>SIMULATION WORKSPACE</small><h1>Demonstrations</h1></div>
    {archive?<div className="choices"><a className="portal" href={'#studio/'+archive.id}>Create workflow</a><button onClick={()=>open(undefined)}>Back to recordings</button></div>:live?
    <button className="stop" disabled={busy} onClick={()=>act('stop')}><Square size={15}/>Stop recording</button>:
    active?.state==='review'&&<div className="choices">
      <button disabled={busy} onClick={()=>act('discard')}><Trash2 size={16}/>Discard</button>
      <button className="portal" disabled={busy||!active.events.length} onClick={()=>act('save')}><Check size={16}/>Save demonstration</button></div>}</header>
    {error&&<p role="alert">{error}</p>}
    {demo?.issue&&<p role="alert">{demo.issue}</p>}
    {demo?.state==='idle'&&<>
      {demo.desktop===false?<div className="panel"><strong><ShieldCheck/>Desktop recording is offline</strong>
        <p>Use the scripted sample below to explore workflow review and execution. For live demonstrations, run WorkTwin on a desktop with Chrome.</p></div>:
      <div className="panel"><strong><ShieldCheck/>Record invoice entry</strong>
      <p>Use synthetic data in the new Chrome window. WorkTwin records test portal pages, clicks, field changes and masked screenshots for up to 10 minutes. Entered values are omitted.</p>
      <p>Stop here or close the window to review. Saving keeps a local copy. Discarding a recording leaves submitted ledger records intact.</p>
      <label><input type="checkbox" checked={consent} onChange={e=>agree(e.target.checked)}/>I consent to recording this demonstration.</label>
      <button className="portal" disabled={!consent||busy} onClick={()=>act('start')}><Circle size={15}/>Start recording</button></div>}
      <h2>Saved demonstrations</h2>
      {active?.saved.length?active.saved.map(id=><button className="entry" key={id} disabled={busy} onClick={()=>act('',id)}><Play size={16}/> {id==='00000000000000000000000000000001'?'Scripted sample':'Invoice entry · '+id.slice(0,8)}</button>):<p>No saved recordings yet.</p>}
    </>}
    {live&&active&&<div className="panel" aria-live="polite"><strong><Circle color="#b94a39" size={16}/>{active.state==='starting'?'Opening Chrome…':'Recording the test portal'}</strong>
      <p>Return here to stop and review. Only the dedicated portal window is recorded.</p>
      {active.events.slice(-6).map((e,i)=><p key={i}>{clock(e.at)} · {actions[e.action]} {e.label}</p>)}</div>}
    {demo?.state==='review'&&<><p>{archive?'Saved':'Unsaved'} · {new Date(demo.started).toLocaleString()} · Playback never runs portal actions.</p><Timeline key={demo.id} events={demo.events}/></>}
  </main>
}
