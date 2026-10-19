import { defineConfig } from 'vite';
import { configDefaults } from 'vitest/config';
import react from '@vitejs/plugin-react';
export default defineConfig({plugins:[react()],test:{environment:'node',exclude:[...configDefaults.exclude,'tests/e2e/**','tests/acceptance/**']}} as Parameters<typeof defineConfig>[0]);
