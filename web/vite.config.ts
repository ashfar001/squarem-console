import { defineConfig } from 'vite';
import { configDefaults } from 'vitest/config';
import react from '@vitejs/plugin-react';
const target=process.env.API_PROXY||'http://127.0.0.1:8000';
export default defineConfig({plugins:[react()],server:{proxy:{'/api':{target,changeOrigin:true},'/agent':{target,changeOrigin:true}}},test:{environment:'node',exclude:[...configDefaults.exclude,'tests/e2e/**','tests/acceptance/**']}} as Parameters<typeof defineConfig>[0]);
