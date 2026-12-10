// ============================================================================
// CATÁLOGO Y MATERIALES (contrato real /api/v1/catalogo)
// ============================================================================

export interface Categoria {
  id: number
  nombre: string
  is_active: boolean
}

/** Unidad de medida del catálogo (contrato real /api/v1/catalogo/um). */
export interface Ums {
  id: number
  nombre: string
  is_active: boolean
}

export interface Material {
  id_lista: number
  codigo: string | null
  descripcion: string
  categoria_id: number | null
  categoria: string | null
  u_m: string | null
  stock_minimo: number | null
  /** Valor Unitario en MXN (decimal, hasta 3 decimales; RF-2/RF-3). */
  valor_unitario: number
  is_active: boolean
}

/**
 * Respuesta de GET /api/v1/catalogo (contrato real MaterialListOut).
 * `start_index` es el ordinal 1-indexed de la primera fila del rango
 * (REQ-API-006) devuelto por el backend.
 */
export interface MaterialList {
  start_index: number
  materiales: Material[]
}

// ============================================================================
// INVENTARIO Y SECCIONES (contrato real /api/v1/inventario)
// ============================================================================

export interface Seccion {
  almacen_id: number
  nombre: string
  tipo: 'GENERAL' | 'FO'
  is_active: boolean
}

/**
 * Sección candidata a transferencias (contrato real
 * GET /api/v1/inventario/secciones/transferibles). `transferible=false`
 * la excluye como extremo en la UI; la autoridad de la validación sigue
 * siendo el backend.
 */
export interface SeccionTransferible {
  almacen_id: number
  nombre: string
  /** El backend solo emite 'GENERAL' y 'FO'. */
  tipo: 'GENERAL' | 'FO'
  transferible: boolean
}

/**
 * Estado de stock calculado por el servidor (S02, REQ-HEALTH-004;
 * `fn_estado_stock` en PostgreSQL). El frontend solo lo mapea a presentación.
 */
export type EstadoStock = 'CRITICO' | 'BAJO' | 'OPTIMO' | 'SIN_MINIMO'

export interface SeccionStockRow {
  material_id: number
  codigo: string | null
  descripcion: string
  u_m: string | null
  stock_minimo: number | null
  /** Decimal (hasta 3 decimales; RF-6). */
  stock_actual: number
  /** Valor Unitario en MXN del material (RF-3). */
  valor_unitario: number
  alerta_stock: boolean
  estado_stock: EstadoStock
}

/** Fila de inventario con contexto de sección para la UI */
export interface InventoryRow extends SeccionStockRow {
  almacen_id: number
  almacen: string
}

// ============================================================================
// EQUIPOS (FASE 2 — contrato real /api/v1/equipos)
// ============================================================================

export interface Equipo {
  equipo_id: number
  nombre: string
  descripcion: string | null
  is_active: boolean
  integrantes: string[]
}

/**
 * Fila del inventario AUTÓNOMO del equipo (contrato real
 * GET /api/v1/equipos/{equipo_id}/inventario, InventarioEquipoOut;
 * REQ-DOMAIN-001/002). Reemplaza al modelo sparse deprecado
 * (vw_inventario_equipo_completo, CatalogoEquipoRow): SOLO filas físicas
 * con stock real originado en movimientos TEAMS/DEVOL auditados
 * (cero fantasmas de stock 0). `ultimo_movimiento_id` traza el movimiento
 * de origen. Equipo nuevo → [] (200); 404 solo si el equipo no existe.
 *
 * FASE 7 (configuración local): `*_local` son los valores definidos para
 * ESTE equipo (PATCH /equipos/{equipo_id}/inventario/{material_id}); los
 * `*_efectivo` son el valor RESUELTO por el backend (local si existe,
 * heredado del catálogo en caso contrario). La resolución efectiva es
 * autoridad del backend: el frontend solo la refleja.
 */
