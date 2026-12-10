import {test,expect} from '@playwright/test';
import path from 'node:path';
import fs from 'node:fs/promises';
test('live receiver authenticates a real HTTP batch and displays it',async({page,request})=>{
  await page.goto('/');
  await page.getByTestId('import-file').setInputFiles(path.resolve('../tests/fixtures/otel/TEST_project.json'));
  await expect(page.locator('.project-title')).toContainText('TEST_otel multiagent');
  await page.getByRole('button',{name:/^Ryzyka/}).click();
  await page.getByRole('button',{name:'Ślady OTel',exact:true}).click();
  await page.getByText('Lokalny odbiornik OTLP JSON',{exact:true}).click();
  await page.getByRole('button',{name:'Uruchom odbiornik',exact:true}).click();
  const token=await page.getByLabel('Token nagłówka X-AgentLearn-Token').inputValue();
  const data=JSON.parse(await fs.readFile(path.resolve('../tests/fixtures/otel/TEST_poisoned_readme.json'),'utf8'));
  expect((await request.post('/v1/traces',{data})).status()).toBe(403);
  expect((await request.post('/v1/traces',{data,headers:{'X-AgentLearn-Token':token}})).status()).toBe(200);
  await expect(page.getByTestId('otel-panel')).toContainText('3 spanów');
  await expect(page.getByTestId('otel-current')).toBeVisible();
  await page.getByRole('button',{name:'Zatrzymaj odbiornik'}).click();
  expect((await request.get('/otel/live')).status()).toBe(403);
  expect((await request.get('/otel/live',{headers:{'X-AgentLearn-Token':token}})).status()).toBe(403);
});

test('network export downloads a dedicated proposal',async({page})=>{
  page.on('dialog',d=>d.accept());
  await page.goto('/');
  await page.getByRole('button',{name:'Terraform',exact:true}).click();
  await page.getByLabel('Plan lub stan JSON').setInputFiles(path.resolve('../tests/fixtures/terraform/TEST_gcp_plan.json'));
  await page.getByRole('button',{name:'Sprawdź import'}).click();
  await page.getByRole('button',{name:'Wczytaj graf do edytora'}).click();
  await page.getByTestId('finding-R12').click();
  await page.getByRole('button',{name:'Eksportuj poprawki',exact:true}).click();
  await page.getByLabel('Usługa sieci').selectOption({index:1});
  await page.getByRole('button',{name:'Przygotuj sieć'}).click();
  await expect(page.getByRole('dialog')).toContainText('INGRESS_TRAFFIC_INTERNAL_ONLY');
  const pending=page.waitForEvent('download');
  await page.getByRole('button',{name:'Pobierz security_network.tf'}).click();
  const file=await pending;
  expect(file.suggestedFilename()).toBe('security_network.tf');
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-11-network.jpg'),type:'jpeg'});
  expect(await fs.readFile(await file.path(),'utf8')).toContain('google_compute_firewall');
});


test('LLM pack has a separate versioned coverage matrix',async({page})=>{
  await page.goto('/');
  await page.getByTestId('import-file').setInputFiles(path.resolve('../tests/fixtures/otel/TEST_project.json'));
  await expect(page.locator('.project-title')).toContainText('TEST_otel multiagent');
  await page.getByRole('button',{name:/^Ryzyka/}).click();
  await page.getByRole('button',{name:'Packi',exact:true}).click();
  await page.getByRole('checkbox',{name:/OWASP LLM/}).check();
  await page.getByRole('button',{name:'Zastosuj packi'}).click();
  await page.getByLabel('Framework macierzy').selectOption('llm');
  const matrix=page.getByTestId('pack-matrix');
  await expect(matrix.locator('tbody tr')).toHaveCount(10);
  await expect(matrix).toContainText('LLM01');
  await expect(matrix).not.toContainText('ASI01');
  await matrix.scrollIntoViewIfNeeded();
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-13-llm.jpg'),type:'jpeg'});
});


async function startReceiver(page){
  await page.goto('/');
  await page.getByTestId('import-file').setInputFiles(path.resolve('../tests/fixtures/otel/TEST_project.json'));
  await expect(page.locator('.project-title')).toContainText('TEST_otel multiagent');
  await page.getByRole('button',{name:/^Ryzyka/}).click();
  await page.getByRole('button',{name:'Ślady OTel',exact:true}).click();
  await page.getByText('Lokalny odbiornik OTLP JSON',{exact:true}).click();
  await page.getByRole('button',{name:'Uruchom odbiornik',exact:true}).click();
  return await page.getByLabel('Token nagłówka X-AgentLearn-Token').inputValue();
}

test('old panel cleanup cannot stop a replacement session',async({page,context,request})=>{
  const old=await startReceiver(page);
  const replacement=await context.newPage();
  const current=await startReceiver(replacement);
  await expect(page.getByRole('button',{name:'Uruchom odbiornik',exact:true})).toBeVisible();
  expect((await request.get('/otel/live',{headers:{'X-AgentLearn-Token':old}})).status()).toBe(403);
  expect((await request.get('/otel/live',{headers:{'X-AgentLearn-Token':current}})).status()).toBe(200);
  await replacement.getByRole('button',{name:'Zatrzymaj odbiornik'}).click();
  await replacement.close();
});

test('changing project ends its receiver session',async({page,request})=>{
  page.on('dialog',d=>d.accept());
  const token=await startReceiver(page);
  const project=JSON.parse(await fs.readFile(path.resolve('../tests/fixtures/otel/TEST_project.json'),'utf8'));
  project.name='TEST_changed_session_project';
  await page.getByTestId('import-file').setInputFiles({name:'TEST_changed.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(project))});
  await expect(page.locator('.project-title')).toContainText('TEST_changed_session_project');
  await expect.poll(async()=>(await request.get('/otel/live',{headers:{'X-AgentLearn-Token':token}})).status()).toBe(403);
});
