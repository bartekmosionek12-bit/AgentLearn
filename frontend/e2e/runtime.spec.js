import {test,expect} from '@playwright/test';
import path from 'node:path';

test('running isolated range displays actual decisions and deployment limitations',async({page,request})=>{
  test.skip(!process.env.LIVE_RANGE_URL,'Requires explicitly started local exported range');
  const url=process.env.LIVE_RANGE_URL;
  const response=await request.get(url+'/report');
  expect(response.ok()).toBe(true);
  const report=await response.json();
  expect(report.receipts.length).toBeGreaterThan(0);
  expect(report.coverage.some(c=>c.status==='not_implemented')).toBe(true);
  await page.goto(url);
  await expect(page.getByRole('heading',{name:'Laboratorium wykonania'})).toBeVisible();
  await expect(page.locator('table')).toContainText('refund');
  await page.screenshot({path:path.resolve('../reports/screenshots/stage-4-runtime.jpg'),type:'jpeg',quality:85,fullPage:true});
});