export interface InventarioEquipoRow {
  equipo_id: number
  material_id: number
  codigo: string | null
  descripcion: string
  u_m: string | null
  stock_minimo: number | null
  stock_actual: number
  /** Valor Unitario en MXN del catálogo; solo lectura en Unidades (RF-3). */
  valor_unitario: number
  alerta_stock: boolean
  estado_stock: EstadoStock
  ultimo_movimiento_id: number | null
  stock_minimo_local: number | null
  categoria_local_id: number | null
  um_local_id: number | null
  stock_minimo_efectivo: number | null
  categoria_efectiva: string | null
  um_efectivo: string | null
}

// ============================================================================
// CONFIGURACIÓN LOCAL DEL INVENTARIO DE EQUIPO
// (contrato real PATCH /api/v1/equipos/{equipo_id}/inventario/{material_id})
// ============================================================================

/**
 * Payload del PATCH de configuración local. Al menos UNO de los tres
 * campos (422 si viene vacío). Un campo omitido conserva su valor previo;
 * enviar `null` para un campo numérico NO es parte del contrato (se usan
 * campos omitidos). La resolución de efectivos (`*_efectivo`) es backend.
 */
export interface EquipoConfigLocalPayload {
  stock_minimo_local?: number
  categoria_local_id?: number
  um_local_id?: number
}

/** Eco del PATCH de configuración local (EquipoConfigLocalOut). */
export interface EquipoConfigLocal {
  equipo_id: number
  material_id: number
  stock_minimo_local: number | null
  categoria_local_id: number | null
  um_local_id: number | null
  updated_at: string
}

// ============================================================================
// SEGUIMIENTOS DE CONSUMO DE EQUIPO (contrato certificado
// /api/v1/equipos/{equipo_id}/seguimientos; openspec.yaml)
// ============================================================================

export type EstadoSeguimiento = 'ABIERTA' | 'CERRADA'

/** Línea de un seguimiento. `cantidad_consumida` la registra el backend al
 *  cierre (NULL mientras está ABIERTA); NUNCA el frontend. */
export interface SeguimientoItem {
  id: number
  material_id: number
  cantidad_tomada: number
  cantidad_consumida: number | null
}

/**
 * Seguimiento (SeguimientoOut: crear/cerrar/detalle). Ciclo de vida
 * ABIERTA → CERRADA: el backend garantiza a lo sumo UNO abierto por equipo.
 */
export interface Seguimiento {
  id: number
  equipo_id: number
  fecha: string
  observaciones: string | null
  usuario: string
  estado: EstadoSeguimiento
  created_at: string
  updated_at: string
  closed_at: string | null
  items: SeguimientoItem[]
}

/** Respuesta de GET /equipos/{equipo_id}/seguimientos (SeguimientoListOut). */
export interface SeguimientoList {
  seguimientos: Seguimiento[]
}

/** POST /equipos/{equipo_id}/seguimientos/{seguimiento_id}/cerrar. */
export interface CerrarSeguimientoPayload {
  consumidos: { material_id: number; cantidad_consumida: number }[]
  observaciones_cierre?: string
}

/** Línea de POST /equipos/{equipo_id}/consumos (ConsumoDirectoItem). */
export interface ConsumoDirectoItemPayload {
  material_id: number
  cantidad_consumida: number
}

/** POST /equipos/{equipo_id}/consumos (ConsumoDirectoCreate): cierre directo de
 *  consumo en UNA transacción. `clave_idempotencia` (1..100) hace seguro el
 *  reintento: la misma clave devuelve el cierre original sin duplicar efectos. */
export interface ConsumoDirectoPayload {
  items: ConsumoDirectoItemPayload[]
  observaciones?: string
  clave_idempotencia: string
}

/** Línea del cierre (FolioMaterialOut): snapshot persistido por PostgreSQL. */
export interface FolioMaterial {
  material_id: number
  codigo: string | null
  descripcion: string
  u_m: string | null
  cantidad_consumida: number
  valor_unitario: number | null
}

