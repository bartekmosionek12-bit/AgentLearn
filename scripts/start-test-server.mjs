import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const python = path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const child = spawn(python, ['-m','uvicorn','adr.api:app','--host','127.0.0.1','--port','8011'], {
  cwd:root, stdio:'inherit', env:{...process.env,ADR_DB:path.join(root,'data','playwright.sqlite3')}
});
for(const signal of ['SIGTERM','SIGINT'])process.on(signal,()=>child.kill());
child.on('exit',code=>process.exit(code??1));
