import {ledgerUrl} from './workspace'
import {useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowUpRight, FileText, Layers, Search, Download,LayoutDashboard,History,Workflow,MonitorPlay,Play,ExternalLink,ChartColumn} from 'lucide-react'
import Benchmark from './Benchmark'
import './style.css'
import Recorder from './Recorder'
import Studio from './Studio'
import Runs from './Runs'
import Dashboard from './Dashboard'
import './shell.css'

const links=[
  ['dashboard','Dashboard',LayoutDashboard],['history','Run history',History],
  ['library','Invoice library',FileText],['record','Demonstrations',MonitorPlay],
  ['studio','Workflow studio',Workflow],['runs','Run invoice',Play],
  ['benchmark','Evaluation',ChartColumn],
] as const

function Library(){
  const [route,navigate]=useState(location.hash)
  const record=route==='#record'
  const studio=route.startsWith('#studio')
  const runs=route.startsWith('#runs')
  const active=route.slice(1).split('/')[0]||'dashboard'
  const [files,setFiles]=useState<string[]>([])
  const [query,setQuery]=useState('')
  const [selected,select]=useState('')
  const [status,message]=useState('Loading invoices…')
  useEffect(()=>{
    const onHash=()=>{navigate(location.hash);window.scrollTo(0,0)}
    window.addEventListener('hashchange',onHash)
    return ()=>window.removeEventListener('hashchange',onHash)
  },[])
  useEffect(()=>{
    fetch('/api/invoices').then(r=>r.json()).then((names:string[])=>{
      setFiles(names)
      select(names[0]??'')
      message('Generate the sample invoices to get started.')
    }).catch(()=>message('Could not load the invoice library.'))
  },[])
  useEffect(()=>{
    const label=links.find(([id])=>id===active)?.[1]??'Dashboard'
    document.title=label+' | WorkTwin AI'
  },[active])
  const matches=files.filter(f=>f.toLowerCase().includes(query.toLowerCase()))
  return <>
    <nav className="rail"><a className="brand" href="#dashboard"><Layers/>WorkTwin AI</a>
      <div className="links">{links.map(([id,label,Icon])=><a key={id} href={'#'+id} aria-current={active===id?'page':undefined}><Icon size={18}/>{label}</a>)}</div>
      <a className="external" href={ledgerUrl} target="_blank" rel="noreferrer">Test ledger <ExternalLink size={15}/></a>
      <div className="operator"><b>LO</b><div>Local operator<span>Simulation workspace</span></div></div>
    </nav>
    {active==='benchmark'?<Benchmark/>:runs?<Runs key={route} files={files} initial={selected}/>:studio?<Studio key={route} files={files} initial={selected}/>:record?<Recorder/>:active!=='library'?<Dashboard history={active==='history'} route={route}/>:<main><header><div><small>DEVELOPMENT SET</small><h1>Invoice library</h1></div>
      <a className="portal" href={ledgerUrl} target="_blank" rel="noreferrer">Open test portal <ArrowUpRight size={18}/></a>
    </header>
    {files.length?<article>
      <aside><label><Search size={18}/><input type="search" aria-label="Search invoices" placeholder="Search by number" value={query} onChange={e=>setQuery(e.target.value)}/></label>
      <p>{matches.length} synthetic PDFs</p>
      <div className="list">{matches.map(f=><button key={f} aria-pressed={f===selected} onClick={()=>select(f)}><FileText size={18}/>{f}</button>)}</div></aside>
      <section><div>{selected}<a href="#studio">Preview fields</a><a href={'/samples/'+selected} download><Download size={17}/> Download</a></div>
      <iframe title="Invoice preview" src={'/samples/'+selected+'#toolbar=0&view=FitH'}/></section>
    </article>:<p>{status}</p>}</main>}
  </>
}
createRoot(document.getElementById('root')!).render(<Library/>)
