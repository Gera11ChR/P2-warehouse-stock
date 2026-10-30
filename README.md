# DMS-TELECOM — Sistema de Gestión de Inventario (WMS) para Operaciones de Fibra Óptica

**DMS-TELECOM** es una plataforma de gestión de inventario y logística para operaciones de fibra óptica. Controla la custodia de materiales críticos —herrajes, carretes, splitters, conectores, módems y cable de acometida— desde el almacén central hasta las unidades de campo y su retorno, con trazabilidad transaccional y auditoría inmutable.

El sistema implementa un modelo **database-authoritative**: la API actúa como transporte y validación estricta, mientras que PostgreSQL concentra los bloqueos, la aritmética de stock, las transiciones de estado y el registro de auditoría.

> **Estado documentado:** código presente en `backend/` y `frontend/` al 2026-10-30. Este documento describe exclusivamente funcionalidades implementadas; no incluye planes, propuestas pendientes ni trabajo futuro.

---

## 1. Arquitectura General

### 1.1 Flujo de la plataforma

```text
┌──────────────────────────────────────────────────────────────┐
│ React 19 + Vite (TypeScript, TanStack Query, Tailwind CSS 4) │
│ 6 pantallas operativas                                       │
└──────────────────────────────┬───────────────────────────────┘
                               │ HTTP/JSON · /api/v1 · X-Actor
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ FastAPI + Pydantic V2 (extra="forbid")                        │
│ Routers · Services · Schemas · RBAC por scopes · Telemetría   │
└──────────────────────────────┬───────────────────────────────┘
                               │ SQLAlchemy 2 async / psycopg 3
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ PostgreSQL 18 — autoridad transaccional (PL/pgSQL)            │
│ Stock · bloqueos FOR UPDATE · triggers · ledger · snapshots   │
└──────────────────────────────────────────────────────────────┘
```

La API se publica bajo `/api/v1`; la documentación interactiva está disponible en `/docs` (Swagger) y `/redoc`.

### 1.2 Invariantes de dominio

- **Stock no negativo:** ninguna operación puede dejar existencias por debajo de cero.
- **Custodia única:** el stock pertenece a un almacén, a una unidad de campo o al Inventario FO; los inventarios están aislados y no se mezclan.
- **Serialización:** las transiciones de stock usan bloqueos `FOR UPDATE` y se ejecutan en una única transacción.
- **Ledger inmutable:** `auditoria_eventos` es append-only; las correcciones se registran como contra-ajustes trazables.
- **Atomicidad:** una operación multientidad no deja estados parciales.
- **Idempotencia:** `+Cantidad`, `Mover` y `Agregar todo` aceptan `clave_idempotencia`; un reenvío del mismo actor devuelve el resultado original sin duplicar efectos.
- **Aritmética delegada:** el cálculo de stock y de valor económico se ejecuta exclusivamente en PostgreSQL; Python y React no recalculan saldos.

### 1.3 Funciones transaccionales

El contrato canónico (`openspec/openspec.yaml`) declara catorce funciones mutadoras obligatorias:

```text
fn_procesar_movimiento          fn_cancelar_movimiento
fn_cargar_stock_inicial         fn_cargar_stock_inicial_fibra
fn_ajustar_stock_almacen        fn_ajustar_stock_general
fn_ajustar_stock_fibra          fn_eliminar_inventario_fibra
fn_crear_seguimiento            fn_cerrar_seguimiento
fn_sumar_cantidad               fn_mover_material
fn_agregar_todo_seguimiento     fn_crear_actividad
```

Además existen dos funciones de solo lectura: `fn_valor_total_inventario()` y `fn_actividad_pendiente()`.

### 1.4 Modelo de datos principal

| Dominio | Tablas |
|---|---|
| Catálogo | `categorias`, `ums`, `catalogo_materiales` |
| Almacenes e inventarios | `secciones`, `inventario_almacen`, `inventario_fibra`, `inventario_equipos`, `equipo_material_config` |
| Unidades y personal | `equipos`, `equipos_integrantes` |
| Movimientos | `movimientos_cabecera`, `movimientos_detalle` |
| Consumo | `seguimientos`, `seguimiento_items` |
| Actividades | `actividades_reportes` |
| Referencia | `referencia_materiales` |
| Actas | `actas_reportes` |
| Auditoría y control | `auditoria_eventos`, `operaciones_idempotencia`, `actor_almacen_scopes`, `administradores` |

