import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig({
  plugins:[vue()],
  server:{port:5173,proxy:{'/api':{target:process.env.KH_API_PROXY||'http://127.0.0.1:8001',changeOrigin:true},'/health':{target:process.env.KH_API_PROXY||'http://127.0.0.1:8001'}}},
  build:{rollupOptions:{output:{manualChunks:{vue:['vue','pinia','axios'],element:['element-plus','@element-plus/icons-vue']}}}}
})
