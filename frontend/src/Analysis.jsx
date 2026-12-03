import {coverageRows} from './coverage';
import {Packs} from './Packs';
import {Otel} from './Otel';
import React, {useEffect, useState} from 'react';

export function useAnalysis(project) {
  const key=project ? JSON.stringify({...project,layout:{}}) : '';
  const [result,setResult]=useState(null),[retry,setRetry]=useState(0);
  useEffect(()=>{
    if(!key)return;
    let live=true;
    const controller=new AbortController();
    const timer=setTimeout(async()=>{
      try {
        const response=await fetch('/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:key,signal:controller.signal});
        const data=await response.json();
        if(!response.ok)throw new Error(Array.isArray(data.detail)?data.detail.map(e=>`${e.path||'Graf'}: ${e.message}`).join('\n'):String(data.detail||'Analiza niedostępna'));
        if(live)setResult({key,retry,report:data});
      } catch(e) {if(live&&e.name!=='AbortError')setResult({key,retry,error:e.message});}
    },300);
    return()=>{live=false;clearTimeout(timer);controller.abort();};
  },[key,retry]);
  return {...(result?.key===key&&result?.retry===retry ? result : {pending:true}),retry:()=>setRetry(n=>n+1)};
}

const stateNames={open:'Otwarte',reduced:'Obniżone',mitigated:'Zneutralizowane'};
const coverageNames={covered:'Pokryte',partial:'Częściowo',missing:'Brak',unassessed:'Nie oceniono'};
const severityNames={high:'wysokie',medium:'średnie',low:'niskie'};

export function AnalysisPanel({analysis,catalog,project,activeId,onSelect,onApply,onToggle,onExplain,onExportFixes,onHighlight,onObserve,draftLabel}) {
  const [view,setView]=useState('risks');
  const report=analysis.report;
  const finding=report?.findings.find(f=>f.id===activeId);
  const label=id=>project.nodes.find(n=>n.id===id)?.label||id;
  return <section className="analysis-panel" aria-label="Analiza ryzyk">
    <h2>Analiza na żywo</h2><p className="muted">Wynik modelu deklaratywnego. Nie potwierdza działania zabezpieczeń.</p>
    <div className="analysis-tabs">{[['risks','Ryzyka'],['controls','Co jeśli'],['coverage','OWASP'],['packs','Packi'],['otel','Ślady OTel']].map(([id,title])=><button key={id} aria-pressed={view===id} onClick={()=>setView(id)}>{title}</button>)}</div>
    {view==='otel'&&<Otel project={project} onHighlight={onHighlight} onObserve={onObserve} onExportFixes={onExportFixes}/>}
    {view==='packs'&&<Packs project={project} onHighlight={onHighlight} onExportFixes={onExportFixes}/>}
    {analysis.pending&&<p data-testid="analysis-pending">Aktualizuję analizę…</p>}
    {analysis.error&&<div className="analysis-error" data-testid="analysis-error"><strong>Brak aktualnego wyniku</strong><p>{analysis.error}</p><button onClick={analysis.retry}>Ponów analizę</button></div>}
    {report&&<div className="risk-summary" data-testid="risk-summary">{Object.entries(stateNames).map(([key,title])=><div key={key}><strong>{report.summary[key]||0}</strong><span>{title}</span></div>)}</div>}
    {view==='controls'&&<><h3>Co jeśli wyłączę zabezpieczenie?</h3><p className="muted">Przełącznik zmienia model i ponawia analizę. Kontrolka pozostaje przypięta; stan można zapisać.</p>{!project.controls.length&&<p>Brak przypiętych kontrolek. Dodaj je z ryzyka lub właściwości elementu.</p>}{project.controls.map(c=><div className="whatif-card" key={c.id}><label><input type="checkbox" checked={c.enabled} onChange={()=>onToggle(c.id)}/><span>{catalog.controls[c.control].title}<small>{label(c.target)} · {c.enabled?'włączona':'wyłączona'}</small></span></label>{draftLabel(catalog.controls[c.control])}<button onClick={()=>onExplain(catalog.controls[c.control])}>Dlaczego</button></div>)}</>}
    {report&&view==='coverage'&&<><h3>Pokrycie znalezionych ryzyk</h3><p className="muted">Pokryte: wszystkie znaleziska zneutralizowane. Częściowo: co najmniej jedno obniżone lub zneutralizowane. Brak: wszystkie otwarte. Brak znalezisk oznacza „Nie oceniono”, a nie bezpieczeństwo ani zgodność z OWASP.</p>{draftLabel(catalog.frameworks)}{['agentic','llm'].map(framework=><div key={framework}><h3><a href={catalog.frameworks[framework].source} target="_blank" rel="noreferrer">OWASP {framework==='agentic'?'Agentic':'LLM'} {catalog.frameworks[framework].edition}</a></h3><table className="coverage-table"><thead><tr><th>Pozycja</th><th>Stan</th><th>Reguły / wyniki</th></tr></thead><tbody>{coverageRows(report,catalog,framework).map(row=><tr key={row.id} data-testid={`coverage-${row.id}`}><th>{row.id}</th><td>{coverageNames[row.status]}</td><td>{row.rules} / {row.findings}</td></tr>)}</tbody></table></div>)}<p className="muted">Mapowania są autorską interpretacją. Katalog nie pokrywa wszystkich zagrożeń.</p></>}
    {report&&view==='risks'&&<>{!report.findings.length&&<p>Brak dopasowanych wzorców ryzyka. To nie jest potwierdzenie bezpieczeństwa projektu.</p>}{finding&&<article className="finding-detail" data-testid="finding-detail"><button onClick={()=>onSelect(null)}>Wyczyść podświetlenie</button><h3>{finding.rule_id} · {finding.title}</h3>{draftLabel(finding)}<p>{finding.why}</p><p><strong>Granice:</strong> {finding.limitations}</p><p><strong>OWASP:</strong> {[...finding.owasp.agentic,...finding.owasp.llm].join(', ')}</p><p className="evidence"><strong>Węzły:</strong> {finding.path.nodes.map(label).join(', ')}<br/><strong>Relacje:</strong> {finding.path.edges.join(', ')||'Warunek lokalny'}</p>{finding.mitigation_options.some(o=>o.requires_all.some(r=>catalog.controls[r.control].enforcement_level==='infrastructure'))&&<button onClick={onExportFixes}>Eksportuj poprawki</button>}<h3>Możliwe zabezpieczenia</h3><p className="muted">Opcje są alternatywami. W obrębie opcji wymagane są wszystkie kontrolki.</p>{finding.mitigation_options.map((option,i)=><div className="mitigation-option" key={i}><strong>Opcja {i+1}: {option.effect==='block'?'neutralizacja':'obniżenie ryzyka'}</strong>{option.requires_all.map(r=><div key={r.control+r.target}><p>{r.present?'✓':'○'} {catalog.controls[r.control].title} → {label(r.target)}</p><p className="muted">{catalog.controls[r.control].tradeoffs}</p>{draftLabel(catalog.controls[r.control])}<button onClick={()=>onExplain(catalog.controls[r.control])}>Dlaczego</button></div>)}<button disabled={option.requires_all.every(r=>r.present)} onClick={()=>onApply(option)}>Zastosuj opcję {i+1}</button></div>)}<h3>Źródła</h3>{finding.sources.filter(url=>/^https?:\/\//.test(url)).map(url=><a className="risk-source" key={url} href={url} target="_blank" rel="noreferrer">{new URL(url).hostname}</a>)}</article>}<div className="finding-list">{report.findings.map(f=><button className={`finding-card ${f.status}`} key={f.id} aria-pressed={f.id===activeId} data-testid={`finding-${f.rule_id}`} onClick={()=>onSelect(f)}><strong>{f.rule_id} · {f.title}</strong><span>{stateNames[f.status]} · {severityNames[f.severity]}</span>{draftLabel(f)}</button>)}</div></>}
  </section>;
}