Características relevantes del modelo:

- `catalogo_materiales.id_lista` es inmutable y nunca se renumera; las bajas de catálogo son lógicas.
- `inventario_equipos` es disperso: solo contiene filas con existencias o movimientos reales.
- Las cantidades usan `NUMERIC(12,3)`, con hasta tres decimales.
- `catalogo_materiales.valor_unitario` almacena el valor unitario en MXN.
- Las actas y actividades conservan snapshots `jsonb` generados por PostgreSQL.

---

## 2. Módulos Operativos Implementados

La consola tiene **6 pantallas** y **14 routers** backend.

| Pantalla | Routers principales | Capacidades |
|---|---|---|
| **Sección General** | `catalog`, `inventario`, `ajustes` | Catálogo maestro, categorías, U.M., inventario de almacén, carga inicial, ajustes y operadores rápidos |
| **Inventario por Unidad** | `equipos`, `seguimientos`, `actividades`, `referencia` | Unidades, integrantes, configuración local, CONSUMO, ACTIVIDADES y Referencia |
| **Inventario FO** | `fibra` | Inventario unificado de fibra óptica, carga inicial, ajuste, edición y baja |
| **Transferencias** | `movimientos`, `cancelaciones` | TRANSF (TEAMS) y DEVOL, carrito, confirmación, historial y cancelación |
| **Reportes** | `reportes`, `reportes_actividades`, `reportes_unidad` | Entrega, Consumo, Actividades e Inventario/Referencia en JSON o XLSX |
| **Auditoría** | `auditoria` | Ledger inmutable de solo lectura con filtros |

### 2.1 Sección General

- Catálogo oficial de materiales con SKU (`id_lista`), descripción, categoría, unidad de medida, stock mínimo y valor unitario.
- Alta, edición y baja lógica de materiales.
- Administración de categorías y unidades de medida (operaciones administrativas restringidas).
- Inventario por almacén/sección con búsqueda unificada.
- Carga inicial idempotente mediante `fn_cargar_stock_inicial`.
- Ajustes diferenciales de almacén mediante `fn_ajustar_stock_almacen`.
- Operadores rápidos `+Cantidad` y `Mover` (General ↔ FO) con idempotencia.
- KPI **Valor Total** en MXN, calculado por `fn_valor_total_inventario()`.

### 2.2 Inventario por Unidad

- Alta, edición, baja lógica y consulta de unidades de campo.
- Gestión de integrantes de la unidad.
- **Consulta** con tres vistas: Inventario Unidad, Descripción e Integrantes.
- **Configuración** local por material: stock mínimo, categoría y unidad de medida propias de la unidad, sin alterar el catálogo maestro.
- **CONSUMO:** apertura de seguimiento, carga de líneas con stock, `Agregar todo` y cierre. El cierre registra únicamente la cantidad **consumida** por material y genera el Acta de Consumo en la misma transacción.
- **ACTIVIDADES:** registro inmutable por seguimiento cerrado. PostgreSQL asigna folio global, fecha y snapshot de materiales consumidos con su valor unitario. La UI confirma el seguimiento cerrado pendiente más reciente; el backend acepta cualquier seguimiento cerrado de la unidad que aún no tenga actividad.
- **Referencia de materiales:** configuración visual por unidad con cantidades semanales; se administra en bloques de 1 a 50 líneas y no modifica stock, catálogo, movimientos, seguimientos, actividades ni actas.

### 2.3 Inventario FO

- Inventario unificado de fibra óptica: una fila por material.
- Carga inicial mediante `fn_cargar_stock_inicial_fibra`.
- Ajuste de stock mediante `fn_ajustar_stock_fibra`.
- Edición de catálogo y stock en una sola operación atómica.
- Baja física de la fila de `inventario_fibra`; el catálogo y el Inventario General permanecen intactos. El motivo es obligatorio únicamente cuando el stock es mayor que cero.
- El campo `valor_unitario` solo puede modificarse por un administrador.
- No existen las subsecciones legadas de Paquete / En Uso.

### 2.4 Transferencias

