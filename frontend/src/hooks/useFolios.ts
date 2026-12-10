import { useQuery } from '@tanstack/react-query'
import { listarFolios, obtenerFolio } from '../services/folios'
import { queryKeys } from './queryKeys'

/**
 * Folios de la Unidad (clave ['folios', equipoId]), del más reciente al más
 * antiguo. `enabled` guard: no dispara sin Unidad. FAIL-CLOSED: un error se
 * expone tal cual; NUNCA se reinterpreta como "sin folios".
 * Se invalida (queryKeys.folios) al cerrar un consumo y al confirmar una
 * actividad.
 */
export function useFolios(equipoId: number | null) {
  return useQuery({
    queryKey: queryKeys.folios(equipoId),
    queryFn: () => listarFolios(equipoId!),
    enabled: equipoId !== null,
  })
}

/** Detalle de un folio (líneas almacenadas); clave anidada bajo
 *  ['folios', equipoId], por lo que invalidar la lista también lo recarga. */
export function useFolio(equipoId: number | null, folioNum: number | null) {
  return useQuery({
    queryKey: queryKeys.folio(equipoId, folioNum),
    queryFn: () => obtenerFolio(equipoId!, folioNum!),
    enabled: equipoId !== null && folioNum !== null,
  })
}
