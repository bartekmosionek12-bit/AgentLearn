import React,{useEffect,useState} from 'react';
import {NetworkExport} from './NetworkExport';
import {SecurityExport} from './SecurityExport';

async function post(url,body) {
  const encoded=JSON.stringify(body);
  if(new TextEncoder().encode(encoded).length>1024*1024&&url!=='/terraform/import')throw new Error('Limit 1 MiB — wybierz mniejsze projekty.');
  const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:encoded});
  const data=await response.json();
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Nieprawidłowy projekt.');
  return data;
}

export function TerraformFixes({project}) {
  const [preview,setPreview]=useState(null),[error,setError]=useState(''),[after,setAfter]=useState(null),[annotations,setAnnotations]=useState(null),[comparison,setComparison]=useState(null),[busy,setBusy]=useState(false);
  useEffect(()=>{let live=true;post('/terraform/fixes',project).then(r=>{if(live)setPreview(r);}).catch(e=>{if(live)setError(e.message);});return()=>{live=false;};},[project]);
  const download=()=>{const url=URL.createObjectURL(new Blob([preview.code],{type:'text/plain;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='security_fixes.tf';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
  const compare=async()=>{setBusy(true);setError('');setComparison(null);try{
    if(!after||after.size>4*1024*1024||annotations?.size>128*1024)throw new Error('Wybierz plan JSON do 4 MiB i adnotacje do 128 KiB.');
    const text=await after.text();
    const imported=await post('/terraform/import',{terraform:text,annotations:annotations?await annotations.text():''});
    const result=await post('/terraform/compare',{before:project,after:imported.project});
    setComparison({...result,unmapped:imported.report.unmapped,warnings:imported.report.warnings});
  }catch(e){setError(e.message);}finally{setBusy(false);}};
  return <div className="education" data-testid="terraform-fixes">
    <span className="draft">szkic - do weryfikacji</span>
    <p>Eksport IAM i osobna propozycja sieci. Niczego nie wdrażamy. Pobierasz osobny plik do przeglądu; istniejące pliki Terraform pozostają pod Twoją kontrolą.</p>
    {error&&<p role="alert">{error}</p>}
    {!preview&&!error&&<p>Przygotowuję podgląd…</p>}
    {preview&&<>
      <details><summary>Dlaczego tylko IAM member?</summary><p>{preview.education.why}</p></details>
      <p>{preview.education.limitations}</p>
      <h3>Podgląd security_fixes.tf</h3><p>Propozycje nadań: {preview.grants.length}. Sprawdź każdą rolę i wymagania aplikacji.</p>
      <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:300,overflow:'auto'}} data-testid="fix-code">{preview.code}</pre>
      <button className="primary" onClick={download}>Pobierz security_fixes.tf</button>
      <h3>Zmiany ręczne do przeglądu</h3>
      {preview.manual_changes.map((m,i)=><div className="control-card" key={i}><strong>{m.target}</strong><p>{m.instruction}</p><p style={{overflowWrap:'anywhere'}}>{m.tf_addresses.join(', ')||'Brak adresu Terraform — wskaż zasób ręcznie.'}</p></div>)}
      <h3>Do wdrożenia w kodzie aplikacji / w procesie</h3>
      {preview.other_controls.filter(c=>c.enforcement_level!=='infrastructure').map(c=><div className="control-card" key={c.control+c.target}><strong>{c.title} · {c.enforcement_level}</strong><p>{c.instruction}</p></div>)}
      <p>Pozostałe kontrolki infrastruktury wymagają osobnego przeglądu; propozycję sieci przygotujesz poniżej.</p>
      <NetworkExport project={project}/><SecurityExport project={project}/><h3>Weryfikacja przed / po</h3><p>Po ręcznej zmianie kodu wykonaj terraform plan i terraform show -json. Wczytaj nowy plan oraz te same adnotacje co wcześniej. Porównanie nie zastępuje projektu w edytorze.</p>
      <label>Plan po zmianie JSON<input type="file" accept=".json" onChange={e=>{setAfter(e.target.files[0]);setComparison(null);}}/></label>
      <label>Adnotacje do planu po zmianie<input type="file" accept=".yaml,.yml" onChange={e=>{setAnnotations(e.target.files[0]);setComparison(null);}}/></label>
      <button disabled={!after||busy} onClick={compare}>{busy?'Porównuję…':'Porównaj przed / po'}</button>
      {comparison&&<div data-testid="fix-comparison"><p>{comparison.warning}</p>{[['resolved','Zniknęły'],['remaining','Pozostały'],['added','Nowe']].map(([key,label])=><div key={key}><h4>{label}: {comparison[key].length}</h4><ul>{comparison[key].map((row,i)=><li key={i}>{(row.after||row).rule_id} · {(row.after||row).title}{row.after?` (${row.before.status} → ${row.after.status})`:''}</li>)}</ul></div>)}<details><summary>Ograniczenia nowego importu: {comparison.warnings.length} · unmapped: {comparison.unmapped.length}</summary><ul>{[...comparison.unmapped,...comparison.warnings].map((x,i)=><li key={i}>{x}</li>)}</ul></details></div>}
      <h3>Źródła</h3>{preview.education.sources.map(url=><p key={url}><a href={url} target="_blank" rel="noreferrer">{new URL(url).hostname}</a></p>)}
    </>}
  </div>;
}
