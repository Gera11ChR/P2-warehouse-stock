# Verification — Reportes de Inventario y Referencia (XLSX)

Fase 8 (Validación y Auditoría), T13. Evidencia recogida el 2026-10-28.

> **Alcance de las "aprobaciones":** los dictámenes de `@tester`, `@arq-reviewer`,
> `@auditor` y `@qa-agent` los emitió el Agente Orquestador asumiendo cada rol
> (`.agents.md` §5), con las mismas fuentes y herramientas. No son revisiones de
> personas ni de procesos independientes; la verificación independiente humana
> sigue disponible antes de producción.

## 1. Evidencia de ejecución (`@qa-agent`)

| Control | Resultado |
|---|---|
| `pytest` backend completo | **746 passed**, 0 fallos |
| `mypy app` | 0 issues en 64 archivos |
| OpenAPI vivo vs `openapi.snapshot.json` | idéntico (`cmp`): contrato estable |
| `vitest run` frontend | **779 passed** en 70 archivos |
| `eslint . --max-warnings 0` | 0 errores, 0 avisos |
| `npm run build` (`tsc -b` + `vite build`) | 0 errores, 0 warnings |
| `openspec validate 2026-10-28-reportes-inventario-referencia --strict` | válido, 0 violaciones |

**Salvedad conocida (no causada por este paquete):**
- `openspec validate --specs --strict` (global) falla en las specs maestras
  legacy `001_core_logistics` y `003_inventory_dashboard`. Este paquete no
  modifica `openspec/specs/` (`skip_specs: true`). No se investigó el detalle de
  esos errores. Constitución §7.2.4 pide 0 violaciones en ese comando: queda
  como **deuda a resolver en un paquete aparte**.
- La suite de `vitest` mostró 2 timeouts (`ActividadesPanel`, `Transferencias`)
  en una ejecución con la máquina cargada (load ~10); 3 de 3 aisladas y 4 de 4
  suites completas posteriores pasaron. No se comparó contra una línea base sin
  este paquete.

## 2. Matriz RF → verificación (`@tester`, §7.1)

Archivos: `B` = `backend/tests/test_reportes_unidad.py`, `P` =
`backend/tests/test_plantilla_reporte_unidad.py`, `E` =
`backend/tests/test_esquemas.py` (`TestReporteUnidadEsquemas`),
`F` = `frontend/src/**/__tests__/`.

| RF | Verificación |
|---|---|
| RF-1 plantilla, nunca desde cero | P `test_las_plantillas_corporativas_no_se_modifican`, `test_inyeccion_sobre_plantilla_conserva_estilo_merges_y_logo`, `test_tipo_desconocido_no_toca_el_sistema_de_archivos` |
| RF-2 INV: activos, stock > 0, U.M. efectiva | B `test_lineas_inventario_orden_filtro_y_um_efectiva`, `…_unidad_vacia…`, `…_no_incluye_stock_del_almacen` |
| RF-3 REF: cantidad semanal, activos | B `test_lineas_referencia_cantidad_semanal_y_orden` |
| RF-4 fecha en `A6` con `REPORTES_TZ` | P `test_inyeccion_…` (A6); B `test_api_fecha_del_documento_usa_reportes_tz[x2]`, `test_api_zonas_extremas_dan_fechas_distintas` *(brecha cerrada en T13)* |
| RF-5 solo CANT./U.M./DESCRIPCION, sin categoría | E `test_linea_rechaza_columna_categoria`; P `test_inyeccion_…`; B `test_api_json_y_xlsx_mismas_lineas_mismo_orden`; F `ReporteInventarioTable.test` |
| RF-6 desborde: filas, merges, desplazamiento | P `test_desborde_inserta_filas_y_desplaza_separador_y_firmas[x6]`, `test_filas_no_usadas_conservan_estilo_de_plantilla` |
| RF-7 json = xlsx en líneas y orden | B `test_api_json_y_xlsx_mismas_lineas_mismo_orden[x2]`; E `test_salida_*` |
| RF-8 422/404/403 y precedencia | B `test_api_x_actor_ausente_o_invalido_422`, `test_api_422_validacion_de_parametros`, `test_api_404_unidad_inexistente`, `test_api_404_unidad_inactiva`, `test_api_403_actor_ajeno_y_precedencia_404_antes_403`, `test_api_administrador_transversal`; E `test_filtros_*` |
| RF-9 xlsx sin líneas → 404 | B `test_api_404_sin_lineas_solo_en_xlsx` |
| RF-10 > 1000 líneas → 422 | B `test_api_limite_1000_lineas_422`; P `test_1000_lineas_generan_libro_valido`, `test_limite_de_lineas_se_rechaza_…` |
| RF-11 sanitización | P `test_celda_maliciosa_se_escribe_como_texto_no_como_formula[x4]`, `test_caracteres_de_control_eliminados`, `test_texto_normal_no_se_modifica` |
| RF-12 solo lectura, Decimal | B `test_consultas_no_escriben_nada`, `test_api_ciclo_completo_no_escribe_nada` (12 tablas incl. auditoría); P `test_cantidad_decimal_transportada_sin_redondeo`; E `test_salida_serializa_cantidad_como_numero` |
| RF-13 nombre de archivo y `no-store` | B `test_api_cabeceras_de_descarga[x2]` |
| RF-14 pestaña INVENTARIO | F `ReportesInventarioTab.test` (orden, vista, `initialSub`, Unidad compartida), `ReporteInventarioSeccion.test`, `ReporteInventarioTable.test`, `ReporteSubseccionFechas.test` |
| RF-15 botones, motivos, `aria-*`, feedback | F `ReporteUnidadExportButtons.test`, `ReporteUnidadExportFeedback.test`, `ReporteInventarioSeccion.test` (motivos, bloqueo conjunto, errores 404/422/403, reinicio), `useReporteUnidad.test`, `reportesUnidad.test` |
| Contrato OpenAPI (RF-2/3/7/8) | B `test_t8_contrato_openapi_congelado`; `openapi.snapshot.json` |
| Log estructurado (§6.1, plan §4) | B `test_t8_log_estructurado_con_correlacion[x2]` |