- **TRANSF** (valor técnico `TEAMS`): transferencia desde almacén o Inventario FO hacia una unidad.
- **DEVOL** (valor técnico `DEVOL`): devolución desde una unidad hacia almacén o Inventario FO.
- Carrito de revisión con cantidades y motivos.
- Un carrito TRANSF puede combinar líneas de Inventario General y de Inventario FO; cada línea conserva su origen y se valida y descuenta contra él en una sola transacción.
- Confirmación atómica, generación del Acta de Entrega (TEAMS) e historial de movimientos.
- Cancelación con reversión atómica y registro en auditoría.

### 2.5 Reportes

La pantalla **Reportes** contiene cuatro subsecciones:

| Subsección | Contenido | Formatos |
|---|---|---|
| **Entrega** | Actas de Entrega generadas al confirmar una transferencia | JSON, XLSX normal, XLSX extenso |
| **Consumo** | Actas de Consumo generadas al cerrar un seguimiento | JSON, XLSX normal, XLSX extenso |
| **Actividades** | Reporte de actividades confirmadas, una hoja por folio | JSON, XLSX |
| **INVENTARIO** | Stock actual de la unidad; exportación XLSX del inventario (INV) y de la Referencia semanal (REF) | JSON (inventario), XLSX INV, XLSX REF |

- Los XLSX se generan inyectando datos sobre las plantillas corporativas de `backend/app/templates/`; nunca se crea un libro desde cero.
- Entrega y Consumo permiten filtrar por unidad, rango de fechas y acta individual.
- Actividades limita el libro a 100 hojas y 10 000 filas inyectadas.
- Inventario y Referencia requieren `equipo_id`, usan la zona horaria `P2_REPORTES_TZ` y limitan el XLSX a 1000 líneas.
- El frontend no agrega, ordena ni recalcula los datos de los reportes.

### 2.6 Auditoría

- Consulta de solo lectura sobre `auditoria_eventos`.
- Filtros por material, tipo de acción, usuario y descripción.
- Límite por consulta: 100 registros por defecto, máximo 500.
- El administrador ve el ledger completo; un actor regular ve únicamente eventos de sus secciones o unidades, más los eventos sin ubicación.

---

## 3. Stack Tecnológico

### 3.1 Backend

| Tecnología | Versión declarada | Uso |
|---|---|---|
| Python | `>=3.12` | Runtime de la API y de la suite de pruebas |
| FastAPI | `>=0.115` | Routers, dependencias, OpenAPI/Swagger |
| Pydantic | V2, `extra="forbid"` | Contratos estrictos de entrada y salida |
| SQLAlchemy | `[asyncio]>=2.0.41` | ORM asíncrono para lecturas y modelos |
| psycopg | `[binary]>=3.2` | Driver PostgreSQL asíncrono |
| PostgreSQL | 18 | Sistema de registro, PL/pgSQL, bloqueos, triggers |
| Alembic | `>=1.16` | 30 migraciones, `0001_initial` → `0030_referencia_materiales_unidad` |
| openpyxl | `3.1.5` | Inyección de datos en plantillas XLSX |
| Pillow | `13.0.0` | Conservación del logo en las plantillas |
| tzdata | `2026.5` | Zona horaria de reportes |
| uvicorn | `>=0.54.0` | Servidor ASGI |
| python-dotenv / pydantic-settings | `>=1.2.4` / `>=2.10` | Configuración por entorno |
| pyotp / cryptography | `>=2.9` / `>=44` | Configuración MFA/TOTP (sin endpoints expuestos) |
| pytest / pytest-asyncio | `>=8` / `>=1.0` | Pruebas backend |
| HTTPX | `>=0.27` | Cliente ASGI de pruebas |
| mypy | `>=1.11` | Verificación estática |

La fuente de verdad del esquema son las migraciones de `backend/alembic/versions/` (cabeza `0030`). `backend/db/ddl.sql` es un snapshot de referencia de la cabeza `0029` y no debe ejecutarse como mecanismo de migración.

### 3.2 Frontend

