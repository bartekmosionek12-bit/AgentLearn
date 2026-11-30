import {test,expect} from '@playwright/test';
import fs from 'node:fs/promises';
import path from 'node:path';

async function openPacks(page,request) {
  const text=await fs.readFile(path.resolve('../tests/fixtures/terraform/TEST_gcp_plan.json'),'utf8');
  const imported=await (await request.post('/terraform/import',{data:{terraform:text}})).json();
  await page.goto('/');
  await page.getByTestId('import-file').setInputFiles({name:'TEST_project.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(imported.project))});
  await page.getByRole('button',{name:/^Ryzyka/}).click();
  await page.getByRole('button',{name:'Packi',exact:true}).click();
  return imported.project;
}

test('multiple packs show technical controls, graph paths, IAM fixes and manual coverage',async({page,request})=>{
  await openPacks(page,request);
  const panel=page.getByTestId('packs-panel');
  await panel.getByRole('checkbox',{name:/OWASP Top 10/}).check();
  await expect(panel.getByRole('checkbox',{name:/NIST/})).toBeDisabled();
  await panel.getByRole('button',{name:'Zastosuj packi'}).click();
  const iam=page.getByTestId('pack-baseline-BASE-IAM');
  await expect(iam).toContainText('Niespełnione');
  await expect(page.getByTestId('pack-owasp-agentic-2026-ASI08')).toContainText('Ręczne');
  await iam.locator('summary').click();
  await iam.getByRole('button',{name:'Podświetl ścieżki BASE-IAM'}).click();
  await expect(page.locator('.risk-highlight').first()).toBeVisible();
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-8-packs.jpg'),type:'jpeg',quality:85});
  await iam.getByRole('button',{name:'Eksportuj poprawki IAM'}).click();
  await expect(page.getByTestId('fix-code')).toContainText('_iam_member');
  await page.getByRole('button',{name:'Zamknij okno',exact:true}).click();
  const matrix=page.getByTestId('pack-matrix');
  await expect(matrix.locator('tbody tr')).toHaveCount(10);
  await matrix.scrollIntoViewIfNeeded();
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-8-matrix.jpg'),type:'jpeg',quality:85});
  await expect(panel).toContainText('to nie jest certyfikacja ani ocena zgodności prawnej');
});

test('Checkov matches exact plan, maps findings and rejects mismatched evidence',async({page,request})=>{
  await openPacks(page,request);
  const panel=page.getByTestId('packs-panel');
  await panel.getByText('Checkov / polityki GCP',{exact:true}).click();
  await panel.getByLabel('Raport Checkov JSON').setInputFiles(path.resolve('../reports/stage-8-checkov.json'));
  await panel.getByRole('button',{name:'Zastosuj packi'}).click();
  await expect(panel.getByTestId('checkov-row')).toHaveCount(20);
  const row=panel.getByTestId('checkov-row').filter({hasText:'CKV_GCP_74'});
  await row.locator('summary').click();
  await row.getByRole('button',{name:'Podświetl zasób CKV_GCP_74'}).click();
  await expect(page.locator('.risk-highlight').first()).toBeVisible();
  await row.scrollIntoViewIfNeeded();
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-8-checkov.jpg'),type:'jpeg',quality:85});
  const report=JSON.parse(await fs.readFile(path.resolve('../reports/stage-8-checkov.json'),'utf8'));
  report.plan_sha256='a'.repeat(64);
  await panel.getByLabel('Raport Checkov JSON').setInputFiles({name:'TEST_mismatch.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(report))});
  await panel.getByRole('button',{name:'Zastosuj packi'}).click();
  await expect(panel).toContainText('Raport nie dotyczy tego samego planu');
  await expect(panel.getByTestId('checkov-row')).toHaveCount(0);
});
