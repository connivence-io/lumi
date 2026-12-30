import { useObject, useRecords, POLL_MS } from '../data'
import type { OnOpenRecord } from '../types'
import { Empty, LoadError, LoadingRows } from './states'
import { RowButton } from '@lumi/kit'
import { useState } from 'react'

const phases = ['Running','Blocked','Review','Verified','Stopped']
function Progress({data}: {data: unknown}) {
  if(!Array.isArray(data)) return null
  const entries=data.filter((x): x is [string,string]=>Array.isArray(x) && x.length===2 && x.every(y=>typeof y==='string'))
  if(!entries.length) return null
  const tile=([label,status]:[string,unknown])=><div key={label} style={{flex:1,minWidth:0,padding:'12px 14px',borderRadius:12,background:'color-mix(in srgb,currentColor 5%,transparent)',overflowWrap:'anywhere'}}>
    <div style={{fontWeight:600}}>{label}</div>
    <div style={{marginTop:5,fontSize:13}}><span aria-hidden="true" style={{color:status==='Done'?'#2aa781':status==='Waiting'?'#8b95a8':'#cc903a'}}>● </span>{String(status)}</div>
  </div>
  return <div aria-label="Mission stages" style={{margin:'18px 0'}}>
    <div style={{display:'flex',gap:10}}>{entries.slice(0,2).map(tile)}</div>
    {entries.slice(2).map(e=><div key={e[0]}><div aria-hidden="true" style={{textAlign:'center',opacity:0.6}}>↓</div>{tile(e)}</div>)}
  </div>
}
export function Missions({onOpenRecord}: {onOpenRecord: OnOpenRecord}) {
  const docs = useObject('docs')
  const [page,setPage] = useState(1)
  const feed = useRecords(docs.data,{ filter:[{field:'slug',op:'contains',value:'mission-run-'}],page,pageSize:20 })
  if(docs.isError || feed.isError) return <LoadError title="Mission status unavailable" error={docs.error ?? feed.error} onRetry={()=>void (docs.isError?docs:feed).refetch()} />
  if(docs.isPending) return <LoadingRows />
  if(!docs.data) return <Empty title="No mission source" description="This workspace has no docs object." />
  if(feed.isPending || !feed.data) return <LoadingRows />
  const rows = feed.data.rows.filter(r=>r.object_id===docs.data?.id && typeof r.values.slug==='string' && r.values.slug.startsWith('mission-run-'))
  return <section style={{maxWidth:820,margin:'0 auto',padding:'16px 12px'}} aria-label="Missions">
    <div className="lumi-muted">Reported missions · checks every {POLL_MS/1000}s while open</div>
    {!rows.length && <Empty title="No reports here" description="Only missions with a workspace report appear here." />}
    {rows.map(r=>{
      const v=r.values, phase=typeof v.phase==='string' && phases.includes(v.phase)?v.phase:'Unknown'
      const steps=Array.isArray(v.steps)?v.steps.filter((t):t is string=>typeof t==='string'):[]
      return <article key={r.id} style={{padding:'20px 0',borderBottom:'1px solid color-mix(in srgb,currentColor 16%,transparent)'}}>
        <div style={{display:'flex',gap:10,flexWrap:'wrap',justifyContent:'space-between',fontSize:12}}><strong>{phase}</strong><time dateTime={typeof v.observed==='string'?v.observed:r.updated_at} className="lumi-muted">Reported {new Date(typeof v.observed==='string'?v.observed:r.updated_at).toLocaleString()}</time></div>
        <h3 style={{margin:'10px 0',overflowWrap:'anywhere'}}>{typeof v.title==='string'?v.title:'Mission'}</h3>
        {typeof v.summary==='string' && <p style={{lineHeight:1.5}}>{v.summary}</p>}
        <Progress data={v.progress} />
        {typeof v.detail==='string' && <p className="lumi-muted">{v.detail}</p>}
        {steps.length>0 && <ol style={{lineHeight:1.8,paddingLeft:20}}>{steps.map((step,i)=><li key={i}>{step}</li>)}</ol>}
        <RowButton className="lumi-row" onClick={()=>onOpenRecord(r.id)}>View evidence →</RowButton>
      </article>
    })}
    <div style={{display:'flex',justifyContent:'space-between'}}>{page>1 && <RowButton onClick={()=>setPage(page-1)}>Previous</RowButton>}{page*20<feed.data.total && <RowButton onClick={()=>setPage(page+1)}>Next</RowButton>}</div>
  </section>
}