| Tecnología | Versión declarada | Uso |
|---|---|---|
| React / React DOM | `^19.3.1` | Runtime de la interfaz |
| TypeScript | `~6.0.2` | Tipado y compilación (`tsc -b`) |
| Vite | `^8.3.5` | Servidor de desarrollo y bundler; proxy `/api` → backend |
| TanStack Query | `^5.104.5` | Estado del servidor, cachés e invalidación |
| axios | `^1.20.0` | Cliente HTTP; inyecta `X-Actor` |
| Zod | `^4.6.7` | Validación de formularios |
| Tailwind CSS | `^4.3.3` | Estilos mediante `@tailwindcss/vite` |
| lucide-react | `^1.61.0` | Iconografía |
| Vitest | `^5.0.5` | Suite de pruebas frontend |
| Testing Library / jsdom | `^16.3.3` / `^30.1.3` | Pruebas de componentes |
| Playwright | `^1.64.1` | Verificación visual en Chromium |
| ESLint | `^10.13.0` | Lint con configuración flat |
| pnpm | `pnpm-lock.yaml` | Gestor de paquetes del proyecto |

### 3.3 Datos y herramientas

| Activo | Función |
|---|---|
| `backend/scripts/dev-db.sh` | Arranca un clúster PostgreSQL 18 local desechable |
| `backend/scripts/seed_catalogo_oficial.py` | Siembra idempotente del catálogo oficial de 53 materiales |
| `backend/scripts/generar_ddl.py` | Regenera el snapshot `ddl.sql` |
| `backend/app/templates/` | Plantillas corporativas XLSX y logo |
| `openspec/openspec.yaml` | Contrato canónico de arquitectura y API |
| `docs/constitution.md` | Constitución de ingeniería no negociable |

---

## 4. Estructura del Repositorio

```text
P2/
├── backend/
│   ├── alembic/versions/          # 30 migraciones (cabeza 0030)
│   ├── app/
│   │   ├── api/v1/                # 14 routers
│   │   ├── models/                # Modelos SQLAlchemy
│   │   ├── schemas/               # Contratos Pydantic V2
│   │   ├── services/              # Servicios y delegación transaccional
│   │   ├── templates/             # Plantillas XLSX corporativas
│   │   └── main.py config.py db.py errors.py security.py telemetry.py
│   ├── db/ddl.sql                 # Snapshot de referencia (0029)
│   ├── scripts/                   # dev-db.sh, seed_catalogo_oficial.py, generar_ddl.py
│   ├── sql_tests/                 # Suite SQL independiente
│   ├── tests/                     # Suite pytest de la API
│   ├── pyproject.toml
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── pages/                 # 6 pantallas
│   │   ├── components/ hooks/ services/ schemas/ utils/
│   │   ├── layouts/               # Shell de navegación
│   │   ├── types.ts
│   │   └── test/setup.ts
│   ├── package.json
│   ├── pnpm-lock.yaml
│   └── .env.example
├── openspec/
│   ├── openspec.yaml
│   ├── changes/                   # 0 cambios activos; archive/ con paquetes completados
│   └── specs/                     # 001_core_logistics, 002_stock_transfer, 003_inventory_dashboard
├── docs/
│   ├── constitution.md
│   └── archive/
├── data/                          # Fuentes DMS
├── .opencode/                     # Agentes y comandos de gobernanza
├── LICENSE
└── README.md
```

---

## 5. API REST

- **Base:** `/api/v1`
- **Documentación:** `/docs` (Swagger), `/redoc`
- **Identidad:** header `X-Actor` (obligatorio en las rutas protegidas; no autenticado)
- **Trazabilidad:** header de respuesta `X-Trace-Id`

### 5.1 Contrato de errores

| Tipo | HTTP | Cuerpo |
|---|---|---|
| Regla de negocio / autorización / no encontrado / conflicto | 400, 403, 404, 409, 422 | `{"error":{"code","message","coordinates",...}}` |
| Validación Pydantic / parámetros inválidos | 422 | `{"detail":[{...}]}` |
| Identificador entero fuera de rango INT4 | 400 | `{"error":{"code":"NUMERIC_OUT_OF_RANGE",...}}` |

### 5.2 Endpoints