/** Respuesta de POST /equipos/{equipo_id}/consumos (ConsumoDirectoOut), 201 o
 *  200 en un reenvío idempotente. `acta_id` identifica el Acta de Consumo. */
export interface ConsumoDirectoResultado {
  folio: string
  folio_num: number
  acta_id: number
  seguimiento_id: number
  equipo_id: number
  fecha_cierre: string
  materiales: FolioMaterial[]
}

// ============================================================================
// ACTIVIDADES POR UNIDAD (0029, paquete 2026-10-actividades-unidad) —
// contrato congelado en T7: openapi.snapshot.json.
// Folio, fecha, materiales y valor unitario los decide PostgreSQL; estos
// tipos solo reflejan lecturas y el payload de confirmación.
// ============================================================================

/** Material consumido dentro del registro (ActividadMaterialOut). */
export interface ActividadMaterial {
  material_id: number
  codigo: string | null
  descripcion: string
  u_m: string | null
  cantidad_consumida: number
  valor_unitario: number
}

/** Actividad registrada sobre un folio (FolioActividadOut). */
export interface FolioActividad {
  actividad_id: number
  /** Folio `R` de la actividad (presentación del backend, p. ej. R0012). */
  folio: string
}

/** Folio de consumo de la Unidad (FolioResumenOut): GET /equipos/{id}/folios,
 *  del más reciente al más antiguo. `actividad: null` = pendiente de actividad.
 *  `fecha` es la fecha local del cierre (YYYY-MM-DD). */
export interface FolioResumen {
  folio: string
  folio_num: number
  seguimiento_id: number
  acta_id: number | null
  fecha_cierre: string
  fecha: string
  actividad: FolioActividad | null
}

/** GET /equipos/{id}/folios/{folio_num} (FolioDetalleOut): líneas ALMACENADAS
 *  del cierre. `valor_unitario: null` = precio histórico no disponible (folio
 *  retroactivo): NO es cero. */
export interface FolioDetalle extends FolioResumen {
  materiales: FolioMaterial[]
}

/** POST /equipos/{equipo_id}/actividades (ActividadCreate). Sin folio ni
 *  fecha: los asigna el backend. `comentarios` debe enviarse `null` cuando
 *  el campo queda vacío (observación T7). */
export interface ActividadCreatePayload {
  seguimiento_id: number
  vehiculo: string
  clientes: string
  direcciones: string
  actividades: string[]
  comentarios?: string | null
}

/** Registro confirmado (ActividadOut). */
export interface Actividad {
  actividad_id: number
  folio: string
  folio_num: number
  seguimiento_id: number
  equipo_id: number
  equipo_nombre: string
  fecha: string
  usuario: string
  vehiculo: string
  clientes: string
  direcciones: string
  actividades: string[]
  comentarios: string | null
  materiales: ActividadMaterial[]
}

/** GET /equipos/{equipo_id}/actividades (ActividadListOut). */
export interface ActividadList {
  items: Actividad[]
  total: number
}

// ============================================================================
// OPERADORES RÁPIDOS DE INVENTARIO (contrato certificado
// POST /api/v1/inventario/sumar-cantidad y /inventario/mover).
// Los payloads (SumarCantidadPayload / MoverMaterialPayload) viven en
// utils/operadorPayload.ts junto a sus constructores puros.
// El stock resultante lo devuelve el SERVIDOR: el cliente nunca lo calcula.
// ============================================================================

export type InventarioContratoOut = 'GENERAL' | 'FO'

/** Respuesta de POST /inventario/sumar-cantidad (SumarCantidadOut). */
export interface SumarCantidadOut {
  destino: InventarioContratoOut
  material_id: number
  stock_nuevo: number
  reenvio_idempotente: boolean
}

/** Respuesta de POST /inventario/mover (MoverMaterialOut). */
export interface MoverMaterialOut {
  material_id: number
  origen: InventarioContratoOut
  destino: InventarioContratoOut
  stock_origen: number
  stock_destino: number
  reenvio_idempotente: boolean
}

