import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ReactFlow, ReactFlowProvider, Background, Controls, MiniMap, Handle, Position, MarkerType, useReactFlow } from '@xyflow/react';
import { Shield, Blocks, Server, Bot, Network, Wrench, Database, KeyRound, Fingerprint, Globe, UserRound, Plus, Save, FolderOpen, Upload, Download, X, HelpCircle, Check, Link2, Trash2, LayoutGrid, ChevronRight, MousePointer2, PanelRight, Undo2 } from 'lucide-react';
import '@xyflow/react/dist/style.css';
import './style.css';
import {useAnalysis, AnalysisPanel} from './Analysis';
import {LessonLibrary, LessonPanel} from './Lessons';
import {Pipeline} from './Pipeline';
import {LocalModelInfo} from './LocalModel';
import {Cai} from './Cai';
import {TerraformFixes} from './TerraformFixes';
import {TerraformImport, ImportReport} from './Terraform';

const icons = {compute_unit:Server, network_zone:Network, agent:Bot, mcp_server:Blocks, tool:Wrench, data_store:Database, secret:KeyRound, identity:Fingerprint,identity_provider:Fingerprint, external_service:Globe, human:UserRound};
const colors = {agent:'#6760cf',compute_unit:'#447eb1',network_zone:'#548388',mcp_server:'#ba8050',tool:'#9b7b49',data_store:'#318e7e',secret:'#bd6577',identity:'#587e65',identity_provider:'#698457',external_service:'#657795',human:'#8870a6'};
const labels = {principal:'Podmiot IAM',roles:'Role IAM',broad_roles:'Szeroka rola IAM',kind:'Rodzaj',zone:'Strefa sieci',isolation:'Izolacja',admin_access:'Dostęp administracyjny',role:'Rola',autonomy:'Autonomia',identity:'Tożsamość',memory:'Pamięć',model:'Model',authentication:'Uwierzytelnienie',origin:'Pochodzenie',version:'Przypięta wersja',signed_manifest:'Podpisany manifest',server:'Serwer MCP',risk_class:'Klasa narzędzia',data_scope:'Zakres danych',sensitivity:'Wrażliwość',storage:'Przechowywanie',lifetime:'Czas życia',demo_value:'Sekret demonstracyjny',provider:'Dostawca',identities:'Wydawane tożsamości',address:'Adres usługi',classification:'Klasyfikacja',default_traffic:'Domyślny ruch',trust:'Zaufanie do wejścia',input_kind:'Rodzaj wejścia'};
const uid = prefix => `${prefix}-${crypto.randomUUID().slice(0,8)}`;
const clone = value => structuredClone(value);
const draftLabel = item => item?.review_status === 'ai_draft' ? <span className="draft">szkic - do weryfikacji</span> : <span className="reviewed">zweryfikowane</span>;
async function api(path, options={}) {
  const response = await fetch(path, options);
  const value = await response.json();
  if (!response.ok) {
    const detail = value.detail;
    throw new Error(Array.isArray(detail) ? detail.map(e => `${e.path || 'Graf'}: ${e.message}`).join('\n') : String(detail || 'Nie udało się wykonać operacji.'));
  }
  return value;
}
function Modal({title, children, onClose}) {
  const ref=useRef(null);
  useEffect(()=>{const el=ref.current; el.showModal(); return ()=>el.close();},[]);
  return <dialog ref={ref} className="modal" onCancel={e=>{e.preventDefault();onClose();}} aria-label={title}>
    <div className="modal-head"><h2>{title}</h2><button onClick={onClose} aria-label="Zamknij okno"><X size={20}/></button></div>{children}
  </dialog>;
}
function Education({item}) {
  if(!item) return null;
  return <div className="education">{draftLabel(item)}<p>{item.description}</p>{item.interrupts && <><h3>Co chroni</h3><p>{item.interrupts}</p></>}<h3>Koszt i kompromisy</h3><p>{item.tradeoffs}</p><h3>Źródła</h3>{item.sources.map(url=>/^https?:\/\//.test(url) && <a key={url} href={url} target="_blank" rel="noreferrer">{new URL(url).hostname} <ChevronRight size={14}/></a>)}</div>;
}
function InfraNode({data, selected}) {
  const Icon=icons[data.node.type] || Blocks;
  return <div className={`infra-node ${selected?'selected':''} ${data.highlight?'risk-highlight':''}`} style={{'--node-color':colors[data.node.type]}} data-testid={`node-${data.node.id}`}>
    <Handle type="target" position={Position.Left} aria-label="Wejście połączenia"/>
    <div className="node-top"><span className="node-icon"><Icon size={18}/></span><span className="node-kind">{data.title}</span>{data.count>0 && <span className="control-count"><Shield size={11}/>{data.count}</span>}</div>
    <strong>{data.node.label}</strong><small>{data.node.id}</small>
    <Handle type="source" position={Position.Right} aria-label="Wyjście połączenia"/>
  </div>;
}
const nodeTypes={infra:InfraNode};
function defaultLayout(nodes) {return Object.fromEntries(nodes.map((n,i)=>[n.id,{x:(i%4)*250,y:Math.floor(i/4)*150}]));}

function Field({name, definition, value, onChange, nodes, schema}) {
  const def = definition.$ref ? schema.$defs[definition.$ref.split('/').pop()] : definition;
  const nullable = def.anyOf?.some(x=>x.type==='null');
  const d = def.anyOf?.find(x=>x.type!=='null') || def;
  const refs = name==='zone' ? 'network_zone' : name==='server' ? 'mcp_server' : null;
  const title=labels[name] || name;
  if(d.type==='boolean') return <label className="checkbox"><input type="checkbox" checked={!!value} onChange={e=>onChange(e.target.checked)}/>{title}</label>;
  return <label className="field"><span>{title}</span>{refs ? <select aria-label={title} value={value||''} onChange={e=>onChange(e.target.value)}><option value="">Wybierz element…</option>{nodes.filter(n=>n.type===refs).map(n=><option key={n.id} value={n.id}>{n.label} · {n.id}</option>)}</select>
    : d.enum ? <select aria-label={title} value={value??''} onChange={e=>onChange(e.target.value)}>{nullable && <option value="">Brak</option>}{d.enum.map(v=><option key={v} value={v}>{v}</option>)}</select>
    : d.type==='array' ? <input value={(value||[]).join(',')} placeholder="Wartości rozdzielone przecinkami" onChange={e=>onChange(e.target.value.split(','))} onBlur={e=>onChange(e.target.value.split(',').map(v=>v.trim()).filter(Boolean))}/>
    : <input value={value??''} placeholder={nullable?'Brak (nieustawione)':''} onChange={e=>onChange(nullable && !e.target.value ? null : e.target.value)}/>}</label>;
}

function App() {
  const [catalog,setCatalog]=useState(null),[schema,setSchema]=useState(null),[project,setProject]=useState(null);
  const [selected,setSelected]=useState(null),[dirty,setDirty]=useState(false),[message,setMessage]=useState(''),[error,setError]=useState('');
  const [modal,setModal]=useState(null),[library,setLibrary]=useState([]),[busy,setBusy]=useState(false),[search,setSearch]=useState('');
  const [edgeType,setEdgeType]=useState('calls'),[from,setFrom]=useState(''),[to,setTo]=useState('');
  const [history,setHistory]=useState([]);
  const [lesson,setLesson]=useState(null),[lessonList,setLessonList]=useState([]),[grade,setGrade]=useState(null);
  const modelKey=p=>JSON.stringify({...p,layout:{}});
  const [panel,setPanel]=useState('properties'),[activeRisk,setActiveRisk]=useState(null);
  const analysis=useAnalysis(project);
  const [packHighlight,setPackHighlight]=useState(null);
  const highlighted=(packHighlight?.key===modelKey(project)?packHighlight.path:null)||analysis.report?.findings.find(f=>f.id===activeRisk)?.path;
  const highlightPack=path=>{setActiveRisk(null);setPackHighlight(path?{key:modelKey(project),path}:null);if(path?.nodes.length)flow.fitView({nodes:path.nodes.map(id=>({id})),padding:0.3,maxZoom:1});};
  const selectElement=value=>{setSelected(value);setPanel('properties');};

  const revision=useRef(0), fileRef=useRef(null), canvasRef=useRef(null), flow=useReactFlow();
  useEffect(()=>{Promise.all([api('/catalog'),api('/schema'),api('/templates/blank')]).then(([c,s,p])=>{setCatalog(c);setSchema(s);setProject(p);}).catch(e=>setError(e.message));},[]);
  useEffect(()=>{const handler=e=>{if(dirty){e.preventDefault();e.returnValue='';}};window.addEventListener('beforeunload',handler);return()=>window.removeEventListener('beforeunload',handler);},[dirty]);
  const mutate = useCallback(fn=>{
    revision.current++;
    setProject(previous=>{setHistory(h=>[...h.slice(-24),clone(previous)]);return fn(clone(previous));});
    setDirty(true);setMessage('');setError('');
  },[]);
  const setLoaded = p=>{setLesson(null);setGrade(null);revision.current++;setProject({...p,layout:{...defaultLayout(p.nodes),...p.layout}});setDirty(false);setSelected(null);setHistory([]);setError('');setMessage('Projekt wczytany');setTimeout(()=>flow.fitView({padding:0.18}),80);};
  const discard = ()=> !dirty || window.confirm('Masz niezapisane zmiany. Zastąpić bieżący projekt?');
  const run = async fn=>{setBusy(true);setError('');try{await fn();}catch(e){setError(e.message);}finally{setBusy(false);}};
  const startLesson=(id,resume)=>{const current=resume==='current';if(!current&&!discard())return;run(async()=>{const data=await api('/lessons/'+id);const p=current?project:resume&&data.progress?data.progress.project:data.lesson.project;if(current)setGrade(null);else setLoaded(p);setLesson(data.lesson);if(resume===true&&data.progress)setGrade({key:modelKey(p),result:data.progress.result});setPanel('lesson');setModal(null);setMessage(current?'Bieżący projekt przypisano do lekcji':resume?'Wznowiono ostatnio ocenioną próbę':'Rozpoczęto lekcję');});};
  const gradeLesson=()=>run(async()=>{const snapshot=clone(project),version=revision.current;const result=await api('/lessons/'+lesson.id+'/evaluate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(snapshot)});if(version===revision.current){setGrade({key:modelKey(snapshot),result});setMessage('Oceniono rozwiązanie i zapisano postęp');}else setMessage('Zapisano ocenę poprzedniej wersji. Oceń aktualny projekt ponownie.');});
  const loadTemplate = name=>{if(discard())run(async()=>{setLoaded(await api('/templates/'+name));setModal(null);});};
  const save = ()=>run(async()=>{
    const snapshot=clone(project),version=revision.current;
    if((await api('/projects')).some(p=>p.id===snapshot.id) && !window.confirm(`Zastąpić zapisany projekt „${snapshot.id}”?`))return;
    await api('/projects/'+encodeURIComponent(snapshot.id),{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(snapshot)});
    if(version===revision.current){setDirty(false);setMessage('Zapisano projekt w lokalnej bazie');}else setMessage('Zapisano poprzednią wersję. Najnowsze zmiany nadal wymagają zapisu.');
    setLibrary(await api('/projects'));
  });
  const validate = ()=>run(async()=>{await api('/validate',{method:'POST',body:JSON.stringify(project)});setMessage('Graf poprawny — można zapisać projekt');});
  const addNode=(type,position)=>{
    const item=catalog.node_types[type], id=uid(type),attributes=clone(item.defaults);
    if(type==='compute_unit')attributes.zone=project.nodes.find(n=>n.type==='network_zone')?.id||'';
    if(type==='tool')attributes.server=project.nodes.find(n=>n.type==='mcp_server')?.id||'';
    const bounds=canvasRef.current.getBoundingClientRect(), cols=Math.max(1,Math.floor((bounds.width-50)/220));
    const insertion=position||flow.screenToFlowPosition({x:bounds.left+30+(project.nodes.length%cols)*220,y:bounds.top+40+Math.floor(project.nodes.length/cols)*140});
    mutate(p=>{p.nodes.push({id,type,label:item.title,attributes});p.layout[id]=insertion;return p;});selectElement({kind:'node',id});
  };
  const canConnect=(source,target,type)=>{
    const a=project.nodes.find(n=>n.id===source),b=project.nodes.find(n=>n.id===target),r=catalog.edge_types[type];
    return a&&b&&a.id!==b.id&&r&&(r.source_types.includes('*')||r.source_types.includes(a.type))&&(r.target_types.includes('*')||r.target_types.includes(b.type));
  };
  const connect=(source,target,type)=>{
    if(!canConnect(source,target,type)){setError('Ta relacja nie pasuje do wybranych typów węzłów. Zmień rodzaj połączenia lub jego końce.');return;}
    if(project.edges.some(e=>e.source===source&&e.target===target&&e.type===type)){setError('Takie połączenie już istnieje.');return;}
    if(type==='runs_on'&&project.edges.some(e=>e.source===source&&e.type===type)){setError('Element ma już host. Zmień go w panelu atrybutów.');return;}
    const id=uid('edge');mutate(p=>{p.edges.push({id,type,source,target,...type==='receives_input_from'?{trust:'untrusted',input_kind:'document'}:{}});return p;});selectElement({kind:'edge',id});
  };
  const remove=()=>{if(!selected)return;mutate(p=>{
    const dead=new Set([selected.id]);
    if(selected.kind==='node'){
      p.nodes=p.nodes.filter(n=>n.id!==selected.id);delete p.layout[selected.id];
      p.edges.filter(e=>e.source===selected.id||e.target===selected.id).forEach(e=>dead.add(e.id));
      p.nodes.forEach(n=>{if(n.attributes.zone===selected.id)n.attributes.zone='';if(n.attributes.server===selected.id)n.attributes.server='';if(n.attributes.admin_access)n.attributes.admin_access=n.attributes.admin_access.filter(id=>id!==selected.id);});
    }
    p.edges=p.edges.filter(e=>!dead.has(e.id));p.controls=p.controls.filter(c=>!dead.has(c.target));return p;
  });setSelected(null);};
  const node=project?.nodes.find(n=>selected?.kind==='node'&&n.id===selected.id);
  const edge=project?.edges.find(e=>selected?.kind==='edge'&&e.id===selected.id);
  const target=node||edge;
  const item=node?catalog?.node_types[node.type]:edge?catalog?.edge_types[edge.type]:null;
  const nodeDefinition=node&&schema ? Object.values(schema.$defs).find(d=>d.properties?.type?.const===node.type) : null;
  const attrDefinition=nodeDefinition?schema.$defs[nodeDefinition.properties.attributes.$ref.split('/').pop()]:null;
  const nodes=useMemo(()=>project?.nodes.map(n=>({id:n.id,type:'infra',position:project.layout?.[n.id]||{x:0,y:0},selected:selected?.kind==='node'&&selected.id===n.id,data:{node:n,highlight:highlighted?.nodes.includes(n.id),title:catalog?.node_types[n.type].title,count:project.controls.filter(c=>c.target===n.id&&c.enabled).length}}))||[],[project,selected,catalog,highlighted]);
  const edges=useMemo(()=>project?.edges.map(e=>({id:e.id,className:highlighted?.edges.includes(e.id)?'risk-edge':'',source:e.source,target:e.target,type:'smoothstep',label:catalog?.edge_types[e.type].title+(e.observed?` · OTel ×${e.observed.count}`:''),selected:selected?.kind==='edge'&&selected.id===e.id,markerEnd:{type:MarkerType.ArrowClosed,color:'#7e8fa2'},style:{stroke:highlighted?.edges.includes(e.id)?'#c74f32':project.controls.some(c=>c.target===e.id&&c.enabled)?'#358a76':'#8b9aab',strokeWidth:highlighted?.edges.includes(e.id)?4:1.5},labelStyle:{fontSize:11,fill:'#4a5a6c'},labelBgStyle:{fill:'#f6f8fb'},labelBgPadding:[5,3]}))||[],[project,selected,catalog,highlighted]);
  const updateAttr=(key,value)=>mutate(p=>{p.nodes.find(n=>n.id===node.id).attributes[key]=value;return p;});
  const updateEdge=(key,value)=>{
    if(key==='type'&&!canConnect(edge.source,edge.target,value)){setError('Wybrany typ relacji nie pasuje do końców połączenia.');return;}
    mutate(p=>{const e=p.edges.find(x=>x.id===edge.id);e[key]=value;if(key==='type'){if(value==='receives_input_from'){e.trust='untrusted';e.input_kind='document';}else{delete e.trust;delete e.input_kind;}}return p;});
  };
  const toggleControl=id=>mutate(p=>{const c=p.controls.find(c=>c.id===id);c.enabled=!c.enabled;return p;});
  const applyOption=option=>mutate(p=>{for(const r of option.requires_all){const existing=p.controls.find(c=>c.control===r.control&&c.target===r.target);if(existing)existing.enabled=true;else p.controls.push({id:uid('control'),control:r.control,target:r.target,enabled:true});}return p;});
  const selectRisk=f=>{setPackHighlight(null);setActiveRisk(f?.id||null);if(f)flow.fitView({nodes:f.path.nodes.map(id=>({id})),padding:0.3,maxZoom:1});};
  const attach=id=>mutate(p=>{p.controls.push({id:uid('control'),control:id,target:target.id,enabled:true});return p;});
  const importFile=async event=>{const file=event.target.files[0];event.target.value='';if(!file||!discard())return;run(async()=>{if(file.size>1048576)throw new Error('Plik przekracza 1 MiB.');const p=await api('/validate',{method:'POST',body:await file.text()});setLoaded(p);setDirty(true);setMessage('Zaimportowano plik — zapisz projekt w bazie');});};
  const exportLive=()=>run(async()=>{const response=await fetch('/live/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(modal.project)});if(!response.ok){const error=await response.json();throw new Error(String(error.detail));}const url=URL.createObjectURL(await response.blob());const a=document.createElement('a');a.href=url;a.download=modal.project.id+'-live.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);setMessage('Pobrano laboratorium Compose — instrukcja uruchomienia znajduje się w archiwum');});
  const exportFile=()=>run(async()=>{const p=await api('/validate',{method:'POST',body:JSON.stringify(project)});const url=URL.createObjectURL(new Blob([JSON.stringify(p,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=p.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);setMessage('Wyeksportowano plik JSON');});
  if(!project||!catalog||!schema)return <div className="loading"><Shield size={40}/><h1>Agent Defense Range</h1><p>{error||'Ładowanie lokalnego katalogu…'}</p>{error&&<button onClick={()=>location.reload()}>Spróbuj ponownie</button>}</div>;
  return <div className="app-shell">
    <aside className="rail"><div className="brand-mark"><Shield size={25}/></div><button className="active" aria-label="Edytor infrastruktury"><Blocks/></button><button onClick={()=>setModal({kind:'about'})} aria-label="Jak pracować w edytorze"><HelpCircle/></button><span className="rail-bottom">ADR</span></aside>
    <div className="workspace">
      <header className="app-header"><div><div className="eyebrow">AGENT DEFENSE RANGE <span>LOKALNE LABORATORIUM</span></div><h1>Edytor infrastruktury <span className="stage">Etap 10</span></h1></div><div className="header-right"><button onClick={()=>setModal({kind:'pipeline'})}>Potok CI</button><button disabled={busy} onClick={()=>run(async()=>{setLessonList(await api('/lessons'));setModal({kind:'lessons'});})}>Lekcje</button><span className="local"><span/>127.0.0.1</span><button onClick={()=>setModal({kind:'about'})}><HelpCircle size={17}/>Pomoc</button></div></header>
      <div className="project-bar"><div className="project-title"><span className="project-symbol"><FolderOpen size={20}/></span><div><strong>{project.name}</strong>{project.import_metadata&&<button className="import-badge" aria-label={`Źródło: ${project.import_metadata.source==='cai'?'stan CAI':(project.import_metadata.kind==='plan'?'plan':'stan')+' Terraform'}`} onClick={()=>setModal({kind:'import-report'})}>Źródło: {project.import_metadata.source==='cai'?'stan CAI':(project.import_metadata.kind==='plan'?'plan':'stan')+' Terraform'} · ostrzeżenia: {project.import_metadata.warnings.length}</button>}<small>{dirty?'Niezapisane zmiany':'Projekt lokalny'} · {project.id}</small></div></div><div className="actions"><button disabled={busy} onClick={()=>run(async()=>{const snapshot=clone(project);const manifest=await api('/live/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(snapshot)});setModal({kind:'live',manifest,project:snapshot});})}>Tryb na żywo</button><button disabled={busy} onClick={()=>loadTemplate('blank')}><Plus size={16}/>Nowy</button><button disabled={busy} onClick={()=>run(async()=>{setLibrary(await api('/projects'));setModal({kind:'library'});})}><FolderOpen size={16}/>Otwórz</button><button disabled={busy} onClick={()=>setModal({kind:'terraform'})}>Terraform</button><button disabled={busy} onClick={()=>setModal({kind:'cai'})}>CAI / dryf</button><button disabled={busy} onClick={()=>fileRef.current.click()} title="Importuj JSON lub YAML" aria-label="Importuj projekt"><Upload size={17}/></button><button disabled={busy} onClick={exportFile} title="Eksportuj JSON" aria-label="Eksportuj projekt"><Download size={17}/></button><button disabled={busy} className="primary" onClick={save}><Save size={16}/>{busy?'Pracuję…':'Zapisz projekt'}</button></div><input hidden ref={fileRef} type="file" accept=".json,.yaml,.yml" onChange={importFile} data-testid="import-file"/></div>
      <div className="editor-grid">
        <aside className="palette"><div className="section-heading"><h2>Elementy</h2><span>{Object.keys(catalog.node_types).length}</span></div><p className="muted">Przeciągnij na planszę lub kliknij, aby dodać.</p><input className="search" aria-label="Szukaj elementów" placeholder="Szukaj elementu…" value={search} onChange={e=>setSearch(e.target.value)}/><div className="palette-items">{Object.values(catalog.node_types).filter(n=>(n.title+' '+n.id).toLowerCase().includes(search.toLowerCase())).map(n=>{const Icon=icons[n.id];return <button key={n.id} className="palette-item" draggable onDragStart={e=>{e.dataTransfer.setData('application/adr-node',n.id);e.dataTransfer.effectAllowed='copy';}} onClick={()=>addNode(n.id)} aria-label={`Dodaj: ${n.title}`}><span style={{color:colors[n.id],background:colors[n.id]+'13'}}><Icon size={19}/></span><div><strong>{n.title}</strong><small>{n.id}</small></div><Plus size={14}/></button>;})}</div><div className="template-card"><span className="template-icon"><Bot size={23}/></span><h3>Zacznij od scenariusza</h3><p>Obsługa klienta: agent, CRM, płatności i poczta.</p><button disabled={busy} onClick={()=>loadTemplate('customer-service')}>Wczytaj customer-service</button><small>Treść: szkic - do weryfikacji</small></div></aside>
        <main className="canvas-area"><div className="canvas-toolbar"><div className="canvas-label"><span/>Plansza projektu</div><div><button onClick={()=>{if(history.length){const last=history.at(-1);setHistory(h=>h.slice(0,-1));setProject(last);revision.current++;setDirty(true);setSelected(null);setError('');setMessage('Cofnięto zmianę');}}} disabled={!history.length} title="Cofnij ostatnią zmianę" aria-label="Cofnij"><Undo2 size={17}/></button><button onClick={()=>{mutate(p=>{p.layout=defaultLayout(p.nodes);return p;});setTimeout(()=>flow.fitView({padding:0.18}),80);}} title="Rozmieść węzły" aria-label="Rozmieść węzły"><LayoutGrid size={17}/></button><button onClick={validate} disabled={busy}><Check size={16}/>Sprawdź graf</button></div></div>
          <div className="flow" ref={canvasRef} data-testid="canvas" onDragOver={e=>{e.preventDefault();e.dataTransfer.dropEffect='copy';}} onDrop={e=>{e.preventDefault();const type=e.dataTransfer.getData('application/adr-node');if(catalog.node_types[type])addNode(type,flow.screenToFlowPosition({x:e.clientX,y:e.clientY}));}}>
            <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} onNodeClick={(_,n)=>selectElement({kind:'node',id:n.id})} onEdgeClick={(_,e)=>selectElement({kind:'edge',id:e.id})} onPaneClick={()=>selectElement(null)} onNodesChange={changes=>{
              const positions=changes.filter(c=>c.type==='position'&&c.position);
              if(positions.length){setProject(p=>({...p,layout:{...p.layout,...Object.fromEntries(positions.map(c=>[c.id,c.position]))}}));setDirty(true);revision.current++;}
            }} onNodeDragStart={()=>setHistory(h=>[...h.slice(-24),clone(project)])} onConnect={c=>connect(c.source,c.target,edgeType)} deleteKeyCode={null} minZoom={0.25} maxZoom={1.7} proOptions={{hideAttribution:false}}>
              <Background color="#d3dce5" gap={22} size={1.2}/><Controls showInteractive={false}/><MiniMap nodeColor={n=>colors[n.data.node.type]} maskColor="rgba(239,243,248,.65)" pannable zoomable/>
            </ReactFlow>
            {!project.nodes.length&&<div className="empty-canvas"><div><Network size={40}/></div><h2>Zaprojektuj granice zaufania</h2><p>Dodaj strefę sieci i jednostkę obliczeniową.<br/>Następnie umieść agenta i połącz jego narzędzia.</p><button onClick={()=>loadTemplate('customer-service')}>Otwórz przykładową infrastrukturę</button><small>Możesz też zacząć od pustej planszy.</small></div>}
          </div>
          <div className="connection-bar"><Link2 size={17}/><label>Relacja<select aria-label="Typ nowego połączenia" value={edgeType} onChange={e=>setEdgeType(e.target.value)}>{Object.values(catalog.edge_types).map(e=><option key={e.id} value={e.id}>{e.title}</option>)}</select></label><button onClick={()=>setModal({kind:'connect'})}>Połącz węzły</button><button className="icon-button" aria-label="Wyjaśnij typ połączenia" onClick={()=>setModal({kind:'education',item:catalog.edge_types[edgeType]})}><HelpCircle size={17}/></button></div>
          <div className="canvas-footer"><span><MousePointer2 size={13}/>Przesuwaj węzły · łącz uchwyty po bokach</span><span>{project.nodes.length} węzłów / {project.edges.length} połączeń</span></div>
        </main>
        <aside className="inspector"><div className="inspector-tabs">{lesson&&<button aria-pressed={panel==='lesson'} onClick={()=>setPanel('lesson')}>Lekcja</button>}<button aria-pressed={panel==='properties'} onClick={()=>setPanel('properties')}>Właściwości</button><button aria-pressed={panel==='analysis'} onClick={()=>setPanel('analysis')}>Ryzyka {analysis.report ? `(${analysis.report.findings.filter(f=>f.status!=='mitigated').length})` : analysis.pending?'…':'!'}</button></div>{panel==='lesson'&&lesson?<LessonPanel lesson={lesson} result={grade?.key===modelKey(project)?grade.result:null} changed={!!grade&&grade.key!==modelKey(project)} busy={busy} onGrade={gradeLesson} onRisks={()=>setPanel('analysis')} onExit={()=>{setLesson(null);setGrade(null);setPanel('properties');}}/>:panel==='analysis'?<AnalysisPanel onHighlight={highlightPack} onObserve={observed=>mutate(p=>({...p,edges:p.edges.map(e=>({...e,observed:observed[e.id]||null}))}))} onExportFixes={()=>setModal({kind:'terraform-fixes',project:clone(project)})} analysis={analysis} catalog={catalog} project={project} activeId={activeRisk} onSelect={selectRisk} onApply={applyOption} onToggle={toggleControl} onExplain={item=>setModal({kind:'education',item})} draftLabel={draftLabel}/>:<><div className="section-heading"><h2>{target?'Właściwości':'Projekt'}</h2><PanelRight size={17}/></div>{!target?<><div className="project-intro"><Shield size={27}/><h3>Twoja architektura, jawne zasady.</h3><p>Wybierz element lub połączenie na planszy, aby edytować atrybuty i przypiąć zabezpieczenia.</p></div><label className="field"><span>Nazwa projektu</span><input value={project.name} onChange={e=>mutate(p=>({...p,name:e.target.value}))}/></label><label className="field"><span>Identyfikator projektu</span><input value={project.id} onChange={e=>mutate(p=>({...p,id:e.target.value}))}/></label><div className="project-stats"><div><strong>{project.nodes.length}</strong><span>elementów</span></div><div><strong>{project.controls.length}</strong><span>kontrolek</span></div></div><div className="note"><Shield size={18}/><p>Kontrolki opisują zabezpieczenia w modelu. Nie uruchamiają rzeczywistych usług.</p></div><h3 className="list-heading">Elementy projektu</h3><div className="object-list">{project.nodes.map(n=><button key={n.id} onClick={()=>{setSelected({kind:'node',id:n.id});flow.fitView({nodes:[{id:n.id}],maxZoom:1,padding:0.8});}}><span style={{background:colors[n.type]}}/>{n.label}<ChevronRight size={13}/></button>)}</div></>:<>
          <div className="selected-heading"><span style={{background:colors[node?.type]||'#62798c'}}>{node?React.createElement(icons[node.type],{size:22}):<Link2 size={22}/>}</span><div><h3>{item.title}</h3><code>{target.id}</code></div></div>{draftLabel(item)}<button className="why-button" onClick={()=>setModal({kind:'education',item})}><HelpCircle size={15}/>Dlaczego ten element ma znaczenie?</button>
          {node?<><label className="field"><span>Nazwa elementu</span><input value={node.label} onChange={e=>mutate(p=>{p.nodes.find(n=>n.id===node.id).label=e.target.value;return p;})}/></label>{Object.entries(attrDefinition.properties).map(([key,def])=><Field key={node.id+key} name={key} definition={def} value={node.attributes[key]} onChange={v=>updateAttr(key,v)} nodes={project.nodes} schema={schema}/>)}{['agent','mcp_server'].includes(node.type)&&<label className="field"><span>Uruchomiony na</span><select aria-label="Uruchomiony na" value={project.edges.find(e=>e.type==='runs_on'&&e.source===node.id)?.target||''} onChange={e=>mutate(p=>{const old=p.edges.find(e=>e.source===node.id&&e.type==='runs_on');if(old){if(e.target.value)old.target=e.target.value;else{p.edges=p.edges.filter(x=>x.id!==old.id);p.controls=p.controls.filter(c=>c.target!==old.id);}}else if(e.target.value)p.edges.push({id:uid('host'),type:'runs_on',source:node.id,target:e.target.value});return p;})}><option value="">Wybierz host…</option>{project.nodes.filter(n=>n.type==='compute_unit').map(n=><option key={n.id} value={n.id}>{n.label} · {n.id}</option>)}</select></label>}</>:<><label className="field"><span>Typ relacji</span><select aria-label="Typ relacji" value={edge.type} onChange={e=>updateEdge('type',e.target.value)}>{Object.values(catalog.edge_types).filter(t=>canConnect(edge.source,edge.target,t.id)).map(t=><option key={t.id} value={t.id}>{t.title}</option>)}</select></label>{edge.iam_roles?.length>0&&<p>Role IAM: {edge.iam_roles.join(', ')}</p>}<p className="edge-endpoints">{project.nodes.find(n=>n.id===edge.source)?.label}<ChevronRight size={14}/>{project.nodes.find(n=>n.id===edge.target)?.label}</p>{edge.type==='receives_input_from'&&['trust','input_kind'].map(key=><Field key={key} name={key} definition={schema.$defs.Edge.properties[key]} value={edge[key]} onChange={v=>updateEdge(key,v)} nodes={project.nodes} schema={schema}/>)}</>}
          <div className="controls-heading"><h3><Shield size={16}/>Zabezpieczenia</h3><span>{project.controls.filter(c=>c.target===target.id).length}</span></div><div className="control-list">{Object.values(catalog.controls).filter(c=>c.targets.includes(target.type)).map(c=>{const attached=project.controls.find(x=>x.control===c.id&&x.target===target.id);return <div className={`control-card ${attached?'attached':''}`} key={c.id}><div><strong>{c.title}</strong>{draftLabel(c)}</div><div className="control-actions"><button className="text-button" onClick={()=>setModal({kind:'education',item:c})}><HelpCircle size={14}/>Dlaczego</button><button aria-label={`${attached?'Odepnij':'Przypnij'}: ${c.title}`} onClick={()=>attached?mutate(p=>{p.controls=p.controls.filter(x=>x.id!==attached.id);return p;}):attach(c.id)}>{attached?<><Check size={13}/>Przypięta</>:<><Plus size={13}/>Przypnij</>}</button></div>{attached&&<label className="checkbox"><input type="checkbox" checked={attached.enabled} onChange={()=>toggleControl(attached.id)}/>Włączona: {c.title}</label>}</div>;})}</div>
          <button className="danger remove-button" onClick={remove}><Trash2 size={15}/>Usuń {node?'element':'połączenie'}</button><small className="muted">Usunięcie elementu usuwa jego połączenia i przypięte kontrolki. Możesz cofnąć tę zmianę.</small>
        </>}</>}</aside>
      </div>
      <div className={`status-bar ${error?'error':''}`} role={error?'alert':'status'}><span>{error||message||'Gotowy do pracy. Zmiany zapisujesz lokalnie.'}</span>{(error||message)&&<button aria-label="Zamknij komunikat" onClick={()=>{setError('');setMessage('');}}><X size={15}/></button>}</div>
    </div>
    {modal?.kind==='live'&&<Modal title="Eksport laboratorium Compose" onClose={()=>setModal(null)}><div className="education"><span className="draft">szkic - do weryfikacji</span><p>{modal.manifest.profile.description}</p><p>Eksport dotyczy projektu <strong>{modal.project.name}</strong>. Pobierz ZIP, rozpakuj i uruchom polecenia z README. Podgląd wykonania: <a href="http://127.0.0.1:8010/" target="_blank" rel="noreferrer">lokalne laboratorium na porcie 8010</a>.</p><h3>Co zostanie wdrożone</h3><p>Keycloak, OPA, OpenBao, gateway, proxy i lokalne atrapy MCP oraz usług. Sieci wykonawcze są wewnętrzne; tylko gateway ma wejście z localhost. Żadne narzędzie nie wykonuje prawdziwego kodu, płatności ani poczty.</p><h3>Parametry profilu</h3><p>Próg kwoty: {modal.manifest.runtime.parameters.max_amount_minor/100} PLN. Limit: {modal.manifest.runtime.parameters.max_calls_per_minute} wywołań/minutę przy aktywnej kontrolce. To jawne parametry profilu eksportu.</p><LocalModelInfo model={modal.manifest.local_model}/><h3>Kontrolki modelu a wdrożenie</h3>{!modal.manifest.runtime.coverage.length&&<p>Brak kontrolek w modelu. Obowiązkowa baza laboratorium nadal wymusza tożsamość, krawędzie calls, izolację i dziennik dowodowy.</p>}{modal.manifest.runtime.coverage.map(c=><div className="control-card" key={c.id}><strong>{catalog.controls[c.control].title} → {c.target}</strong><p>{c.status==='implemented'?'Mechanizm wdrażany w tym profilu':c.status==='disabled'?'Wyłączona':'Nie jest egzekwowana'}: {c.detail}</p></div>)}<p>Profil nie odwzorowuje grafu VM i stref 1:1. Brak egzekwowania guardrails, pochodzenia pamięci, delegacji tokenów i gVisor/VM pozostaje jawny w manifeście. Kontrolki nie są automatycznie uznawane za skuteczne.</p><button className="primary" disabled={busy} onClick={exportLive}>Pobierz ZIP laboratorium</button><h3>Źródła</h3>{modal.manifest.profile.sources.map(url=><a key={url} href={url} target="_blank" rel="noreferrer">{new URL(url).hostname}</a>)}</div></Modal>}
    {modal?.kind==='cai'&&<Modal title="Kod, stan i zachowanie" onClose={()=>setModal(null)}><Cai project={project} onImport={p=>{if(discard()){setLoaded(p);setDirty(true);setModal(null);setPanel('analysis');}}}/></Modal>}
    {modal?.kind==='terraform-fixes'&&<Modal title="Eksport poprawek Terraform" onClose={()=>setModal(null)}><TerraformFixes project={modal.project}/></Modal>}
    {modal?.kind==='terraform'&&<Modal title="Import Terraforma" onClose={()=>setModal(null)}><TerraformImport onImport={p=>{if(discard()){setLoaded(p);setDirty(true);setPanel('analysis');setModal(null);setMessage('Zaimportowano Terraform — przejrzyj ostrzeżenia i zapisz graf');}}}/></Modal>}
    {modal?.kind==='import-report'&&<Modal title="Pochodzenie grafu" onClose={()=>setModal(null)}><ImportReport report={project.import_metadata}/></Modal>}
    {modal?.kind==='pipeline'&&<Modal title="Potok bezpieczeństwa" onClose={()=>setModal(null)}><Pipeline project={project}/></Modal>}
    {modal?.kind==='lessons'&&<Modal title="Ścieżka szkoleniowa" onClose={()=>setModal(null)}><LessonLibrary lessons={lessonList} onStart={startLesson} busy={busy}/></Modal>}
    {modal?.kind==='education'&&<Modal title={modal.item.title} onClose={()=>setModal(null)}><Education item={modal.item}/></Modal>}
    {modal?.kind==='about'&&<Modal title="Praca z edytorem" onClose={()=>setModal(null)}><div className="education"><p>Dodaj elementy z palety. Zaznacz węzeł, aby uzupełnić atrybuty; agent i MCP wymagają hosta. Połączenie utworzysz przeciągając prawy uchwyt do lewego lub używając formularza „Połącz węzły”.</p><p>Wybierz rodzaj relacji przed połączeniem. „Przyjmuje wejście od” prowadzi od agenta do źródła treści.</p><p>Przycisk „Sprawdź graf” weryfikuje strukturę. „Zapisz projekt” zapisuje projekt i układ planszy w SQLite. Edycja pozostaje w pamięci do zapisu; eksport tworzy przenośny JSON, import przyjmuje JSON i YAML.</p><p>Zakładka Ryzyka pokazuje analizę po każdej zmianie modelu. Kliknij wynik, aby podświetlić dowody i zastosować zabezpieczenia. „Co jeśli” włącza i wyłącza przypięte kontrolki. Macierz OWASP opisuje pokrycie znalezionych ryzyk, nie zgodność ani certyfikację.</p><p>Używaj wyłącznie danych demonstracyjnych. Kontrolki są deklaracją zabezpieczenia.</p></div></Modal>}
    {modal?.kind==='library'&&<Modal title="Otwórz projekt" onClose={()=>setModal(null)}><div className="library"><h3>Szablony</h3><button disabled={busy} onClick={()=>loadTemplate('live-demo')}><Blocks/><div><strong>Laboratorium wykonania</strong><small>Polityka, broker i kontrolki do porównania</small></div><ChevronRight/></button><button disabled={busy} onClick={()=>loadTemplate('customer-service')}><Bot/><div><strong>Customer service</strong><small>Infrastruktura bez kontrolek</small></div><ChevronRight/></button><button disabled={busy} onClick={()=>loadTemplate('customer-service-hardened')}><Shield/><div><strong>Customer service — zabezpieczenia</strong><small>Wariant z czterema kontrolkami</small></div><ChevronRight/></button><h3>Zapisane lokalnie</h3>{!library.length&&<p>Nie ma jeszcze zapisanych projektów.</p>}{library.map(p=><button disabled={busy} key={p.id} onClick={()=>{if(discard())run(async()=>{setLoaded(await api('/projects/'+encodeURIComponent(p.id)));setModal(null);});}} aria-label={`Otwórz zapisany: ${p.name}`}><FolderOpen/><div><strong>{p.name}</strong><small>{p.id}</small></div><ChevronRight/></button>)}</div></Modal>}
    {modal?.kind==='connect'&&<Modal title="Połącz węzły" onClose={()=>setModal(null)}><form className="connection-form" onSubmit={e=>{e.preventDefault();connect(from,to,edgeType);if(canConnect(from,to,edgeType))setModal(null);}}><label className="field"><span>Źródło połączenia</span><select aria-label="Źródło połączenia" required value={from} onChange={e=>setFrom(e.target.value)}><option value="">Wybierz…</option>{project.nodes.map(n=><option key={n.id} value={n.id}>{n.label} · {n.id}</option>)}</select></label><label className="field"><span>Cel połączenia</span><select aria-label="Cel połączenia" required value={to} onChange={e=>setTo(e.target.value)}><option value="">Wybierz…</option>{project.nodes.map(n=><option key={n.id} value={n.id}>{n.label} · {n.id}</option>)}</select></label><p>{catalog.edge_types[edgeType].title}</p><p className="muted">Typ relacji wybierasz w pasku pod planszą. Oba końce muszą pasować do tej relacji.</p><button type="submit" className="primary">Utwórz połączenie</button></form></Modal>}
  </div>;
}
createRoot(document.getElementById('root')).render(<ReactFlowProvider><App/></ReactFlowProvider>);