#### Catálogo

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/catalogo` | Listado de materiales |
| POST | `/catalogo` | Alta de material |
| GET | `/catalogo/{id_lista}` | Detalle de material |
| PATCH | `/catalogo/{id_lista}` | Edición; `valor_unitario` requiere administrador |
| DELETE | `/catalogo/{id_lista}` | Baja lógica |
| GET | `/catalogo/categorias` | Listado de categorías |
| POST | `/catalogo/categorias` | Alta de categoría (administrador) |
| PUT | `/catalogo/categorias/{categoria_id}` | Edición de categoría (administrador) |
| DELETE | `/catalogo/categorias/{categoria_id}` | Baja lógica de categoría (administrador) |
| GET | `/catalogo/um` | Listado de unidades de medida |
| POST | `/catalogo/um` | Alta de U.M. (administrador) |
| PUT | `/catalogo/um/{um_id}` | Edición de U.M. (administrador) |
| DELETE | `/catalogo/um/{um_id}` | Baja lógica de U.M. (administrador) |

#### Inventario General

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/inventario/secciones` | Secciones/almacenes |
| GET | `/inventario/secciones/transferibles` | Orígenes y destinos transferibles |
| GET | `/inventario/secciones/{almacen_id}` | Stock de una sección |
| GET | `/inventario/resumen-general` | Valor Total en MXN calculado en PostgreSQL |
| POST | `/inventario/sumar-cantidad` | Operador `+Cantidad` (General o FO), idempotente |
| POST | `/inventario/mover` | Operador `Mover` entre General y FO, idempotente |

#### Movimientos y transferencias

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/movimientos` | Crear borrador TEAMS/DEVOL |
| GET | `/movimientos` | Listar movimientos; filtros `estado`, `tipo_movimiento` |
| GET | `/movimientos/{movimiento_id}` | Detalle de movimiento |
| PATCH | `/movimientos/{movimiento_id}` | Editar borrador |
| DELETE | `/movimientos/{movimiento_id}` | Eliminar borrador |
| POST | `/movimientos/procesar` | Confirmar movimiento vía `fn_procesar_movimiento` |
| POST | `/movimientos/{movimiento_id}/cancelar` | Reversión atómica vía `fn_cancelar_movimiento` |

#### Ajustes

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/ajustes/carga-inicial` | Carga inicial idempotente en almacén |
| POST | `/ajustes/stock-almacen` | Ajuste diferencial de almacén |

#### Unidades

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/equipos` | Listado de unidades |
| POST | `/equipos` | Alta de unidad |
| GET | `/equipos/{equipo_id}` | Detalle de unidad |
| PATCH | `/equipos/{equipo_id}` | Edición de unidad e integrantes |
| DELETE | `/equipos/{equipo_id}` | Baja lógica de unidad |
| GET | `/equipos/{equipo_id}/inventario` | Inventario de la unidad |
| PATCH | `/equipos/{equipo_id}/inventario/{material_id}` | Configuración local del material |

#### CONSUMO

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/equipos/{equipo_id}/seguimientos` | Abrir seguimiento |
| GET | `/equipos/{equipo_id}/seguimientos` | Historial de seguimientos |
| GET | `/equipos/{equipo_id}/seguimientos/{seguimiento_id}` | Detalle de seguimiento |
| POST | `/equipos/{equipo_id}/seguimientos/{seguimiento_id}/agregar-todo` | Agregar todas las líneas con stock, idempotente |
| POST | `/equipos/{equipo_id}/seguimientos/{seguimiento_id}/cerrar` | Cerrar y registrar cantidades consumidas + Acta de Consumo |

#### ACTIVIDADES

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/equipos/{equipo_id}/actividades/pendiente` | Seguimiento cerrado más reciente sin actividad |
| POST | `/equipos/{equipo_id}/actividades` | Confirmar actividad (folio, fecha y snapshot los asigna PostgreSQL) |
| GET | `/equipos/{equipo_id}/actividades` | Historial de actividades confirmadas |

#### Referencia de materiales

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/equipos/{equipo_id}/referencia` | Consultar Referencia |
| POST | `/equipos/{equipo_id}/referencia` | Alta masiva 1..50 líneas, todo-o-nada |
| PATCH | `/equipos/{equipo_id}/referencia/{material_id}` | Modificar cantidad semanal |
| DELETE | `/equipos/{equipo_id}/referencia/{material_id}` | Eliminar línea con auditoría |