// ============================================================================
// ACTAS DE ENTREGA / CONSUMO (contrato certificado ActaOut de
// /api/v1/reportes/entrega y /api/v1/reportes/consumo, formato=json).
// Los números (incl. `cantidad_consumida`) los calcula PostgreSQL; el
// frontend solo los muestra, sin agregar ni recalcular.
// ============================================================================

export type ActaTipo = 'ENTREGA' | 'CONSUMO'

export interface ActaItem {
  material_id: number
  codigo: string | null
  descripcion: string
  categoria: string | null
  u_m: string | null
  /** ENTREGA: cantidad entregada al equipo. */
  cantidad: number | null
  /** CONSUMO: tomada / consumida. */
  cantidad_tomada: number | null
  cantidad_consumida: number | null
  /** ENTREGA multi-origen: sección de origen de la línea. */
  origen_almacen_id?: number | null
  origen_nombre?: string | null
}

export interface Acta {
  acta_id: number
  tipo: ActaTipo
  movimiento_id: number | null
  seguimiento_id: number | null
  equipo_id: number | null
  equipo_nombre: string | null
  usuario: string | null
  observaciones: string | null
  fecha: string
  items: ActaItem[]
}

/** Respuesta JSON de GET /reportes/entrega|consumo (ActaListOut). */
export interface ActaList {
  actas: Acta[]
}

/** Filtros de GET /reportes/entrega|consumo (todos opcionales). El parámetro
 *  `formato` lo fija el servicio (json | normal | extenso). */
export interface ReporteParams {
  equipo_id?: number
  desde?: string
  hasta?: string
  /** Exporta/consulta un acta individual. */
  acta_id?: number
}

/** Filtros del reporte de actividades (GET /reportes/actividades). */
export interface ReporteActividadesParams {
  equipo_id?: number
  desde?: string
  hasta?: string
  /** Exporta/consulta una operación individual (folio). */
  actividad_id?: number
}

/** Formatos XLSX descargables (plantillas corporativas Normal / Extenso). */
export type FormatoXlsx = 'normal' | 'extenso'

// ----------------------------------------------------------------------------
// REPORTES DE INVENTARIO Y REFERENCIA POR UNIDAD — contrato congelado en T8
// (openapi.snapshot.json del paquete 2026-10-28-reportes-inventario-referencia)
//   GET /api/v1/reportes/inventario?equipo_id=N&formato=json|xlsx
//   GET /api/v1/reportes/referencia?equipo_id=N&formato=json|xlsx
// ----------------------------------------------------------------------------

/** Acta por Unidad: INVENTARIO (stock actual) o REFERENCIA (cantidad semanal). */
export type ReporteUnidadTipo = 'inventario' | 'referencia'

/** Línea del reporte (espejo de `LineaReporteUnidadOut`). Solo CANTIDAD, U.M. y
 *  DESCRIPCIÓN se muestran: no existe columna de categoría (RF-5).
 *  `cantidad` es decimal (hasta 3 decimales). */
export interface LineaReporteUnidad {
  material_id: number
  cantidad: number
  u_m: string | null
  descripcion: string
}

/** Respuesta JSON de GET /reportes/inventario|referencia (`ReporteUnidadOut`).
 *  `fecha` es AAAA-MM-DD (zona de negocio); las líneas llegan ya ordenadas por
 *  el backend (descripcion, material_id) y el frontend NO las reordena. */
export interface ReporteUnidad {
  equipo_id: number
  equipo_nombre: string
  fecha: string
  lineas: LineaReporteUnidad[]
}

// ============================================================================
// INVENTARIO FO — inventario único por material (contrato real /api/v1/fibra;
// RF-1, RF-3, RF-6). Sin módulos ni subapartados.
// ============================================================================

/** Fila del Inventario FO con esquema estándar (CÓDIGO, DESCRIPCIÓN, U.M.,
 *  STOCK ACTUAL, VALOR UNITARIO, STOCK MÍNIMO, ALERTA STOCK). Espejo de
 *  `FibraStockOut`. */
