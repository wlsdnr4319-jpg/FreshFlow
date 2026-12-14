import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    // 백엔드(8000)를 같은 주소(5173)로 보이게 한다 → 리프레시 쿠키·CORS 문제를 없앤다
    proxy: { '/api': 'http://localhost:8000' },
  },
})