#### Inventario FO

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/fibra` | Inventario FO unificado |
| POST | `/fibra/carga-inicial` | Carga inicial FO |
| POST | `/fibra/ajuste` | Ajuste de stock FO |
| PATCH | `/fibra/materiales/{material_id}` | Edición de catálogo/stock; `valor_unitario` requiere administrador |
| DELETE | `/fibra/materiales/{material_id}` | Baja física de la fila FO; `motivo` obligatorio si hay stock |

#### Reportes

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/reportes/entrega` | Actas de Entrega; `formato=json\|normal\|extenso`, filtros `equipo_id`, `desde`, `hasta`, `acta_id` |
| GET | `/reportes/consumo` | Actas de Consumo; `formato=json\|normal\|extenso`, mismos filtros |
| GET | `/reportes/actividades` | Actividades; `formato=json\|xlsx`, filtros `equipo_id`, `desde`, `hasta`, `actividad_id` |
| GET | `/reportes/inventario` | Inventario actual por unidad; `equipo_id` obligatorio, `formato=json\|xlsx` |
| GET | `/reportes/referencia` | Referencia semanal por unidad; `equipo_id` obligatorio, `formato=json\|xlsx` |

#### Auditoría

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/auditoria` | Ledger inmutable; filtros `material_id`, `tipo_accion`, `usuario`, `descripcion`; `limit` máximo 500 |

---

## 6. Seguridad, Auditoría y Alcance Actual

### 6.1 Identidad y autorización

- `X-Actor` se valida en forma: 1 a 100 caracteres, al menos un carácter no blanco y sin caracteres de control.
- **La identidad no está autenticada:** no existe login, proveedor de identidad, JWT ni endpoint MFA en la implementación actual. El frontend envía el valor fijo `demo-operador`.
- La autorización es default-deny y se resuelve en el servidor:
  - `actor_almacen_scopes` limita el acceso a secciones de almacén.
  - `administradores` habilita acceso transversal administrativo.
  - Los flujos operativos por unidad (inventario, CONSUMO, ACTIVIDADES, Referencia y configuración) exigen pertenencia a `equipos_integrantes`, salvo administrador.
- La edición de `valor_unitario`, la administración de categorías y la administración de unidades de medida requieren rol administrador.
- CORS usa orígenes explícitos desde `ALLOWED_ORIGINS`; no se admite `*` con credenciales.

### 6.2 Auditoría y telemetría

- `auditoria_eventos` es un ledger append-only; las mutaciones de catálogo, inventario, movimientos, seguimientos, actividades, referencia y ajustes quedan registradas.
- Los triggers de auditoría conservan valores previos y atribuyen el actor mediante la configuración `app.actor`.
- Cada solicitud recibe o propaga `X-Trace-Id`; los logs estructurados registran el ciclo de la petición.
- Las actas y actividades son snapshots inmutables generados por PostgreSQL.

### 6.3 Limitaciones verificadas del estado actual

- No hay autenticación real ni endpoints de MFA/TOTP; solo existen variables de configuración relacionadas.
- Las rutas `/fibra/*` no aplican scopes de almacén; validan actor y, para `valor_unitario`, rol administrador.
- No hay router cliente: la navegación es estado en memoria, sin URLs profundas.
- El listado JSON de Actividades no tiene paginación.
- `backend/db/ddl.sql` es un snapshot de referencia de la cabeza Alembic `0029`; la fuente de verdad es la cadena de migraciones hasta `0030`.

---

## 7. Guía de Instalación y Ejecución Local

### 7.1 Prerrequisitos

- Python **3.12+**
- PostgreSQL **18** (el script local usa por defecto `/usr/lib/postgresql/18/bin`)
- Node.js `^20.19.0 || >=22.12.0` (requisito de Vite 8.3.5) y **pnpm**
- Bash para `backend/scripts/dev-db.sh`

### 7.2 Variables de entorno

Backend:

```bash
cp backend/.env.example backend/.env
```

Configuración mínima:

```env
P2_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/p2
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Variables opcionales: `P2_REPORTES_TZ` (default `America/Mexico_City`), `P2_TRANSFER_APPROVAL_THRESHOLD`, `P2_MFA_ENCRYPTION_KEY`, `P2_MFA_ELEVATION_TTL_SECONDS`, `P2_TOTP_MAX_ATTEMPTS`, `P2_TOTP_WINDOW_SECONDS`, `P2_TOTP_LOCKOUT_SECONDS`.

Frontend:

```bash
cp frontend/.env.example frontend/.env
```

```env
VITE_API_BASE_URL=/api/v1
DEV_API_PROXY_TARGET=http://127.0.0.1:8000
DEV_SERVER_HOST=127.0.0.1
DEV_SERVER_PORT=5173
```

No versionar credenciales reales. `backend/.env` y `frontend/.env` están cubiertos por `.gitignore`.

### 7.3 Base de datos

Opción A — clúster local desechable:

```bash
bash backend/scripts/dev-db.sh
```

El script crea/arranca un clúster PostgreSQL 18 con autenticación `trust` en el puerto `5432` y la base `p2`. Se puede configurar con `PGBIN`, `P2_PGDATA` y `P2_PGPORT`.

Opción B — instancia PostgreSQL propia:

```bash
cd backend
alembic upgrade head
.venv/bin/python scripts/seed_catalogo_oficial.py   # opcional: catálogo oficial de 53 materiales
```

`seed_catalogo_oficial.py` es idempotente y debe ejecutarse desde `backend/` para que `app.config` cargue `.env`.

### 7.4 Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Servicios:

- API: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### 7.5 Frontend

```bash
cd frontend
pnpm install
pnpm dev
```

La consola queda en `http://localhost:5173` y Vite reenvía `/api` a `http://127.0.0.1:8000` según `DEV_API_PROXY_TARGET`.

---

## 8. Pruebas y Calidad

### 8.1 Backend

La suite usa una base aislada `p2_test`: se crea y migra a `alembic upgrade head` al recolectar, y se trunca/resiembra antes de cada prueba. La base de desarrollo `p2` no se modifica.

```bash
cd backend
export P2_ADMIN_DATABASE_URL="postgresql://USER:PASSWORD@127.0.0.1:5432/p2"
export P2_TEST_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/p2_test"

.venv/bin/python -m pytest tests/ -v
.venv/bin/python -m pytest -m critical
.venv/bin/python -m pytest sql_tests/ -v
.venv/bin/python -m mypy app/ tests/
```

`sql_tests/` es una suite SQL independiente que también requiere las dos variables de entorno y aplica las migraciones sobre `p2_test`.

### 8.2 Frontend

```bash
cd frontend
pnpm test
pnpm lint
pnpm build
```

`pnpm test` ejecuta Vitest; `pnpm build` ejecuta `tsc -b && vite build`.

### 8.3 Criterios de verificación

- Contratos HTTP y estado de base de datos verificados por pruebas de integración.
- Tipado estático backend con mypy.
- Tipado y build frontend con TypeScript y Vite.
- Lint frontend con ESLint.
- Validación de la especificación con OpenSpec cuando aplique al cambio.

---

## 9. Gobernanza

- `docs/constitution.md` establece los principios no negociables de arquitectura, integridad, seguridad, atomicidad, auditoría y calidad.
- `openspec/openspec.yaml` es el contrato canónico de arquitectura y API.
- `openspec/specs/` contiene las especificaciones maestras sincronizadas.
- `openspec/changes/` no tiene cambios activos; los paquetes completados se conservan en `openspec/changes/archive/`.
- `.opencode/` contiene los agentes y comandos de apoyo al flujo Spec-Driven Development.

---

## Licencia

**Propietaria — Todos los derechos reservados.**

Copyright (c) 2026 Gerardo Chávez Rodríguez. Todos los derechos reservados.

Este software es propietario y no es software libre ni de dominio público. Gerardo Chávez Rodríguez es el autor y titular exclusivo de todos los derechos económicos y morales sobre el código fuente, binarios, arquitectura, modelos de base de datos (DDL/PL-pgSQL), interfaces y documentación, conforme a la Ley Federal del Derecho de Autor (LFDA) y la Ley Federal de Protección a la Propiedad Industrial (LFPPI) de México.

Queda estrictamente prohibida la copia, reproducción, modificación, explotación comercial, sublicenciamiento, cesión, arrendamiento, comunicación pública, descompilación o ingeniería inversa sin un acuerdo de licencia explícito firmado por el autor. La lógica de negocio y los algoritmos están protegidos como secretos industriales (LFPPI Arts. 82-84). El software se proporciona "AS IS" (tal cual), sin garantías, y la responsabilidad se excluye en la máxima medida permitida por la ley. Ley aplicable: leyes de los Estados Unidos Mexicanos; jurisdicción exclusiva de los tribunales federales de México.

Las copias distribuidas previamente bajo la Licencia MIT permanecen regidas por esa licencia.

Términos completos: [`LICENSE`](LICENSE).