export interface FibraStockRow {
  material_id: number
  codigo: string | null
  descripcion: string
  u_m: string | null
  stock_minimo: number | null
  /** Decimal (hasta 3 decimales). */
  stock_actual: number
  valor_unitario: number
  alerta_stock: boolean
  estado_stock: EstadoStock
}

/** POST /api/v1/fibra/carga-inicial — alta única e idempotente.
 *  `cantidad` >= 0 (hasta 3 decimales); `motivo` opcional. Sin `modulo`
 *  (enviarlo es 422). */
export interface FibraCargaInicialPayload {
  material_id: number
  cantidad: number
  motivo?: string
}

/** POST /api/v1/fibra/ajuste — ajuste administrativo.
 *  `nuevo_stock` >= 0 (hasta 3 decimales); `motivo` OPCIONAL. */
export interface FibraAjustePayload {
  material_id: number
  nuevo_stock: number
  motivo?: string | null
}

/** Eco mínimo de una operación FO (FibraOperacionOut). */
export interface FibraOperacionOut {
  material_id: number
}

/**
 * PATCH /api/v1/fibra/materiales/{material_id} — edición FO. Espejo de
 * `FibraMaterialUpdateRequest`: `stock_actual` SOLO si el operador cambió el
 * valor registrado; `valor_unitario` SOLO si lo cambió un administrador
 * (RF-8: su presencia exige rol admin, 403 en caso contrario). `null`
 * explícito en `valor_unitario` es no-op. El frontend NUNCA envía el
 * diferencial: el delta, el bloqueo FOR UPDATE y la auditoría los calcula
 * PostgreSQL.
 */
export interface FibraMaterialUpdatePayload {
  descripcion?: string | null
  codigo?: string | null
  categoria_id?: number | null
  nueva_categoria?: string | null
  u_m?: string | null
  stock_minimo?: number | null
  stock_actual?: number
  valor_unitario?: number
  motivo?: string | null
}

/**
 * Respuesta del PATCH FO (FibraMaterialOut): material materializado tras
 * la edición — catálogo maestro + inventario FO + categoría resuelta.
 */
export interface FibraMaterialOut {
  material_id: number
  codigo: string | null
  descripcion: string
  u_m: string | null
  stock_minimo: number | null
  stock_actual: number
  valor_unitario: number
  alerta_stock: boolean
  estado_stock: EstadoStock
  categoria: string | null
  categoria_id: number | null
}

/**
 * Fila editable inicial del FibraMaterialForm (REQ-CATFO-001): campos de
 * catálogo de la fila FO seleccionada + categoría resuelta con el join de
 * presentación `['catalogo']` (patrón SeccionGeneral).
 */
export interface FibraMaterialRowEditable {
  material_id: number
  codigo: string | null
  descripcion: string
  u_m: string | null
  stock_minimo: number | null
  valor_unitario: number
  categoria_id: number | null
  categoria: string | null
}

// ============================================================================
// KPIs (sin endpoint /kpis — agregación visual en FASE 1)
// ============================================================================

export interface Kpis {
  total_materiales: number
  stock_total: number
  alertas_stock: number
  transferencias_hoy: number
}

/**
 * Respuesta de GET /api/v1/inventario/resumen-general (ResumenGeneralOut;
 * RF-4/RF-8). `valor_total` lo calcula PostgreSQL (`fn_valor_total_inventario`,
 * General + Inventario FO): React nunca lo recalcula. Moneda fija `MXN`.
 */
export interface ResumenGeneral {
  valor_total: number
  moneda: 'MXN'
}

// ============================================================================
// MOVIMIENTOS (FASE 3 — contrato real /api/v1/movimientos)
// ============================================================================

export type TipoMovimiento = 'TEAMS' | 'DEVOL'
export type EstadoMovimiento = 'BORRADOR' | 'CONFIRMADO' | 'CANCELADO'

