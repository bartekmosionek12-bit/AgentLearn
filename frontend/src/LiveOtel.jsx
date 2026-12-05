import React,{useEffect,useRef,useState} from 'react';
export function LiveOtel({project,onReport}) {
  const [session,setSession]=useState(null),[error,setError]=useState('');
  const callback=useRef(onReport);callback.current=onReport;
  const key=JSON.stringify({...project,layout:{},edges:project.edges.map(e=>({...e,observed:null}))});
  useEffect(()=>{if(!session)return;if(session.key!==key){setSession(null);return;}let active=true,sequence=0;const timer=setInterval(async()=>{try{const r=await fetch('/otel/live');if(!r.ok)throw new Error('Odbiornik niedostępny');const data=await r.json();if(!active)return;if(!data.active){setSession(null);return;}if(data.report&&data.sequence!==sequence){sequence=data.sequence;callback.current(data.report);}}catch(e){if(active)setError(e.message);}},2000);return()=>{active=false;clearInterval(timer);fetch('/otel/live/stop',{method:'POST'}).catch(()=>{});};},[session,key]);
  const start=async()=>{setError('');try{const r=await fetch('/otel/live/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(project)});if(!r.ok)throw new Error('Nie można uruchomić sesji');setSession({...await r.json(),key});}catch(e){setError(e.message);}};
  const stop=async()=>{try{const r=await fetch('/otel/live/stop',{method:'POST'});if(!r.ok)throw new Error('Nie można zatrzymać odbiornika');setSession(null);}catch(e){setError(e.message);}};
  return <details><summary>Lokalny odbiornik OTLP JSON</summary><p>Sesja 15 minut. Tylko ostatnia paczka, bez treści atrybutów i zdarzeń. Nie łączy rodziców między paczkami. Serwer uruchamiaj na 127.0.0.1, z jednym workerem.</p>{session?<><button onClick={stop}>Zatrzymaj odbiornik</button><p>POST {location.origin}/v1/traces · Content-Type: application/json</p><label>Token nagłówka X-AgentLearn-Token<input readOnly value={session.token}/></label></>:<button onClick={start}>Uruchom odbiornik</button>}{error&&<p role="alert">{error}</p>}</details>;
}
