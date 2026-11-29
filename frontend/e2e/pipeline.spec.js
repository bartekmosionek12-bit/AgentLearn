import {test,expect} from '@playwright/test';
import path from 'node:path';

test('pipeline shows real evidence with explicit scope and scanner outcomes',async({page,request})=>{
  const latest=await (await request.get('/pipeline')).json();
  test.skip(latest.state!=='ready','Run the local security pipeline to collect real evidence first.');
  await page.goto('/');
  await page.getByRole('button',{name:'Potok CI',exact:true}).click();
  const modal=page.getByRole('dialog');
  await expect(modal).toContainText('SafeLoadAI');
  await expect(modal).toContainText('cosign');
  await expect(modal).toContainText('Raport innego profilu');
  await expect(modal).toContainText('szkic - do weryfikacji');
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-5-pipeline.jpg'),type:'jpeg',quality:85});
  await modal.getByText('Identyfikatory i wersje narzędzi').click();
  await expect(modal).toContainText(latest.report.run_id);
  await modal.getByRole('button',{name:'Odśwież wyniki'}).click();
  await expect(modal).toContainText('SafeLoadAI');
  await page.setViewportSize({width:390,height:844});
  expect(await modal.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-5-mobile.jpg'),type:'jpeg',quality:85});
});

test('pipeline distinguishes missing invalid and failed reports',async({page})=>{
  let result={state:'empty',report:null};
  await page.route('**/pipeline',r=>r.fulfill({json:result}));
  await page.goto('/');
  await page.getByRole('button',{name:'Potok CI',exact:true}).click();
  await expect(page.getByRole('dialog')).toContainText('Brak uruchomienia potoku');
  result={state:'invalid',report:null};
  await page.getByRole('button',{name:'Odśwież wyniki'}).click();
  await expect(page.getByRole('alert')).toContainText('Raport jest uszkodzony');
  await page.unroute('**/pipeline');
  await page.route('**/pipeline',r=>r.fulfill({status:503}));
  await page.getByRole('button',{name:'Odśwież wyniki'}).click();
  await expect(page.getByRole('alert')).toContainText('Nie udało się odczytać');
});

test('pipeline never presents stale incomplete evidence as a pass',async({page})=>{
  await page.route('**/pipeline',r=>r.fulfill({json:{state:'ready',gate:'incomplete',stale:true,
    report:{run_id:'DEMO_TEST',created_at:'2026-01-01T00:00:00Z',commit:'DEMO',dirty:true,
      profile:'DEMO',source_hash:'DEMO',tools:{},checks:[
        {tool:'safeloadai',subject:'DEMO',status:'no_input',counts:{},note:'Brak plików modeli.'},
        {tool:'trivy',subject:'DEMO',status:'error',counts:{},note:'Błąd pobrania bazy.'}]}}}));
  await page.goto('/');
  await page.getByRole('button',{name:'Potok CI',exact:true}).click();
  const modal=page.getByRole('dialog');
  await expect(modal).toContainText('Niepełne pokrycie');
  await expect(modal).toContainText('Raport starszy niż 24 godziny');
  await expect(modal).toContainText('Brak danych');
  await expect(modal).toContainText('Błąd pobrania bazy');
  await expect(modal).not.toContainText('Kontrole zaliczone');
});
