import {test,expect} from '@playwright/test';
import path from 'node:path';
import fs from 'node:fs/promises';

const fixture=name=>path.resolve('../tests/fixtures/terraform/'+name);

test('IAM preview downloads additive code and compares a new plan without replacing graph',async({page})=>{
  page.on('dialog',d=>d.accept());
  await page.goto('/');
  await page.getByRole('button',{name:'Terraform',exact:true}).click();
  await page.getByLabel('Plan lub stan JSON').setInputFiles(fixture('TEST_gcp_plan.json'));
  await page.getByRole('button',{name:'Sprawdź import'}).click();
  await page.getByRole('button',{name:'Wczytaj graf do edytora'}).click();
  await page.getByTestId('finding-R12').click();
  await page.getByRole('button',{name:'Eksportuj poprawki',exact:true}).click();
  const modal=page.getByRole('dialog');
  await expect(modal.getByTestId('fix-code')).toContainText('google_storage_bucket_iam_member');
  await expect(modal.getByTestId('fix-code')).not.toContainText('_iam_binding');
  await expect(modal).toContainText('roles/editor');
  await modal.getByText('Dlaczego tylko IAM member?',{exact:true}).click();
  await expect(modal).toContainText('IAM binding zarządza członkami danej roli');
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-7-preview.jpg'),type:'jpeg',quality:85});
  const pending=page.waitForEvent('download');
  await modal.getByRole('button',{name:'Pobierz security_fixes.tf'}).click();
  const download=await pending;
  expect(download.suggestedFilename()).toBe('security_fixes.tf');
  expect(await fs.readFile(await download.path(),'utf8')).toBe((await fs.readFile(fixture('TEST_security_fixes.tf'),'utf8')).replaceAll('\r\n','\n'));
  await modal.getByLabel('Plan po zmianie JSON',{exact:true}).setInputFiles(fixture('TEST_gcp_plan_after.json'));
  await modal.getByRole('button',{name:'Porównaj przed / po'}).click();
  const comparison=modal.getByTestId('fix-comparison');
  await expect(comparison).toContainText('R12');
  await expect(comparison).toContainText('Zniknęły:');
  await expect(comparison).toContainText('Pozostały:');
  await comparison.scrollIntoViewIfNeeded();
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-7-comparison.jpg'),type:'jpeg',quality:85});
  await page.getByRole('button',{name:'Zamknij okno',exact:true}).click();
  await expect(page.getByTestId('finding-R12')).toBeVisible();
});

test('untrusted Terraform addresses render as text and never as exported code',async({page,request})=>{
  const input=JSON.parse(await fs.readFile(fixture('TEST_gcp_plan.json'),'utf8'));
  const result=await (await request.post('/terraform/import',{data:{terraform:JSON.stringify(input)}})).json();
  const identity=result.project.nodes.find(n=>n.type==='identity');
  identity.tf_address='<img src=x onerror="window.TEST_EXECUTED=true">';
  await page.goto('/');
  await page.getByTestId('import-file').setInputFiles({name:'TEST_untrusted.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(result.project))});
  await page.getByRole('button',{name:'Ryzyka',exact:false}).click();
  await page.getByTestId('finding-R12').click();
  await page.getByRole('button',{name:'Eksportuj poprawki',exact:true}).click();
  await expect(page.getByRole('dialog')).toContainText(identity.tf_address);
  await expect(page.getByTestId('fix-code')).not.toContainText('<img');
  expect(await page.evaluate(()=>window.TEST_EXECUTED)).toBeUndefined();
});
