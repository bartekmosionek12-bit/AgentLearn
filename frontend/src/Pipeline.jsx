import React, {useEffect, useState} from 'react';

const labels={pass:'Zaliczone',findings:'Znaleziska',error:'Błąd',no_input:'Brak danych',unsupported:'Nieobsługiwane'};
const gates={pass:'Kontrole zaliczone',blocked:'Bramka zablokowana',error:'Błąd potoku',incomplete:'Niepełne pokrycie'};
export function Pipeline({project}) {
  const [data,setData]=useState(null),[profile,setProfile]=useState(null),[error,setError]=useState('');
  const [refresh,setRefresh]=useState(0);
  useEffect(()=>{
    const abort=new AbortController();
    setError('');setData(null);setProfile(null);
    fetch('/pipeline',{signal:abort.signal}).then(r=>{if(!r.ok)throw Error();return r.json();}).then(setData)
      .catch(e=>{if(e.name!=='AbortError')setError('Nie udało się odczytać raportu.');});
    fetch('/live/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(project),signal:abort.signal})
      .then(r=>r.ok?r.json():null).then(p=>setProfile(p?.project_hash||null)).catch(()=>{});
    return ()=>abort.abort();
  },[project,refresh]);
  const report=data?.report, education=data?.education;
  return <div className="pipeline-panel">
    <div className="pipeline-intro">{education?.review_status==='ai_draft'&&<span className="draft">szkic - do weryfikacji</span>}<p>{education?.description}</p><button onClick={()=>setRefresh(n=>n+1)}>Odśwież wyniki</button></div>
    {error&&<p role="alert">{error}</p>}
    {!data&&!error&&<p>Odczyt raportu…</p>}
    {data?.state==='empty'&&<p>Brak uruchomienia potoku. Uruchom polecenie z instrukcji docs/PIPELINE.md.</p>}
    {data?.state==='invalid'&&<p role="alert">Raport jest uszkodzony lub ma nieobsługiwany format. Wynik nie jest zaliczony.</p>}
    {report&&<>
      <div className={`pipeline-gate gate-${data.gate}`}><strong>{gates[data.gate]}</strong><span>{new Date(report.created_at).toLocaleString('pl-PL')}</span></div>
      <div className="pipeline-overview">{['trivy','syft','gitleaks','cosign','safeloadai',...(report.tools.checkov?['checkov']:[])].map(tool=>{
        const rows=report.checks.filter(c=>c.tool===tool);
        const status=['error','findings','unsupported','no_input','pass'].find(s=>rows.some(c=>c.status===s));
        return <div key={tool} className={`status-${status}`}><b>{tool==='safeloadai'?'SafeLoadAI':tool}</b><span>{labels[status]||'Brak kontroli'}</span><small>kontrole: {rows.length}</small></div>;
      })}</div>
      {data.stale&&<p role="alert">Raport starszy niż 24 godziny — uruchom skan ponownie.</p>}
      <p className="pipeline-scope">{profile===report.profile?'Profil eksportu zgodny z otwartym grafem.':'Raport innego profilu lub graf bez profilu wykonawczego.'} Zgodność profilu nie potwierdza aktualnego stanu uruchomionych kontenerów.</p>
      <details><summary>Identyfikatory i wersje narzędzi</summary><p>Przebieg: <code>{report.run_id}</code><br/>Commit: <code>{report.commit}</code>{report.dirty?' + zmiany lokalne':''}<br/>Profil: <code>{report.profile}</code><br/>Źródła SHA-256: <code>{report.source_hash}</code></p>{Object.entries(report.tools).map(([tool,version])=><p key={tool}><b>{tool}</b>: <code>{version}</code></p>)}</details>
      <div className="pipeline-checks">{report.checks.map((c,i)=><article className={`pipeline-check status-${c.status}`} key={i}>
        <header><h3>{c.tool==='safeloadai'?'SafeLoadAI':c.tool}</h3><span>{labels[c.status]}</span></header>
        <code>{c.subject}</code><div className="pipeline-counts">{Object.entries(c.counts).filter(([,n])=>n>0).map(([k,n])=><span key={k}>{k}: <b>{n}</b></span>)}</div><p>{c.note}</p>
      </article>)}</div>
      <p className="muted">{education?.limitations}</p>
    </>}
    <details><summary>Zakres i źródła</summary><p>{education?.scope}</p>{education?.sources.map(url=>/^https:\/\//.test(url)&&<p key={url}><a href={url} target="_blank" rel="noreferrer">{new URL(url).hostname}</a></p>)}</details>
  </div>;
}
