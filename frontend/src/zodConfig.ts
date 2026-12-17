import { z } from 'zod'

// CSP estricta (script-src 'self'): desactiva el JIT de Zod antes de que se
// construya cualquier esquema. `z.object(...)` sondea `new Function` al
// construirse (en tiempo de import), así que este módulo debe importarse
// primero en main.tsx.
z.config({ jitless: true })
