import React,{useEffect,useState} from 'react';

const statusNames={satisfied:'Spełnione',unsatisfied:'Niespełnione',manual:'Ręczne',passed:'Spełnione',failed:'Niespełnione',skipped:'Ręczne'};

export function Packs({project,onHighlight,onExportFixes}) {
  const [framework,setFramework]=useState('agentic');
  const [catalog,setCatalog]=useState(null),[selected,setSelected]=useState(['baseline']),[checkov,setCheckov]=useState(null);
  const [result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const key=JSON.stringify({project:{...project,layout:{}},selected,checkov});
  const current=result?.key===key?result.value:null;
  useEffect(()=>{let live=true;fetch('/packs').then(async r=>{if(!r.ok)throw new Error('Katalog packów niedostępny');return r.json();}).then(r=>{if(live)setCatalog(r);}).catch(e=>{if(live)setError(e.message);});return()=>{live=false;};},[]);
  const apply=async()=>{setBusy(true);setError('');setResult(null);const requestKey=key;try{
    const body=JSON.stringify({project,packs:selected,checkov});
    if(new TextEncoder().encode(body).length>1024*1024)throw new Error('Limit żądania 1 MiB — zmniejsz graf lub raport.');
    const response=await fetch('/packs/evaluate',{method:'POST',headers:{'Content-Type':'application/json'},body});
    const value=await response.json();if(!response.ok)throw new Error(typeof value.detail==='string'?value.detail:'Błąd oceny packów');
    setResult({key:requestKey,value});
  }catch(e){setError(e.message);}finally{setBusy(false);}};
  const loadReport=async file=>{setCheckov(null);setResult(null);setError('');try{if(!file||file.size>1024*1024)throw new Error('Raport musi mieć do 1 MiB.');setCheckov(JSON.parse(await file.text()));}catch(e){setError(e.message);}};
  return <section data-testid="packs-panel">
    <h3>Policy packs</h3><span className="draft">szkic - do weryfikacji</span>
    <p>{catalog?.notice||'Wynik pokazuje pokrycie kontrolek technicznych; to nie jest certyfikacja ani ocena zgodności prawnej.'}</p>
    <p>Zastosowanie packa ocenia graf. Nie przypina kontrolek ani nie wdraża zmian.</p>
    {catalog?.packs.map(p=><label className="pack-choice" key={p.id}><input type="checkbox" checked={selected.includes(p.id)} disabled={p.status==='placeholder'} onChange={()=>setSelected(s=>s.includes(p.id)?s.filter(x=>x!==p.id):[...s,p.id])}/><span>{p.name} {p.status==='placeholder'?'— pusty szkielet':`· ${p.version}`}</span></label>)}
    <details><summary>Checkov / polityki GCP</summary><p>Skan wykonuje osobny CLI w kontenerze bez sieci. Wczytaj jego znormalizowany raport dla dokładnie tego samego planu. API nie uruchamia Dockera. Raport jest deklaratywnym wejściem, nie podpisanym dowodem.</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>python -m scripts.checkov_scan plan.json --output checkov.json</pre><label>Raport Checkov JSON<input type="file" accept=".json" onChange={e=>loadReport(e.target.files[0])}/></label>{checkov&&<button onClick={()=>setCheckov(null)}>Usuń raport Checkov</button>}</details>
    <button className="primary" disabled={busy||!selected.length||!catalog} onClick={apply}>{busy?'Oceniam…':'Zastosuj packi'}</button>
    {error&&<p role="alert">{error}</p>}
    {result&&!current&&<p>Graf, wybór packów lub raport uległ zmianie. Zastosuj ponownie.</p>}
    {current&&<div data-testid="pack-results">
      <button onClick={()=>onHighlight(null)}>Wyczyść podświetlenie packa</button>
      {current.packs.map(p=><div key={p.id}><h3>{p.name}</h3>{p.note&&<p>{p.note}</p>}{p.verified_on&&<p>Źródła sprawdzono: {p.verified_on}</p>}{p.placeholder&&<p>Szkielet — brak treści i oceny.</p>}<p>{Object.entries(p.summary).map(([s,n])=>`${statusNames[s]}: ${n}`).join(' · ')}</p>{p.controls.map(row=><details className="control-card" key={row.id} data-testid={`pack-${p.id}-${row.id}`}><summary>{row.id} · {statusNames[row.status]}</summary><p>{row.description}</p><p>{row.reason}</p><p>Ryzyka szczątkowe: {row.residual} · poziom: {row.enforcement_level}</p><p>{row.fix}</p>{row.required_evidence&&<><p>Odniesienie: {row.framework_reference}</p><strong>Dowody do ręcznego zebrania</strong><ul>{row.required_evidence.map(x=><li key={x}>{x}</li>)}</ul><p>Powiązane znaleziska techniczne: {row.findings.length}. Nie rozstrzygają oceny tej pozycji.</p></>}<button disabled={!row.nodes.length} onClick={()=>onHighlight({nodes:row.nodes,edges:row.edges})}>Podświetl ścieżki {row.id}</button>{row.fixes.some(f=>f.enforcement_level==='infrastructure')&&<button onClick={onExportFixes}>Eksportuj poprawki IAM</button>}{row.fixes.map(f=><p key={f.control}><strong>{f.control} · {f.enforcement_level}</strong><br/>{f.instruction}</p>)}{row.sources.map(url=><p key={url}><a href={url} target="_blank" rel="noreferrer">{new URL(url).hostname}</a></p>)}</details>)}</div>)}
      <h3>Macierz OWASP × wybrane packi</h3><select aria-label="Framework macierzy" value={framework} onChange={e=>setFramework(e.target.value)}><option value="agentic">Agentic 2026</option><option value="llm">LLM 2025</option></select><p>Wspólne reguły nie są dodatkowymi, niezależnymi dowodami. „Ręczne” obejmuje też brak mapowania.</p><div style={{overflowX:'auto'}}><table className="coverage-table" data-testid="pack-matrix"><thead><tr><th>ID</th>{current.packs.map(p=><th key={p.id}>{p.name}</th>)}</tr></thead><tbody>{(current.matrices?.[framework]||current.matrix).map(row=><tr key={row.id}><th>{row.id}</th>{row.packs.map(cell=><td key={cell.pack}>{statusNames[cell.status]}</td>)}</tr>)}</tbody></table></div>
      <h3>Checkov: {current.checkov.status}</h3><p>{current.checkov.message}</p>{current.checkov.status==='complete'&&<><p>Nieodwzorowane: {current.checkov.unmapped}</p>{current.checkov.checks.map((c,i)=><details className="control-card" key={i} data-testid="checkov-row"><summary>{c.check_id} · {statusNames[c.status]}</summary><p style={{overflowWrap:'anywhere'}}>{c.tf_address}</p><p>{c.unmapped?'Unmapped — brak zasobu w grafie':'Odwzorowano po tf_address'}</p><button disabled={c.unmapped} onClick={()=>onHighlight({nodes:c.nodes,edges:c.edges})}>Podświetl zasób {c.check_id}</button></details>)}</>}
    </div>}
  </section>;
}
