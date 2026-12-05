import React,{useEffect,useState} from 'react';
import {LiveOtel} from './LiveOtel';

const modelKey=p=>JSON.stringify({...p,layout:{},edges:p.edges.map(e=>({...e,observed:null}))});
export function Otel({project,onHighlight,onObserve,onExportFixes}) {
  const [result,setResult]=useState(null),[mode,setMode]=useState('redacted'),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [step,setStep]=useState(0),[playing,setPlaying]=useState(false);
  const key=modelKey(project)+mode, report=result?.key===key?result.value:null;
  const current=report?.spans[step];
  useEffect(()=>{if(!playing||!report)return;const timer=setInterval(()=>setStep(s=>{if(s>=report.spans.length-1){setPlaying(false);return s;}return s+1;}),900);return()=>clearInterval(timer);},[playing,report]);
  useEffect(()=>{if(current)onHighlight({nodes:current.nodes,edges:current.edges});},[current]);
  const load=async file=>{setResult(null);setError('');setPlaying(false);setBusy(true);try{
    if(!file||file.size>1024*1024)throw new Error('Plik przekracza 1 MiB. Podziel eksport.');
    const body=JSON.stringify({project,trace:await file.text(),content_mode:mode});
    if(new TextEncoder().encode(body).length>1024*1024)throw new Error('Graf i plik razem przekraczają limit żądania 1 MiB.');
    const r=await fetch('/otel/import',{method:'POST',headers:{'Content-Type':'application/json'},body});
    if(!r.ok)throw new Error(r.status===413?'Import przekracza 1 MiB.':'Nieprawidłowy OTLP JSON lub graf. Maksymalnie 500 spanów; sprawdź identyfikatory, czasy i rodziców.');
    setResult({key,value:await r.json()});setStep(0);
  }catch(e){setError(e.message);}finally{setBusy(false);}};
  return <section data-testid="otel-panel"><h3>Ślady OTel · plik offline</h3><span className="draft">szkic - do weryfikacji</span>
    <p>Redakcja jest zawsze włączona. Surowy plik nie jest zapisywany. Ślad opisuje również próby zakończone odmową, a nie tylko wykonane działania.</p>
    <LiveOtel project={project} onReport={value=>{setResult({key,value});setStep(0);setPlaying(false);}}/><label>Zakres treści<select aria-label="Zakres treści OTel" value={mode} onChange={e=>{setMode(e.target.value);setResult(null);setPlaying(false);}}><option value="redacted">Atrybuty po redakcji</option><option value="none">Bez treści — struktura i nazwy</option></select></label>
    <label>Plik OTLP JSON<input aria-label="Plik OTLP JSON" type="file" accept=".json" disabled={busy} onChange={e=>{load(e.target.files[0]);e.target.value='';}}/></label>
    {busy&&<p>Przetwarzam…</p>}{error&&<p role="alert">{error}</p>}{result&&!report&&<p>Graf uległ zmianie. Zaimportuj ślad ponownie.</p>}
    {report&&<><p>{report.summary.spans} spanów · {report.summary.traces} śladów · unmapped: {report.summary.unmapped}</p><p>{report.education.limitations}</p>
      <button onClick={()=>onObserve(report.observed)}>Zastosuj obserwacje do grafu</button><button onClick={()=>onHighlight(null)}>Wyczyść podświetlenie śladu</button>
      <p>Zastosowanie zastępuje liczniki poprzedniego importu. Zapis projektu utrwala tylko count/first_seen/last_seen, bez treści spanów.</p>
      <h3>Oś czasu</h3><button onClick={()=>setPlaying(v=>!v)}>{playing?'Pauza':'Odtwarzaj'}</button><button disabled={!step} onClick={()=>{setPlaying(false);setStep(s=>s-1);}}>Poprzedni span</button><button disabled={step>=report.spans.length-1} onClick={()=>{setPlaying(false);setStep(s=>s+1);}}>Następny span</button>
      <input aria-label="Pozycja na osi czasu" type="range" min="0" max={report.spans.length-1} value={step} onChange={e=>{setPlaying(false);setStep(Number(e.target.value));}}/>
      {current&&<article data-testid="otel-current"><strong>{step+1}. {current.name}</strong><p>{current.service} · status: {current.status}</p><p>{current.start} → {current.end}</p><p style={{overflowWrap:'anywhere'}}>trace: {current.trace_id}<br/>span: {current.span_id}<br/>parent: {current.parent_id||'korzeń'}</p><details><summary>Atrybuty po redakcji</summary><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify({attributes:current.attributes,events:current.events},null,2)}</pre></details></article>}
      <h3>Znaleziska i unmapped</h3>{!report.findings.length&&<p>Brak dopasowań w tym pliku; nie jest to dowód bezpieczeństwa.</p>}{report.findings.map((f,i)=><div className="control-card" data-testid={`otel-${f.kind}`} key={i}><p>{report.education.findings[f.kind]}</p>{f.rules.length>0&&<p>Reguły do przeglądu: {f.rules.join(', ')}</p>}<button onClick={()=>{setPlaying(false);onHighlight({nodes:f.nodes,edges:f.edges});}}>Podświetl ścieżkę</button></div>)}
      <h3>Uprawnienia bez obserwacji</h3><p>Kandydaci do przeglądu w tym oknie, także przy niepełnej instrumentacji. Nie usuwaj uprawnień wyłącznie na tej podstawie.</p>{report.unused_permissions.map(u=><div key={u.edge} data-testid="otel-unused"><strong>{u.edge}</strong><p>{u.reason}</p><button onClick={()=>onHighlight({nodes:u.nodes,edges:[u.edge]})}>Podświetl {u.edge}</button><button onClick={onExportFixes}>Przejdź do przeglądu IAM</button></div>)}
      <h3>Źródła</h3>{report.education.sources.map(url=><p key={url}><a href={url} target="_blank" rel="noreferrer">{new URL(url).hostname}</a></p>)}
    </>}
  </section>;
}
