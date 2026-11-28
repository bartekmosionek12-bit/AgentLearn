import {test,expect} from '@playwright/test';
import path from 'node:path';
import {coverageRows} from '../src/coverage.js';

test('coverage distinguishes absent evidence, reduction, mixed and full mitigation',()=>{
  const catalog={frameworks:{agentic:{ids:['ASI01','ASI02'],edition:'2026'}},risks:{R01:{owasp:{agentic:['ASI01:2026']}}}};
  const finding=status=>({status,owasp:{agentic:['ASI01:2026']}});
  const row=statuses=>coverageRows({findings:statuses.map(finding)},catalog,'agentic')[0];
  expect(row([]).status).toBe('unassessed');
  expect(row(['open']).status).toBe('missing');
  expect(row(['reduced']).status).toBe('partial');
  expect(row(['mitigated','open']).status).toBe('partial');
  expect(row(['mitigated','mitigated']).status).toBe('covered');
  expect(coverageRows({findings:[]},catalog,'agentic')[1]).toMatchObject({rules:0,status:'unassessed'});
});

test.beforeEach(async({page})=>{page.on('dialog',d=>d.accept());await page.goto('/');});
async function openAnalysis(page){await page.getByRole('button',{name:/^Ryzyka /}).click();}
async function loadDemo(page){await page.getByRole('button',{name:'Wczytaj customer-service',exact:true}).click();await openAnalysis(page);await expect(page.getByTestId('risk-summary')).toContainText('16');}

test('live risks, path evidence, one-click option, what-if and persisted disabled control',async({page,request})=>{
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await loadDemo(page);
  await page.getByTestId('finding-R02').first().click();
  await expect(page.locator('.risk-highlight')).toHaveCount(3);
  await expect(page.locator('.risk-edge')).toHaveCount(2);
  await expect(page.getByTestId('finding-detail')).toContainText('ASI02:2026');
  await expect(page.getByTestId('finding-detail')).toContainText('szkic - do weryfikacji');
  await page.getByRole('button',{name:'Zastosuj opcję 2',exact:true}).click();
  await expect(page.getByTestId('finding-R02').first()).toContainText('Zneutralizowane');
  await expect(page.getByTestId('risk-summary')).toContainText('12');
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-2-risks.jpg'),type:'jpeg',quality:85});
  await page.getByRole('button',{name:'OWASP',exact:true}).click();
  await expect(page.getByTestId('coverage-ASI02')).toContainText('Częściowo');
  await expect(page.getByTestId('coverage-ASI01')).toContainText('Brak');
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-2-coverage.jpg'),type:'jpeg',quality:85});
  await page.getByRole('button',{name:'Co jeśli',exact:true}).click();
  const toggle=page.getByRole('checkbox',{name:/Zgoda człowieka/});
  await toggle.uncheck();
  await expect(page.getByTestId('risk-summary')).toContainText('16');
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-2-whatif.jpg'),type:'jpeg',quality:85});
  await page.getByRole('button',{name:'Właściwości',exact:true}).click();
  const id='whatif-'+Date.now();
  await page.getByLabel('Identyfikator projektu',{exact:true}).fill(id);
  await page.getByRole('button',{name:'Zapisz projekt',exact:true}).click();
  await expect(page.getByRole('status')).toContainText('Zapisano');
  const saved=await (await request.get('/projects/'+id)).json();
  expect(saved.controls).toHaveLength(1);expect(saved.controls[0].enabled).toBe(false);
  await openAnalysis(page);
  await page.getByRole('button',{name:'Ryzyka',exact:true}).click();
  await page.getByTestId('finding-R02').first().click();
  await page.getByRole('button',{name:'Zastosuj opcję 2',exact:true}).click();
  await expect(page.getByTestId('finding-R02').first()).toContainText('Zneutralizowane');
  await page.getByRole('button',{name:'Zapisz projekt',exact:true}).click();
  await expect(page.getByRole('status')).toContainText('Zapisano');
  const updated=await (await request.get('/projects/'+id)).json();
  expect(updated.controls).toHaveLength(1);expect(updated.controls[0].enabled).toBe(true);
  expect(errors).toEqual([]);
});

test('invalid draft hides stale risks; API failure can be retried',async({page})=>{
  await loadDemo(page);
  await page.getByRole('button',{name:'Dodaj: Agent',exact:true}).click();
  await openAnalysis(page);
  await expect(page.getByTestId('analysis-error')).toContainText('needs exactly one runs_on');
  await expect(page.getByTestId('risk-summary')).toHaveCount(0);
  await expect(page.getByTestId('finding-R02')).toHaveCount(0);
  await page.getByRole('button',{name:'Cofnij',exact:true}).click();
  await expect(page.getByTestId('risk-summary')).toContainText('16');
  await page.route('**/analyze',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:'Test niedostępności'})}));
  await page.getByRole('button',{name:'Właściwości',exact:true}).click();
  await page.getByLabel('Nazwa projektu',{exact:true}).fill('Retry');
  await openAnalysis(page);
  await expect(page.getByTestId('analysis-error')).toContainText('Test niedostępności');
  await page.unroute('**/analyze');
  await page.getByRole('button',{name:'Ponów analizę',exact:true}).click();
  await expect(page.getByTestId('risk-summary')).toContainText('16');
});

test('late response cannot replace the current project analysis; mobile coverage fits',async({page})=>{
  let release;
  const gate=new Promise(resolve=>{release=resolve;});
  let started;
  const ready=new Promise(resolve=>{started=resolve;});
  await page.route('**/analyze',async route=>{
    if(route.request().postDataJSON().id==='customer-service'){
      const response=await route.fetch();started();await gate;
      await route.fulfill({response}).catch(()=>{});
    }else await route.continue();
  });
  await page.getByRole('button',{name:'Wczytaj customer-service',exact:true}).click();
  await ready;
  await page.getByRole('button',{name:'Nowy',exact:true}).click();
  await openAnalysis(page);
  await expect(page.getByText('Brak dopasowanych wzorców ryzyka.',{exact:false})).toBeVisible();
  release();
  await expect(page.getByTestId('finding-R02')).toHaveCount(0);
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('button',{name:'OWASP',exact:true}).click();
  await expect(page.getByTestId('coverage-ASI02')).toContainText('Nie oceniono');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});
