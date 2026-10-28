import axios from 'axios'

const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim()
const baseURL =
  (configuredBaseUrl || '/api/v1').replace(/\/+$/, '') || '/api/v1'

const api = axios.create({ baseURL })

api.interceptors.request.use((config) => {
  config.headers.set('X-Actor', 'demo-operador')
  return config
})

export default api
