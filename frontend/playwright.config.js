import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir:'./e2e', workers:1, timeout:45000, retries:0,
  reporter:[['list'],['html',{open:'never'}]],
  use:{baseURL:'http://127.0.0.1:8011',viewport:{width:1512,height:982},trace:'retain-on-failure',screenshot:'only-on-failure',
    launchOptions:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}},
  webServer:{command:'node ../scripts/start-test-server.mjs',url:'http://127.0.0.1:8011/',reuseExistingServer:false,timeout:30000}
});