export interface DetalleMovimiento {
  material_id: number
  cantidad: number
  /** TEAMS multi-origen: sección de origen de la línea (General o FO). La
   *  cabecera trae el origen común o null si el carrito es mixto. */
  origen_almacen_id?: number | null
}

export interface Movimiento {
  id: number
  tipo_movimiento: TipoMovimiento
  estado: EstadoMovimiento
  usuario: string
  origen_almacen_id: number | null
  destino_almacen_id: number | null
  origen_equipo_id: number | null
  destino_equipo_id: number | null
  observaciones: string | null
  detalle: DetalleMovimiento[]
}

export const ESTADOS_MOVIMIENTO: Record<EstadoMovimiento, string> = {
  BORRADOR: 'Borrador',
  CONFIRMADO: 'Confirmado',
  CANCELADO: 'Cancelado',
}

/** Texto VISIBLE de cada tipo de movimiento (nomenclatura oficial). El valor
 *  técnico del contrato (`TEAMS` | `DEVOL`) NO cambia: solo se rotula. */
export const TIPOS_MOVIMIENTO: Record<TipoMovimiento, string> = {
  TEAMS: 'TRANSF',
  DEVOL: 'DEVOL',
}

/** Única fuente del texto visible de un tipo de movimiento. */
export function etiquetaTipoMovimiento(tipo: TipoMovimiento): string {
  return TIPOS_MOVIMIENTO[tipo]
}

/** Línea de carrito temporal (UX). cantidad_transferir/cantidad_devolver
 *  son campos SOLO del carrito; el payload real usa material_id + cantidad. */
export interface CartLine {
  material_id: number
  codigo: string | null
  descripcion: string
  u_m: string | null
  stock_disponible: number
  /** TEAMS: sección desde la que se agregó la línea (su origen real). */
  origen_almacen_id?: number | null
  cantidad_transferir?: number
  cantidad_devolver?: number
}

// ============================================================================
// AUDITORÍA (contrato real /api/v1/auditoria)
// ============================================================================

export interface EventoAuditoria {
  id: number
  usuario: string | null
  tipo_accion: string
  material_id: number | null
  equipo_origen_id: number | null
  equipo_destino_id: number | null
  almacen_origen_id: number | null
  almacen_destino_id: number | null
  cantidad: number | null
  resultado: string | null
  detalles: Record<string, unknown> | null
  created_at: string
  /** LEFT JOIN al catálogo SIN filtro is_active (REQ-API-008):
   *  el historial queda íntegro aunque el material esté inactivo. */
  descripcion: string | null
  codigo: string | null
  categoria: string | null
  estado_activo: boolean | null
}

export const TIPOS_ACCION_AUDITORIA: Record<string, string> = {
  MATERIAL_MODIFICADO: 'Material modificado',
  TEAMS_TRANSFERENCIA: 'TRANSF — transferencia',
  DEVOL_DEVOLUCION: 'DEVOL — devolución',
  MOVIMIENTO_CANCELADO: 'Movimiento cancelado',
  STOCK_INICIAL: 'Carga inicial de stock',
  AJUSTE_INVENTARIO: 'Ajuste de inventario',
  STOCK_INICIAL_FO: 'Carga inicial FO',
  AJUSTE_INVENTARIO_FO: 'Ajuste de inventario FO',
  // 0028 (E-1): rastro de la purga única del legado FO.
  PURGA_LEGACY_FO: 'Purga del legado FO',
  ELIMINACION_FO: 'Eliminación de inventario FO',
  // Cambio 2026-10-01-reportes-consumo-management (REQ-P2-INV-006 / CON-001).
  SUMA_CANTIDAD: '+Cantidad — suma directa',
  MOVIMIENTO_INVENTARIO: 'Mover — movimiento entre inventarios',
  AGREGAR_TODO: 'Seguimiento — agregar todo',
  SEGUIMIENTO_CREADO: 'Seguimiento creado',
  SEGUIMIENTO_CERRADO: 'Seguimiento cerrado',
  ACTA_ENTREGA_GENERADA: 'Acta de Entrega generada',
  ACTA_CONSUMO_GENERADA: 'Acta de Consumo generada',
  // 0029: registro documental de actividades por Unidad.
  ACTIVIDAD_CONFIRMADA: 'Actividad confirmada',
  // Eventos HISTÓRICOS del flujo anterior. El ledger es inmutable (no se
  // actualizan filas): el mapeo se hace SOLO en lectura para que la UI no
  // muestre la nomenclatura legacy (REQ-P2-CON-001).
  DESPLIEGUE_CREADO: 'Seguimiento creado (histórico)',
  DESPLIEGUE_CERRADO: 'Seguimiento cerrado (histórico)',
}

