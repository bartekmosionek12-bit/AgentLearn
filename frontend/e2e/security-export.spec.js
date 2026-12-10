import {test,expect} from '@playwright/test';
import path from 'node:path';
import fs from 'node:fs/promises';

test('Model Armor and PAM export explicit proposals without changing graph',async({page})=>{
  page.on('dialog',d=>d.accept());
  await page.goto('/');
  await page.getByRole('button',{name:'Terraform',exact:true}).click();
  await page.getByLabel('Plan lub stan JSON').setInputFiles(path.resolve('../tests/fixtures/terraform/TEST_gcp_plan.json'));
  await page.getByRole('button',{name:'Sprawdź import'}).click();
  await page.getByRole('button',{name:'Wczytaj graf do edytora'}).click();
  await page.getByTestId('finding-R12').click();
  await page.getByRole('button',{name:'Eksportuj poprawki',exact:true}).click();
  const panel=page.getByTestId('security-export');
  for(const kind of ['model_armor','pam']){
    await panel.getByLabel('Rodzaj propozycji').selectOption(kind);
    await panel.getByLabel('Cel przeglądu').selectOption({index:1});
    await panel.getByRole('button',{name:'Przygotuj propozycję zabezpieczenia'}).click();
    await expect(panel).toContainText('Graf i status kontrolek nie zmieniają się');
    const pending=page.waitForEvent('download');
    await panel.getByRole('button',{name:'Pobierz propozycję zabezpieczenia'}).click();
    const file=await pending;
    expect(file.suggestedFilename()).toMatch(new RegExp('^'+kind+'_[a-f0-9]+\\.tf$'));
    const code=await fs.readFile(await file.path(),'utf8');
    expect(code).toContain(kind==='pam'?'manual_approvals':'pi_and_jailbreak_filter_settings');
    if(kind==='pam'){
      await panel.getByLabel('Maksymalny czas dostępu (sekundy)').fill('0');
      await expect(panel.getByRole('button',{name:'Pobierz propozycję zabezpieczenia'})).toHaveCount(0);
      await panel.getByRole('button',{name:'Przygotuj propozycję zabezpieczenia'}).click();
      await expect(panel.getByRole('alert')).toContainText('300–3600');
      await panel.getByLabel('Maksymalny czas dostępu (sekundy)').fill('600');
      await panel.getByRole('button',{name:'Przygotuj propozycję zabezpieczenia'}).click();
      await expect(panel.locator('pre')).toContainText('600s');
    }
  }
  await panel.getByRole('button',{name:'Pobierz propozycję zabezpieczenia'}).scrollIntoViewIfNeeded();
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-16-security-export.jpg'),type:'jpeg'});
  await page.getByRole('button',{name:'Zamknij okno',exact:true}).click();
  await expect(page.getByTestId('finding-R12')).toBeVisible();
});
