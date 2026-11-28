import {test,expect} from '@playwright/test';
import path from 'node:path';

test.beforeEach(async({page})=>{page.on('dialog',d=>d.accept());await page.goto('/');});
async function library(page){await page.getByRole('button',{name:'Lekcje',exact:true}).click();await expect(page.getByRole('dialog')).toBeVisible();}
async function start(page,id){await library(page);await page.getByRole('button',{name:new RegExp(`^(Rozpocznij|Zacznij od szablonu): ${id}$`)}).click();}
async function grade(page){await page.getByRole('button',{name:'Lekcja',exact:true}).click();await page.getByRole('button',{name:'Oceń rozwiązanie',exact:true}).click();await expect(page.getByRole('status')).toContainText('Oceniono rozwiązanie');}

test('lesson fails, is solved in editor, persists after reload and resumes the evaluated graph',async({page,request})=>{
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await library(page);
  await expect(page.locator('.lesson-card')).toHaveCount(5);
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-3-library.jpg'),type:'jpeg',quality:85});
  await page.getByRole('button',{name:/^(Rozpocznij|Zacznij od szablonu): customer-service$/}).click();
  await grade(page);
  await expect(page.getByTestId('lesson-result')).toContainText('Jeszcze niezaliczone');
  await expect(page.getByTestId('lesson-result')).toContainText('Wysokie ryzyka: 1');
  await page.getByRole('button',{name:'Pokaż ryzyka',exact:true}).click();
  await page.getByTestId('finding-R05').click();
  await page.getByRole('button',{name:'Zastosuj opcję 1',exact:true}).click();
  await expect(page.getByTestId('finding-R05')).toContainText('Obniżone');
  await grade(page);
  await expect(page.getByTestId('lesson-result')).toContainText('Lekcja zaliczona');
  await expect(page.getByTestId('lesson-result')).toContainText('Alternatywy i kompromisy');
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-3-passed.jpg'),type:'jpeg',quality:85});
  await page.reload();await library(page);
  await expect(page.locator('.lesson-card').filter({hasText:'1. Obsługa klienta'})).toContainText('Zaliczona wcześniej');
  await page.getByRole('button',{name:'Wznów: customer-service',exact:true}).click();
  await expect(page.getByTestId('lesson-result')).toContainText('Lekcja zaliczona');
  await page.getByRole('button',{name:'Pokaż ryzyka',exact:true}).click();
  await page.getByRole('button',{name:'Co jeśli',exact:true}).click();
  await page.getByRole('checkbox').uncheck();
  await page.getByRole('button',{name:'Lekcja',exact:true}).click();
  await expect(page.getByTestId('lesson-result')).toHaveCount(0);
  await expect(page.locator('.lesson-changed')).toBeVisible();
  await grade(page);
  await expect(page.getByTestId('lesson-result')).toContainText('Jeszcze niezaliczone');
  const progress=await (await request.get('/lessons/customer-service')).json();
  expect(progress.progress.completed).toBe(true);expect(progress.progress.result.passed).toBe(false);
  expect(errors).toEqual([]);
});

test('zero high risks cannot pass after deleting required functionality; imported draft can be assessed',async({page,request})=>{
  const data=await (await request.get('/lessons/finance')).json();
  const project={...data.lesson.project,nodes:[],edges:[],controls:[]};
  await page.getByTestId('import-file').setInputFiles({name:'empty-finance.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(project))});
  await library(page);
  await page.getByRole('button',{name:'Użyj bieżącego projektu: finance',exact:true}).click();
  await grade(page);
  await expect(page.getByTestId('lesson-result')).toContainText('Wysokie ryzyka: 0');
  await expect(page.getByTestId('lesson-result')).toContainText('Jeszcze niezaliczone');
  await expect(page.locator('.check-fail')).not.toHaveCount(0);
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-3-business-checks.jpg'),type:'jpeg',quality:85});
});

test('grading failure does not pretend to save progress and mobile lesson is usable',async({page,request})=>{
  await page.setViewportSize({width:390,height:844});
  await start(page,'internal-code');
  const before=await (await request.get('/lessons/internal-code')).json();
  await page.route('**/lessons/internal-code/evaluate',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:'Ocena chwilowo niedostępna'})}));
  await page.getByRole('button',{name:'Oceń rozwiązanie',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Ocena chwilowo niedostępna');
  await expect(page.getByTestId('lesson-result')).toHaveCount(0);
  const after=await (await request.get('/lessons/internal-code')).json();
  expect(after.progress).toEqual(before.progress);
  await page.unroute('**/lessons/internal-code/evaluate');
  await grade(page);
  await expect(page.getByTestId('lesson-result')).toContainText('Wysokie ryzyka: 3');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-3-mobile.jpg'),type:'jpeg',quality:85,fullPage:true});
});
