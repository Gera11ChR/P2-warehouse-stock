# Verification — Paridad de Reportes Inventario / Referencia y corrección de actas

Fase 8 (Validación y Auditoría), T13. Paquete `2026-10-30-reportes-inventario-referencia-paridad`.

> **Alcance de las aprobaciones:** los dictámenes de `@auditor`, `@qa-agent`,
> `@tester` y `@arq-reviewer` los emitió el Agente Orquestador asumiendo cada
> rol (`.agents.md` §5), con las mismas fuentes y herramientas. No son
> revisiones de personas ni de procesos independientes. La verificación humana
> sigue disponible antes de producción.

## 1. Evidencia de ejecución (`@qa-agent`)

| Control | Resultado |
|---|---|
| `pytest` backend completo | **768 passed**, 0 fallos |
| `mypy app` | 0 issues en 64 archivos |
| OpenAPI vivo vs snapshot vigente | **idéntico (`cmp`, exit 0)** contra `openspec/changes/archive/2026-10-28-reportes-inventario-referencia/openapi.snapshot.json` |
| `vitest run` frontend | **72 archivos / 798 tests**, 0 fallos |
| `eslint . --max-warnings 0` | 0 errores, 0 avisos |
| `pnpm run build` (`tsc -b` + `vite build`) | 0 errores, 0 avisos (2239 módulos) |
| `openspec validate 2026-10-30-reportes-inventario-referencia-paridad --strict` | **válido, exit 0** |
| `openspec validate --specs --strict` (global) | **1 passed / 2 failed — 28 warnings preexistentes** (ver §4) |

Notas de ejecución:
- El CLI de OpenSpec no está en PATH; se invocó de forma aislada con
  `npx --package @fission-ai/openspec@1.16.0` y caché en `/tmp/opencode`, sin
  instalar nada en el proyecto ni crear lockfiles.
- En corridas con la máquina muy cargada (load ~9) se observaron timeouts
  intermitentes en 5 tests ajenos (`ActividadesFormulario`,
  `ActividadesPanel`, `Transferencias`, `OperadoresRapidosFlujo`); esos 4
  archivos pasan 54/54 aislados y las corridas completas posteriores fueron
  100 % verdes. No se modificó ningún test ajeno ni sus timeouts.
- Las plantillas corporativas XLSX no fueron modificadas por el paquete
  (`git status --short backend/app/templates` vacío); las mutaciones de RF-5
  se hicieron solo sobre copias temporales.

## 2. Matriz RF → verificación (`@tester`, §7.1)

Archivos: `P` = `backend/tests/test_plantilla_reporte.py`,
`C` = `backend/tests/test_plantilla_reporte_contrato.py`,
`R` = `backend/tests/test_reportes.py`,
`U` = `backend/tests/test_reportes_unidad.py`,
`PU` = `backend/tests/test_plantilla_reporte_unidad.py`,
`S` = `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx`,
`T` = `frontend/src/components/__tests__/ReportesInventarioTab.test.tsx`,
`D` = `frontend/src/components/__tests__/ReporteDocumentoSelector.test.tsx`,
`B` = `frontend/src/components/__tests__/ReporteUnidadExportButtons.test.tsx`,
`V` = `frontend/src/components/__tests__/ReporteSubseccionUnidadVacia.test.tsx`.
Detalle ampliado en `traceability.md`.