// ============================================================================
// CONSTANTES DEL DOMINIO
// ============================================================================

/** Unidades de medida soportadas (FASE 1 — coincide con backend SUPPORTED_UNITS) */
export const UNIDADES = [
  'PZ',
  'LT',
  'CARRETE (1 KM)',
  'METRO (M)',
  'CARRETE (5 KM)',
  'BOLSA (500 PZ)',
  'PAQUETE (100 PZ)',
  'ROLLO',
  'EQUIPO',
  'UNIDAD',
] as const

// ============================================================================
// NAVEGACIÓN (UI)
// ============================================================================

export interface NavigationTarget {
  page: string
  sub?: string
  /** Pre-filtro opcional por equipo al abrir Reportes (evita exportar actas
   *  de otro equipo por accidente tras una entrega/cierre). */
  equipoId?: number
  /** Folio de Actividades a preseleccionar en Reportes > Actividades (REQ-REP-015). */
  actividadId?: number
}

// ============================================================================
// REFERENCIA DE MATERIALES POR UNIDAD (0030, paquete
// 2026-10-referencia-materiales-unidades) — contrato CONGELADO en T7:
// openapi.snapshot.json (sha256 93eb4b0050b75892a6ca8c55c78e483458517d3d87f9c1a7a64abd7d0b966259).
// Espejo ESTRICTO del contrato: no agregar ni renombrar campos.
// ============================================================================

/**
 * Línea listada (ReferenciaLineaOut; REQ-REF-005). Solo lectura: `codigo` y
 * `descripcion` se leen del catálogo EN VIVO en cada consulta y `u_m` es la
 * U.M. EFECTIVA de la Unidad (la local de `equipo_material_config` o, si no
 * hay, la del catálogo) resuelta por el backend; el frontend solo la refleja.
 */
export interface ReferenciaLinea {
  material_id: number
  codigo: string | null
  descripcion: string
  u_m: string | null
  cantidad_semanal: number
}

/** Listado `{items, total}` (ReferenciaListOut). `total` cuenta solo los
 *  ítems listados; las líneas con material inactivo se conservan pero no se
 *  listan. El POST responde con las líneas creadas y `total` = creadas. */
export interface ReferenciaList {
  items: ReferenciaLinea[]
  total: number
}

/** Línea de alta (ReferenciaLineaCreate): material activo del catálogo y su
 *  Cantidad Semanal (> 0, hasta 12 dígitos en total y 3 decimales). El origen
 *  de la interfaz (Inventario General / Inventario FO) NO forma parte del
 *  contrato. */
export interface ReferenciaLineaCreate {
  material_id: number
  cantidad_semanal: number
}

/** Alta masiva todo-o-nada (ReferenciaCreate; REQ-REF-006): de 1 a 50 líneas
 *  (límite defensivo del paquete). Si una línea es inválida, no se crea
 *  ninguna. */
export interface ReferenciaCreatePayload {
  lineas: ReferenciaLineaCreate[]
}

/** Modificación de una línea (ReferenciaUpdate; REQ-REF-008): SOLO la
 *  Cantidad Semanal (> 0, hasta 3 decimales). No permite cambiar el
 *  material. */
export interface ReferenciaUpdatePayload {
  cantidad_semanal: number
}
