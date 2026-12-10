import React,{useState} from 'react';

export function SecurityExport({project}) {
  const [kind,setKind]=useState('model_armor'),[target,setTarget]=useState(''),[role,setRole]=useState('roles/logging.viewer'),[duration,setDuration]=useState(900);
  const [result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const options={kind,target,role,duration_seconds:Number(duration)},key=JSON.stringify({project,options});
  const report=result?.key===key?result.value:null;
  const eligible=project.nodes.filter(n=>(kind==='pam'?['identity']:['agent','mcp_server','compute_unit']).includes(n.type));
  const generate=async()=>{setBusy(true);setError('');setResult(null);try{
    const body=JSON.stringify({project,options});
    if(new TextEncoder().encode(body).length>1024*1024)throw new Error('Graf przekracza limit 1 MiB.');
    const r=await fetch('/terraform/security-fixes',{method:'POST',headers:{'Content-Type':'application/json'},body});
    if(!r.ok)throw new Error('Sprawdź cel i czas dostępu (300–3600 sekund).');
    setResult({key,value:await r.json()});
  }catch(e){setError(e.message);}finally{setBusy(false);}};
  const download=()=>{const url=URL.createObjectURL(new Blob([report.code],{type:'text/plain'}));const a=document.createElement('a');a.href=url;a.download=report.filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
  return <section data-testid="security-export"><h3>Model Armor / PAM · propozycja do przeglądu</h3>
    <p>Eksport nie przypina zabezpieczeń do grafu ani nie potwierdza ich działania. Model Armor wymaga integracji aplikacji. PAM dotyczy czasowego dostępu operatora do projektu.</p>
    <label>Rodzaj propozycji<select value={kind} onChange={e=>{setKind(e.target.value);setTarget('');}}><option value="model_armor">Model Armor</option><option value="pam">PAM — operator</option></select></label>
    <label>Cel przeglądu<select value={target} onChange={e=>setTarget(e.target.value)}><option value="">Wybierz węzeł</option>{eligible.map(n=><option key={n.id} value={n.id}>{n.label}</option>)}</select></label>
    {kind==='pam'&&<><label>Rola w projekcie<select value={role} onChange={e=>setRole(e.target.value)}><option>roles/logging.viewer</option><option>roles/storage.objectViewer</option></select></label><label>Maksymalny czas dostępu (sekundy)<input type="number" min="300" max="3600" value={duration} onChange={e=>setDuration(e.target.value)}/></label></>}
    <button disabled={busy||!eligible.some(n=>n.id===target)} onClick={generate}>Przygotuj propozycję zabezpieczenia</button>{error&&<p role="alert">{error}</p>}
    {report&&<><p>{report.notice}</p><p>Zmienne do uzupełnienia w swoim Terraformie: {report.variables.join(', ')}</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:300,overflow:'auto'}}>{report.code}</pre><button onClick={download}>Pobierz propozycję zabezpieczenia</button><ul>{report.instructions.map(x=><li key={x}>{x}</li>)}</ul>{report.sources.map(url=><p key={url}><a href={url} target="_blank" rel="noreferrer">Dokumentacja providera 7.12.0</a></p>)}</>}
  </section>;
}