| RF / alias | Verificación que pasa |
|---|---|
| RF-1 `[REQ-REPACTA-001]` | `P::test_inyeccion_sobre_plantilla_conserva_estilo_merges_y_logo`, golden `test_RF_1_RF_2_RF_3_RF_4_golden_limites_...`; `R::test_REQ_P2_REP_002_entrega_xlsx_sobre_plantilla_corporativa`; `C` (4 plantillas) |
| RF-2 `[REQ-REPACTA-002]` | `P` fecha `A6` Normal / `A5` Extenso y celda obsoleta vacía; `R::test_REQ_P2_REP_004_consumo_xlsx_titulo_y_cantidad_consumida`; `C` |
| RF-3 `[REQ-REPACTA-003]` | `P::test_acta_de_consumo_ajusta_el_titulo` (A2 Normal / B2 Extenso, ENTREGA intacto); golden ENTREGA+CONSUMO; `C` |
| RF-4 `[REQ-REPACTA-004]` | `P::test_desborde_inserta_filas_y_desplaza_firmas_merges_y_logo`; golden Normal 0/3/16/17/40 y Extenso 0/3/20/21/40 (merges, alturas, logo, bloques inferiores) |
| RF-5 `[REQ-REPACTA-005]` | `C::test_RF_5_contrato_plantillas_encabezado_fecha_titulo_e_inyeccion` (4 plantillas) **+** `C::test_RF_5_detecta_edicion_manual_de_celda_protegida` (8 mutaciones título/fecha) |
| RF-6 `[REQ-REPINV-016]` | `T::es la cuarta pestaña, tras Actividades` → `['Entrega','Consumo','Actividades','Inventario']` |
| RF-7 `[REQ-REPINV-017]` | `T::al abrirla: Unidad y Documento (Inventario) sin Desde/Hasta/Acta…`; `D` (opciones, valor por defecto, teclado, slot); `V` (prop `textoUnidadVacia` retrocompatible) |
| RF-8 `[REQ-REPINV-018]` | `S::por defecto Documento = Inventario…` y `S::cambiar a Referencia consulta REF…`; `U::test_lineas_inventario_orden_filtro_y_um_efectiva`, `U::test_lineas_referencia_cantidad_semanal_y_orden` |
| RF-9 `[REQ-REPINV-019]` | `S` descargas INV y REF con un único botón; `B` (etiqueta dinámica, `onExport`, `aria-busy`); `T::el botón único descarga INV y, tras elegir Documento = Referencia, REF…` |
| RF-10 `[REQ-REPINV-020]` | `S` sin Unidad / carga / vacío / error 403 y error de Referencia (motivo visible + `aria-describedby`); `B::describedBy…`; `T` (sin Unidad, Referencia vacía) |
| RF-11 `[REQ-REPINV-021]` | `S::Referencia vacía (RF-11)…` y `T::RF-10/RF-11: Referencia vacía…` con el texto exacto «La Referencia de la Unidad está vacía; no hay nada que exportar» y sin descarga; `U::test_api_404_sin_lineas_solo_en_xlsx` |
| RF-12 `[REQ-REPINV-022]` | `S` cambio de Unidad y de Documento (aviso anterior no persiste) **+** cambio con descarga en vuelo (INV→REF y Unidad 5→6) y descarga antigua fallida sin alerta bajo la nueva selección |

**Cobertura: 12/12 requisitos con al menos una verificación automatizada.**

## 3. Informe de drift (`@auditor` + correcciones de T13)

**Deriva funcional: ninguna.** El paquete no toca DDL, migraciones, Stored
Functions, ledger, saldos ni contratos de API; `_desplazar_filas` quedó intacto;
la sanitización anti-fórmula sigue activa; no se detectó código muerto nuevo.

Hallazgos detectados durante T13 y su resolución:

1. **RF-5 (crítico, resuelto):** el contrato original comparaba el título/fecha
   generados con el valor de la propia plantilla mutable, así que una edición
   manual de esas celdas no se detectaba. Corrección: expectativas fijas
   aprobadas por plantilla (`titulo_plantilla`, `fecha_plantilla`) verificadas
   contra la plantilla fuente, más una prueba de mutación parametrizada
   (4 plantillas × título/fecha) que altera una celda protegida en copias
   temporales y exige la violación. `@qa-agent` reprodujo la falsabilidad de
   forma independiente: el contrato falla al mutar `normal!A2`.
2. **RF-11 (medio, resuelto):** el texto de la UI llevaba un punto final no
   presente en el literal aprobado. Alineados componente y tests con
   «La Referencia de la Unidad está vacía; no hay nada que exportar».
3. **Gobernanza (resuelto):** el paquete no tenía delta OpenSpec. Se creó
   `specs/003_inventory_dashboard/spec.md` con 12 requisitos
   (`REQ-REPACTA-001..005`, `REQ-REPINV-016..022`), ADDED-only y con escenarios;
   `openspec validate <paquete> --strict` pasa.
4. **Documental (resuelto):** comentario obsoleto de `Reportes.tsx` actualizado
   al modelo Documento + botón único; `proposal.md` y `.openspec.yaml`
   actualizados al cierre.

