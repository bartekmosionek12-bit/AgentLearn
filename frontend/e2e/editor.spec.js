import {test,expect} from '@playwright/test';
import path from 'node:path';
const screenshotDir=path.resolve('../reports/screenshots');
test.beforeEach(async({page})=>{
  page.on('dialog',d=>d.accept());
  await page.goto('/');
  await expect(page.getByRole('heading',{name:'Edytor infrastruktury'})).toBeVisible();
});
async function add(page,title,label){
  await page.getByRole('button',{name:`Dodaj: ${title}`,exact:true}).click();
  await page.getByLabel('Nazwa elementu',{exact:true}).fill(label);
}
async function connect(page,type,source,target){
  await page.getByLabel('Typ nowego połączenia').selectOption(type);
  await page.getByRole('button',{name:'Połącz węzły',exact:true}).click();
  await page.getByLabel('Źródło połączenia').selectOption({label:source});
  await page.getByLabel('Cel połączenia').selectOption({label:target});
  await page.getByRole('button',{name:'Utwórz połączenie',exact:true}).click();
}

test('build from zero, attach node and edge controls, save, reload and preserve layout',async({page,request})=>{
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const id='e2e-'+Date.now();
  await page.getByLabel('Identyfikator projektu',{exact:true}).fill(id);
  await page.getByLabel('Nazwa projektu',{exact:true}).fill('Laboratorium E2E');
  await add(page,'Strefa sieci','Strefa wewnętrzna');
  await add(page,'Jednostka obliczeniowa','Host aplikacji');
  await add(page,'Agent','Agent testowy');
  await page.getByRole('button',{name:'Sprawdź graf',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('needs exactly one runs_on');
  await page.getByLabel('Uruchomiony na',{exact:true}).selectOption({index:1});
  await page.getByRole('button',{name:'Przypnij: Audyt wywołań narzędzi',exact:true}).click();
  await expect(page.getByRole('button',{name:'Odepnij: Audyt wywołań narzędzi',exact:true})).toBeVisible();
  await add(page,'Serwer MCP','MCP aplikacji');
  await page.getByLabel('Uruchomiony na',{exact:true}).selectOption({index:1});
  await add(page,'Narzędzie','Odczyt CRM');
  const names=await page.locator('.infra-node').evaluateAll(els=>els.map(e=>({label:e.querySelector('strong').textContent,id:e.querySelector('small').textContent})));
  const label=name=>`${name} · ${names.find(n=>n.label===name).id}`;
  await connect(page,'calls',label('Agent testowy'),label('Odczyt CRM'));
  await page.getByRole('button',{name:'Przypnij: Minimalne scope i polityka argumentów',exact:true}).click();
  await page.getByRole('button',{name:'Rozmieść węzły',exact:true}).click();
  await page.getByRole('button',{name:'Sprawdź graf',exact:true}).click();
  await expect(page.getByRole('status')).toContainText('Graf poprawny');
  await page.getByRole('button',{name:'Zapisz projekt',exact:true}).click();
  await expect(page.getByRole('status')).toContainText('Zapisano projekt');
  const saved=await (await request.get('/projects/'+id)).json();
  expect(saved.nodes).toHaveLength(5);expect(saved.edges).toHaveLength(3);expect(saved.controls).toHaveLength(2);
  expect(Object.keys(saved.layout)).toHaveLength(5);
  await page.reload();
  await page.getByRole('button',{name:'Otwórz',exact:true}).click();
  await page.getByRole('button',{name:'Otwórz zapisany: Laboratorium E2E',exact:true}).last().click();
  await expect(page.locator('.infra-node')).toHaveCount(5);
  await page.getByRole('button',{name:'Zapisz projekt',exact:true}).click();
  await expect(page.getByRole('status')).toContainText('Zapisano projekt');
  const reloaded=await (await request.get('/projects/'+id)).json();
  expect(reloaded).toEqual(saved);
  await page.screenshot({path:path.join(screenshotDir,'stage-1-built-project.jpg'),type:'jpeg',quality:85});
  expect(errors).toEqual([]);
});

test('customer-service, explain control, attach, export and import JSON',async({page})=>{
  await page.getByRole('button',{name:'Wczytaj customer-service',exact:true}).click();
  await expect(page.locator('.infra-node')).toHaveCount(18);
  await page.getByTestId('node-support').click();
  const card=page.locator('.control-card').filter({hasText:'Zgoda człowieka związana z akcją'});
  await card.getByRole('button',{name:'Dlaczego',exact:true}).click();
  await expect(page.getByRole('dialog')).toContainText('Koszt i kompromisy');
  await expect(page.getByRole('dialog')).toContainText('szkic - do weryfikacji');
  await page.screenshot({path:path.join(screenshotDir,'stage-1-control-explanation.jpg'),type:'jpeg',quality:85});
  await page.getByRole('button',{name:'Zamknij okno',exact:true}).click();
  await card.getByRole('button',{name:'Przypnij: Zgoda człowieka związana z akcją',exact:true}).click();
  await expect(card.getByRole('button',{name:'Odepnij: Zgoda człowieka związana z akcją'})).toBeVisible();
  await page.screenshot({path:path.join(screenshotDir,'stage-1-customer-service.jpg'),type:'jpeg',quality:85});
  const downloadPromise=page.waitForEvent('download');
  await page.getByRole('button',{name:'Eksportuj projekt',exact:true}).click();
  const download=await downloadPromise;const downloaded=await download.path();
  await page.getByRole('button',{name:'Nowy',exact:true}).click();
  await expect(page.locator('.infra-node')).toHaveCount(0);
  await page.getByTestId('import-file').setInputFiles(downloaded);
  await expect(page.locator('.infra-node')).toHaveCount(18);
  await page.getByTestId('node-support').click();
  await expect(page.getByRole('button',{name:'Odepnij: Zgoda człowieka związana z akcją'})).toBeVisible();
});

test('drag a palette node and connect handles; reject invalid connection',async({page})=>{
  const canvas=await page.getByTestId('canvas').boundingBox();
  await page.getByRole('button',{name:'Dodaj: Agent',exact:true}).dragTo(page.getByTestId('canvas'),{targetPosition:{x:150,y:150}});
  await expect(page.locator('.infra-node')).toHaveCount(1);
  await page.getByLabel('Nazwa elementu',{exact:true}).fill('Agent uchwytów');
  await page.getByRole('button',{name:'Dodaj: Narzędzie',exact:true}).dragTo(page.getByTestId('canvas'),{targetPosition:{x:450,y:270}});
  await expect(page.locator('.infra-node')).toHaveCount(2);
  const handles=page.locator('.react-flow__handle');
  const source=page.locator('.react-flow__node').filter({hasText:'Agent uchwytów'}).locator('.react-flow__handle-right');
  const target=page.locator('.react-flow__node').filter({hasText:'Narzędzie'}).locator('.react-flow__handle-left');
  await source.dragTo(target);
  await expect(page.locator('.react-flow__edge')).toHaveCount(1);
  await page.getByLabel('Typ nowego połączenia').selectOption('runs_on');
  await source.dragTo(target);
  await expect(page.getByRole('alert')).toContainText('nie pasuje');
  await expect(page.locator('.react-flow__edge')).toHaveCount(1);
  expect(canvas.width).toBeGreaterThan(300);expect(await handles.count()).toBe(4);
});

test('YAML import, deletion cleans edges and controls, undo restores; malformed file rejected',async({page})=>{
  await page.getByTestId('import-file').setInputFiles(path.resolve('../templates/customer-service-hardened.yaml'));
  await expect(page.locator('.infra-node')).toHaveCount(18);
  await page.getByTestId('node-support').click();
  await page.getByRole('button',{name:'Usuń element',exact:true}).click();
  await expect(page.locator('.infra-node')).toHaveCount(17);
  await expect(page.locator('.react-flow__edge')).toHaveCount(6);
  await page.getByRole('button',{name:'Cofnij',exact:true}).click();
  await expect(page.locator('.infra-node')).toHaveCount(18);
  await expect(page.locator('.react-flow__edge')).toHaveCount(15);
  await page.getByTestId('import-file').setInputFiles({name:'broken.yaml',mimeType:'application/yaml',buffer:Buffer.from('nodes: [bad')});
  await expect(page.getByRole('alert')).toContainText('Invalid project');
  await expect(page.locator('.infra-node')).toHaveCount(18);
});

test('narrow viewport keeps actions accessible and no horizontal overflow',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('button',{name:'Wczytaj customer-service',exact:true}).click();
  await expect(page.locator('.infra-node')).toHaveCount(18);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:path.join(screenshotDir,'stage-1-mobile.jpg'),type:'jpeg',quality:85,fullPage:true});
});