**Casos límite de `spec.md` sin prueba automática:** descripciones largas sin
ajuste de línea (documental: se deja igual que la plantilla) y cambio de Unidad
durante una descarga en curso (comportamiento observado: la descarga termina y su
aviso de éxito queda visible; no hay requisito que lo prohíba).

## 3. Informe de drift (`@auditor`)

**Deriva detectada y resuelta (artefactos enmendados antes que el código, §1.3):**
1. `spec.md` RF-8 / `plan.md` §3 / `tasks.md` T7: RF-8 decía 401 para credenciales
   inválidas; la plataforma responde **422** al `X-Actor` ausente/inválido
   (seguridad RF-3). Enmendados en T7.
2. `tasks.md` T8: criterio acotado a la validación del paquete (decisión del usuario).
3. `spec.md` "Criterios de finalización": mismo ajuste que (2); alineado en T13.
4. `plan.md` §4 pedía log estructurado con correlación y el router no lo emitía:
   **código corregido en T8** (`emit_log`).

**Sin deriva:** rutas, nombres de archivo, DTOs, geometría de plantillas
(datos 10–25, fila de estilo 10, separador 26, firmas 27, fecha `A6`), columnas
`A` / `B:D` / `E`, límite 1000, orden `descripcion, material_id`.

**Observaciones (sin acción: no hay tarea aprobada para tocarlas):**
- `plantilla_reporte.desplazar_filas` (público, T1) no tiene llamadores:
  `insertar_filas_de_datos` usa la versión privada. Existe por plan D-3.
- `TipoReporteUnidad` está declarado en `plantilla_reporte_unidad` y en el
  router (duplicación menor).
- `Geometria.celda_titulo` se fija a `E4` pero el servicio nunca toca el título.
- `openapi.snapshot.json` pesa ~220 KB porque congela la API completa, no solo
  los dos endpoints.

**Código muerto introducido por el paquete:** ninguno confirmado (las
observaciones anteriores son API pública prevista por el plan, no código
inalcanzable).

## 4. Dictamen constitucional (`@arq-reviewer`)

| Cláusula | Resultado |
|---|---|
| §1.1 cambio trazable | Paquete con `proposal.md`, `spec.md`, `plan.md`, `tasks.md` aprobados antes del código. |
| §1.4/§1.5 EARS e identificadores | RF-1..RF-15 con alias `[REQ-REPINV-NNN]`. |
| §2.1, §2.3, §2.4 saldo, serialización, ledger | Intactos: paquete 100% de lectura; snapshot de 12 tablas idéntico antes/después. |
| §3.1, §3.2 default-deny y alcance por Unidad | `assert_equipo_access`; 404 antes que 403; administrador transversal. |
| §3.5 inyección de payload | `extra="forbid"`, rango INT4, `formato` enumerado, sanitización de Excel. |
| §4 atomicidad, §5.3 bulk | No aplican (sin escrituras ni cargas masivas). |
| §6.1 telemetría | Log estructurado con `trace_id`, actor, Unidad y nº de líneas. |
| §6.2 auditoría | No aplica: sin mutaciones (verificado que no se emiten eventos). |
| §7.1 verificación por RF | Matriz de la sección 2. |
| §7.2 Definition of Done | 1 y 2 cumplidos; 3 cumplido solo a nivel de paquete; **4 cumplido**. Ver salvedad de la sección 1. |

**Riesgo aceptado:** el 404 antes del 403 revela a un actor ajeno que una Unidad
existe (mismo patrón que Referencia).

## 5. Dictamen final

- `@tester`: evidencia completa; una brecha (RF-4 en API) cerrada.
- `@qa-agent`: controles en verde; contrato congelado.
- `@auditor`: sin deriva abierta; observaciones registradas.
- `@arq-reviewer`: conforme, con la salvedad del gate global de `openspec validate --specs`.
