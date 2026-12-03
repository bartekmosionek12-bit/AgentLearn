import {test,expect} from '@playwright/test';
import path from 'node:path';
const fixture=name=>path.resolve('../tests/fixtures/cai/'+name);
async function open(page){
  await page.goto('/');
  await page.getByTestId('import-file').setInputFiles(fixture('TEST_project.json'));
  await page.getByRole('button',{name:'CAI / dryf'}).click();
  return page.getByTestId('cai-panel');
}
test('CAI compares code state behavior, toggles layers and loads state provenance',async({page})=>{
  page.on('dialog',d=>d.accept());
  const panel=await open(page);
  await panel.getByLabel('Eksport CAI',{exact:true}).setInputFiles(fixture('TEST_assets.json'));
  await panel.getByLabel('Mapowanie CAI',{exact:true}).setInputFiles(fixture('TEST_bindings.json'));
  await panel.getByLabel('Ślad do porównania').setInputFiles(fixture('TEST_trace.json'));
  await panel.getByRole('button',{name:'Porównaj warstwy'}).click();
  for(const kind of ['state_only','code_only','configuration_changed','behavior_outside_model'])await expect(panel.getByTestId('drift-'+kind).first()).toBeVisible();
  await expect(panel).not.toContainText('TEST_SECRET_CAI_NEVER_PERSIST');
  const graph=panel.getByTestId('layers-graph');
  await expect(graph.locator('.react-flow__node').filter({hasText:'TEST_outside_tool'})).toHaveCount(1);
  await graph.scrollIntoViewIfNeeded();
  await expect.poll(()=>graph.evaluate(el=>{const box=el.getBoundingClientRect();return [...el.querySelectorAll('.react-flow__node')].every(n=>{const r=n.getBoundingClientRect();return r.left>=box.left&&r.right<=box.right&&r.top>=box.top&&r.bottom<=box.bottom;});})).toBe(true);
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-10-layers.jpg'),type:'jpeg',quality:85});
  await panel.getByRole('checkbox',{name:'ZACHOWANIE · OTel'}).uncheck();
  await expect(graph.locator('.react-flow__node').filter({hasText:'TEST_outside_tool'})).toHaveCount(0);
  await panel.getByRole('checkbox',{name:'KOD · Terraform'}).uncheck();
  await expect(graph.locator('.react-flow__node').filter({hasText:'TEST_missing'})).toHaveCount(0);
  await expect(graph.locator('.react-flow__node').filter({hasText:'TEST_manual'})).toHaveCount(1);
  await panel.getByRole('button',{name:'Wczytaj graf stanu CAI'}).click();
  await expect(page.getByRole('button',{name:'Źródło: stan CAI'})).toBeVisible();
  await page.getByRole('button',{name:'Źródło: stan CAI'}).click();
  await expect(page.getByRole('dialog')).toContainText('stan Cloud Asset Inventory');
});
test('invalid CAI input hides prior results without reflecting contents',async({page})=>{
  const panel=await open(page);
  await panel.getByLabel('Eksport CAI',{exact:true}).setInputFiles(fixture('TEST_assets.json'));
  await panel.getByRole('button',{name:'Porównaj warstwy'}).click();
  await expect(panel.getByTestId('layers-graph')).toBeVisible();
  await panel.getByLabel('Eksport CAI',{exact:true}).setInputFiles({name:'TEST_invalid.json',mimeType:'application/json',buffer:Buffer.from('TEST_SECRET_NEVER_REFLECT')});
  await panel.getByRole('button',{name:'Porównaj warstwy'}).click();
  await expect(panel.getByRole('alert')).toBeVisible();
  await expect(panel).not.toContainText('TEST_SECRET_NEVER_REFLECT');
  await expect(panel.getByTestId('layers-graph')).toHaveCount(0);
});
