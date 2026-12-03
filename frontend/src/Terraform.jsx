import React,{useState} from 'react';

export function ImportReport({report}){
  return <div className="terraform-report"><span className="draft">szkic - do weryfikacji</span><p><b>Źródło: {report.source==='cai'?'stan Cloud Asset Inventory':report.kind==='plan'?'plan Terraforma — przed wdrożeniem':'stan Terraforma'}</b></p><p>Odwzorowane zasoby: {report.mapped.length} · Unmapped: {report.unmapped.length}</p>
    <p className="muted">To źródło grafu. Edycje w aplikacji nie zmieniają Terraforma ani GCP.</p>
    {report.unmapped.length>0&&<details open><summary>Unmapped — nieodwzorowane zasoby</summary><ul>{report.unmapped.map(a=><li key={a}><code>{a}</code></li>)}</ul></details>}
    <details><summary>Ograniczenia i ostrzeżenia ({report.warnings.length})</summary><ul>{report.warnings.map(w=><li key={w}>{w}</li>)}</ul></details>
    <details><summary>Odwzorowane zasoby i SHA-256 wejścia</summary><code>{report.sha256}</code><ul>{report.mapped.map(a=><li key={a}><code>{a}</code></li>)}</ul></details>
  </div>;
}

export function TerraformImport({onImport}){
  const [file,setFile]=useState(null),[annotation,setAnnotation]=useState(null),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
  async function preview(){
    setBusy(true);setError('');setResult(null);
    try{
      if(!file||file.size>4*1024*1024)throw Error('Wybierz plik JSON do 4 MiB.');
      if(annotation?.size>128*1024)throw Error('Adnotacje mogą mieć najwyżej 128 KiB.');
      const response=await fetch('/terraform/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({terraform:await file.text(),annotations:annotation?await annotation.text():''})});
      const data=await response.json();if(!response.ok)throw Error(data.detail||'Nie udało się zaimportować.');setResult(data);
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <div className="terraform-import"><p>Wczytaj wyłącznie JSON wygenerowany przez <code>terraform show -json</code>. Import działa lokalnie, bez łączenia z GCP. Nie obsługuje plików .tf.</p>
    <label className="field"><span>Plan lub stan JSON</span><input type="file" accept=".json" disabled={busy} onChange={e=>{setFile(e.target.files[0]||null);setResult(null);setError('');}}/></label>
    <label className="field"><span>Adnotacje YAML (opcjonalne)</span><input type="file" accept=".yaml,.yml" disabled={busy} onChange={e=>{setAnnotation(e.target.files[0]||null);setResult(null);setError('');}}/></label>
    <button className="primary" disabled={busy||!file} onClick={preview}>{busy?'Analizuję import…':'Sprawdź import'}</button>
    {error&&<p role="alert">{error}</p>}
    {result&&<><ImportReport report={result.report}/><p>{result.education.limitations}</p><button className="primary" onClick={()=>onImport(result.project)}>Wczytaj graf do edytora</button></>}
  </div>;
}
