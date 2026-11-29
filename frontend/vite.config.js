import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({ plugins: [react()], server: { proxy: Object.fromEntries(['/catalog','/schema','/templates','/projects','/validate','/analyze','/lessons','/live','/pipeline','/terraform'].map(p => [p, {target: 'http://127.0.0.1:8000'}])) } });
