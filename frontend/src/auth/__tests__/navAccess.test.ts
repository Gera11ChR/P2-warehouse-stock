import { describe, expect, it } from 'vitest'
import {
  ORDEN_PAGINAS,
  PAGE_PERMISSIONS,
  etiquetaRol,
  primeraPaginaVisible,
  puedeVerPagina,
} from '../navAccess'
import { PERMISOS_POR_ROL } from '../../test/permisosPorRol'

describe('navAccess — visibilidad por permisos (REQ-UI-004)', () => {
  it('cada rol ve exactamente las pantallas que sus permisos habilitan', () => {
    const visibles = (rol: keyof typeof PERMISOS_POR_ROL) =>
      ORDEN_PAGINAS.filter((p) => puedeVerPagina(PERMISOS_POR_ROL[rol], p))
    expect(visibles('PA')).toEqual(['plataforma'])
    expect(visibles('OA')).toEqual([
      'seccion-general',
      'fibra-optica',
      'inventario-por-equipos',
      'transferencias',
      'reportes',
      'auditoria',
      'usuarios',
      'permisos',
      'catalogo',
    ])
    expect(visibles('SZ')).toEqual(['inventario-por-equipos', 'reportes'])
    expect(visibles('TC')).toEqual(['inventario-por-equipos', 'reportes'])
  })

  it('solo OA ve Usuarios/Permisos y solo PA el panel de plataforma', () => {
    for (const rol of ['SZ', 'TC'] as const) {
      expect(puedeVerPagina(PERMISOS_POR_ROL[rol], 'usuarios')).toBe(false)
      expect(puedeVerPagina(PERMISOS_POR_ROL[rol], 'permisos')).toBe(false)
    }
    expect(puedeVerPagina(PERMISOS_POR_ROL.OA, 'plataforma')).toBe(false)
    expect(puedeVerPagina(PERMISOS_POR_ROL.PA, 'usuarios')).toBe(false)
    expect(puedeVerPagina(PERMISOS_POR_ROL.PA, 'seccion-general')).toBe(false)
  })

  it('S05: «catalogo» exige catalogo.admin y va tras «permisos» en el orden', () => {
    expect(PAGE_PERMISSIONS.catalogo).toEqual(['catalogo.admin'])
    expect(ORDEN_PAGINAS.indexOf('catalogo')).toBe(ORDEN_PAGINAS.indexOf('permisos') + 1)
    expect(puedeVerPagina(PERMISOS_POR_ROL.OA, 'catalogo')).toBe(true)
    for (const rol of ['SZ', 'TC', 'PA'] as const) {
      expect(puedeVerPagina(PERMISOS_POR_ROL[rol], 'catalogo')).toBe(false)
    }
    // catalogo.ver sola (selectores) no habilita la pantalla de administración.
    expect(puedeVerPagina(['catalogo.ver'], 'catalogo')).toBe(false)
  })

  it('páginas desconocidas y permisos vacíos nunca son visibles', () => {
    expect(puedeVerPagina(PERMISOS_POR_ROL.OA, 'inexistente')).toBe(false)
    expect(puedeVerPagina([], 'seccion-general')).toBe(false)
    expect(primeraPaginaVisible([])).toBeNull()
  })

  it('la pantalla inicial es la primera permitida (TC no aterriza en Sección General)', () => {
    expect(primeraPaginaVisible(PERMISOS_POR_ROL.OA)).toBe('seccion-general')
    expect(primeraPaginaVisible(PERMISOS_POR_ROL.TC)).toBe('inventario-por-equipos')
    expect(primeraPaginaVisible(PERMISOS_POR_ROL.PA)).toBe('plataforma')
  })

  it('etiquetas oficiales de rol en español', () => {
    expect(etiquetaRol('PA')).toBe('Administrador de Plataforma')
    expect(etiquetaRol('OA')).toBe('Administrador')
    expect(etiquetaRol('SZ')).toBe('Supervisor Zonal')
    expect(etiquetaRol('TC')).toBe('Técnico Cuadrilla')
    expect(etiquetaRol('XX')).toBe('XX')
  })
})
