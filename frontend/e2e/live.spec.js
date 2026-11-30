import {test,expect} from '@playwright/test';
import path from 'node:path';
import fs from 'node:fs/promises';

test('export previews unsupported controls and downloads a portable ZIP',async({page,request})=>{
  page.on('dialog',d=>d.accept());
  await page.goto('/');
  const project=await (await request.get('/templates/live-demo')).json();
  await page.getByTestId('import-file').setInputFiles({name:'live-demo.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(project))});
  await page.getByRole('button',{name:'Tryb na żywo',exact:true}).click();
  await expect(page.getByRole('dialog')).toContainText('Keycloak');
  await expect(page.getByRole('dialog')).toContainText('Nie jest egzekwowana');
  await expect(page.getByRole('dialog')).toContainText('200 PLN');
  await expect(page.getByRole('dialog')).toContainText('szkic - do weryfikacji');
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-4-export.jpg'),type:'jpeg',quality:85});
  const pending=page.waitForEvent('download');
  await page.getByRole('button',{name:'Pobierz ZIP laboratorium',exact:true}).click();
  const download=await pending;
  expect(download.suggestedFilename()).toBe('live-demo-live.zip');
  const bytes=await fs.readFile(await download.path());
  expect(bytes.subarray(0,2).toString()).toBe('PK');
  await page.getByRole('button',{name:'Zamknij okno',exact:true}).click();
  await page.getByRole('button',{name:'Nowy',exact:true}).click();
  await page.getByRole('button',{name:'Tryb na żywo',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('requires 1–16 agents');
});


test('local model export explains provenance and isolated execution',async({page,request})=>{
  await page.goto('/');
  const project=await (await request.get('/templates/live-demo')).json();
  await page.getByTestId('import-file').setInputFiles({name:'live-demo.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(project))});
  await page.getByRole('button',{name:'Tryb na żywo',exact:true}).click();
  const info=page.getByTestId('local-model-info');
  await expect(info).toContainText('Qwen2.5 0.5B');
  await expect(info).toContainText('results/model-report.json');
  await info.getByText('Pochodzenie modelu',{exact:true}).click();
  await expect(info).toContainText('74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db');
  await info.getByText('Pochodzenie modelu',{exact:true}).click();
  await info.scrollIntoViewIfNeeded();
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-6-model.jpg'),type:'jpeg',quality:85});
});
