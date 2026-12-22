import {useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowUpRight, FileText, Layers, Search, Download} from 'lucide-react'
import './style.css'
import Recorder from './Recorder'
import Studio from './Studio'
import Runs from './Runs'

function Library(){
  const [route,navigate]=useState(location.hash)
  const record=route==='#record'
  const studio=route.startsWith('#studio')
  const runs=route==='#runs'
  const [files,setFiles]=useState<string[]>([])
  const [query,setQuery]=useState('')
  const [selected,select]=useState('')
  const [status,message]=useState('Loading invoices…')
  useEffect(()=>{
    const onHash=()=>navigate(location.hash)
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
  const matches=files.filter(f=>f.toLowerCase().includes(query.toLowerCase()))
  return <>
    <nav><strong><Layers/>WorkTwin AI</strong><div className="tabs"><a href="#library" aria-current={!record&&!studio&&!runs}>Invoice library</a><a href="#record" aria-current={record}>Demonstrations</a><a href="#studio" aria-current={studio}>Workflow studio</a><a href="#runs" aria-current={runs}>Run invoice</a></div></nav>
    {runs?<Runs files={files} initial={selected}/>:studio?<Studio key={route} files={files} initial={selected}/>:record?<Recorder/>:<main><header><div><small>DEVELOPMENT SET</small><h1>Invoice library</h1></div>
      <a className="portal" href="http://127.0.0.1:8001/" target="_blank" rel="noreferrer">Open test portal <ArrowUpRight size={18}/></a>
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
