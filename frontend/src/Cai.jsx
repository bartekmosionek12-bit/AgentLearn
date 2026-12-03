import React,{useState} from 'react';
import {ReactFlow,ReactFlowProvider,Background,Controls} from '@xyflow/react';
const names={code:'KOD · Terraform',state:'STAN · CAI',behavior:'ZACHOWANIE · OTel'};
const colors={code:'#447eb1',state:'#358a76',behavior:'#ba8050'};
const kinds={state_only:'W stanie, nie w kodzie',code_only:'W kodzie, nie w stanie',configuration_changed:'Różna konfiguracja',state_relation_only:'Relacja tylko w stanie',code_relation_only:'Relacja tylko w kodzie',iam_changed:'Różne role IAM',behavior_outside_model:'Zachowanie poza kodem i stanem'};
export function Cai({project,onImport}) {
  const [files,setFiles]=useState({}),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [layers,setLayers]=useState(['code','state','behavior']),[selected,setSelected]=useState(null);
  const load=(key,file)=>{setFiles(f=>({...f,[key]:file}));setResult(null);setError('');};
  const compare=async()=>{setBusy(true);setError('');setResult(null);try{
    for(const f of Object.values(files))if(f?.size>1024*1024)throw new Error('Każdy plik musi mieć do 1 MiB.');
    const body=JSON.stringify({project,cai:await files.cai.text(),bindings:files.bindings?JSON.parse(await files.bindings.text()):{},trace:files.trace?await files.trace.text():null});
    if(new TextEncoder().encode(body).length>1024*1024)throw new Error('Łączne żądanie przekracza 1 MiB.');
    const response=await fetch('/cai/compare',{method:'POST',headers:{'Content-Type':'application/json'},body});
    if(!response.ok)throw new Error('Nieprawidłowy eksport, mapowanie lub przekroczone limity. Sprawdź kompletność plików i adresy zasobów.');
    setResult(await response.json());setSelected(null);
  }catch{setError('Nie udało się porównać plików. Wymagany CAI Asset JSON/JSONL, poprawne mapowanie i graf do 100 węzłów / 300 krawędzi; łącznie do 1 MiB.');}finally{setBusy(false);}};
  const active=n=>n.layers.some(l=>layers.includes(l));
  const nodeRows=result?.nodes.filter(active)||[];
  const ids=new Set(nodeRows.map(n=>n.id));
  const tint=n=>colors[layers.length===1&&n.layers.includes(layers[0])?layers[0]:n.provenance==='otel'?'behavior':n.provenance==='cai'?'state':'code'];
  const nodes=nodeRows.map(n=>({id:n.id,position:{x:(result.nodes.indexOf(n)%4)*230,y:Math.floor(result.nodes.indexOf(n)/4)*115},data:{label:<span><strong>{n.label}</strong><br/>{n.type}<br/>{n.layers.map(l=>names[l].split(' ')[0]).join(' · ')}</span>},style:{border:`${selected?.nodes.includes(n.id)?4:2}px solid ${tint(n)}`,background:'#fff',width:200,fontSize:11}}));
  const edges=(result?.edges||[]).filter(e=>active(e)&&ids.has(e.source)&&ids.has(e.target)).map(e=>({...e,type:'smoothstep',label:e.type,style:{stroke:tint(e),strokeWidth:selected?.edges.includes(e.id)?4:2}}));
  return <section data-testid="cai-panel"><span className="draft">szkic - do weryfikacji</span><p>Porównanie offline. Nie pobiera danych z GCP i niczego nie wdraża.</p>
    <label>Eksport CAI JSON / JSONL<input aria-label="Eksport CAI" type="file" disabled={busy} onChange={e=>load('cai',e.target.files[0])}/></label>
    <label>Mapowanie CAI → Terraform (JSON, opcjonalne)<input aria-label="Mapowanie CAI" type="file" disabled={busy} onChange={e=>load('bindings',e.target.files[0])}/></label>
    <p>Mapowanie: obiekt „pełna nazwa //… zasobu CAI”: „adres zasobu Terraform”. Bez mapowania podobne nazwy nie są łączone.</p>
    <label>Ślad OTLP JSON (opcjonalny, bez treści)<input aria-label="Ślad do porównania" type="file" disabled={busy} onChange={e=>load('trace',e.target.files[0])}/></label>
    <button className="primary" disabled={busy||!files.cai} onClick={compare}>{busy?'Porównuję…':'Porównaj warstwy'}</button>{error&&<p role="alert">{error}</p>}
    {result&&<><p>{result.education.limitations}</p><p>Jawnych powiązań: {result.bindings_count}. Unmapped CAI: {result.state.report.unmapped.length}.</p>
      <div>{Object.entries(names).map(([id,name])=><label className="pack-choice" key={id}><input type="checkbox" checked={layers.includes(id)} onChange={()=>setLayers(s=>s.includes(id)?s.filter(x=>x!==id):[...s,id])}/><span style={{color:colors[id]}}>{name}</span></label>)}</div>
      <div style={{height:440,width:'100%',border:'1px solid #ccd5de'}} data-testid="layers-graph"><ReactFlowProvider><ReactFlow key={layers.join(',')} nodes={nodes} edges={edges} fitView nodesDraggable={false} nodesConnectable={false} minZoom={0.1}><Background/><Controls showInteractive={false}/></ReactFlow></ReactFlowProvider></div>
      <p>Graf porównawczy jest tylko do odczytu. Kolory pokazują pochodzenie; etykiety — obecność w warstwach.</p>
      <button onClick={()=>onImport(result.state.project)}>Wczytaj graf stanu CAI</button>
      <h3>Różnice ({result.findings.length})</h3>{result.findings.map((f,i)=><div className="control-card" key={i} data-testid={`drift-${f.kind}`}><strong>{kinds[f.kind]}</strong><p>{f.detail}</p><button onClick={()=>setSelected(f)}>Podświetl różnicę</button></div>)}
      <details><summary>Ostrzeżenia i unmapped</summary>{result.state.report.unmapped.map(x=><p key={x}>{x}</p>)}{result.state.report.warnings.map((w,i)=><p key={i}>{w}</p>)}</details>
      <h3>Źródła</h3>{result.education.sources.map(url=><p key={url}><a href={url} target="_blank" rel="noreferrer">{new URL(url).hostname}</a></p>)}
    </>}
  </section>;
}