**Observaciones aceptadas / fuera de alcance:**
- H-1 (baja, preexistente): `plantilla_reporte.py` (actas) no elimina
  caracteres de control ilegales con `ILLEGAL_CHARACTERS_RE` como sí hacen
  Unidad/Actividades. Sin cambios en este paquete (plan §4: sanitización sin
  cambios); candidato a paquete futuro.
- `ReportesInventarioTab.test.tsx` conserva en sus `describe` las etiquetas
  históricas RF-14/RF-15 del paquete anterior (trazabilidad documental, sin
  efecto funcional).

## 4. Salvedad del gate global §7.2.3 (deuda preexistente, no de este paquete)

`openspec validate --specs --strict` devuelve **1 passed / 2 failed** con **28
warnings** del tipo «Requirement text is very long (>500 characters)»:

- `openspec/specs/001_core_logistics/spec.md`: **7** (requirements[6], [7], [8],
  [10], [12], [13], [14]).
- `openspec/specs/003_inventory_dashboard/spec.md`: **21** (requirements[13],
  [31], [50], [51], [52], [55], [56], [58], [59], [60], [61], [70], [71], [72],
  [73], [75], [76], [77], [78], [79], [80]).
- `openspec/specs/002_stock_transfer/spec.md`: sin warnings.

Comprobaciones:
- El recuento es **idéntico antes y después de promover** los 12 requisitos del
  paquete a `003_inventory_dashboard` (que pasa de 84 a 96 requisitos); los
  nuevos requisitos ocupan los índices 84–95 y el índice máximo con warning es
  80. **Ningún warning pertenece a `REQ-REPACTA-*` ni a `REQ-REPINV-016..022`**:
  el paquete introduce **cero deuda nueva** en las specs maestras.
- La deuda es la misma que ya se documentó como salvedad en el paquete
  `2026-10-28-reportes-inventario-referencia` (§1 de su `verification.md`).

**Decisión (consulta prevista en `plan.md` §6):** el usuario fue consultado con
el estado exacto del gate y con el dictamen negativo de `@arq-reviewer`, y
decidió **archivar con salvedad documentada**. La deuda de requisitos largos de
las specs maestras queda como **deuda a resolver en un paquete aparte de
saneamiento de especificaciones** (preservando IDs y semántica), no como
renuncia a §7.2.3 para trabajo futuro.

## 5. Dictámenes de Fase 8

- **`@auditor`:** sin deriva funcional en RF-1..RF-12; bloqueos iniciales de
  gobernanza (ausencia de delta) resueltos. Observaciones documentales cerradas.
- **`@tester`:** delta OpenSpec válido (12 requisitos con escenarios) y matriz
  RF → prueba completa (`traceability.md`).
- **`@qa-agent`:** **PASS**. 12/12 requisitos conformes; hallazgos RF-5 y RF-11
  cerrados con evidencia (contrato 12/12, mutación falsable, texto exacto);
  suites backend 768 y frontend 798 verdes; OpenAPI idéntico; lint/build limpios;
  deuda global sin cambios atribuibles al paquete.
- **`@arq-reviewer`:** **NO CONFORME para archivar con salvedad**, por §7.2.3 /
  §8.2 (el gate global no pasa). No identificó ningún otro bloqueo
  arquitectónico: el delta es de solo lectura, sin deriva contractual, con
  invariantes §2/§3/§5 intactos. Su posición queda registrada; requiere el
  paquete de saneamiento de specs para el gate global verde.
- **Usuario:** tras la consulta, autoriza el archivado con la salvedad
  documentada en §4.

## 6. Promoción y archivado

- Los 12 requisitos (`REQ-REPACTA-001..005`, `REQ-REPINV-016..022`) se añadieron
  a `openspec/specs/003_inventory_dashboard/spec.md` (promoción ADDED-only; no
  se modificó ningún requisito previo).
- `openspec/openspec.yaml` documenta desde T6 la geometría y el mapeo
  corregidos en `domain_rules.official_reports.plantillas`.
- Paquete movido a `openspec/changes/archive/2026-10-30-reportes-inventario-referencia-paridad/`.
  No se añadieron enlaces al paquete en `.agents.md` (`.agents.md` §2).
- Sin commits: el árbol queda listo para el commit de revisión del humano.
