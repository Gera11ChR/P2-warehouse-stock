import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  crearActividad,
  listarActividades,
} from '../services/actividades'
import type { ActividadCreatePayload } from '../types'
import { invalidarActividadesEquipo, queryKeys } from './queryKeys'

/** GET /equipos/{equipoId}/actividades — historial confirmado (RF-16). */
export function useActividades(equipoId: number | null) {
  return useQuery({
    queryKey: queryKeys.actividades(equipoId),
    queryFn: () => listarActividades(equipoId!),
    enabled: equipoId !== null,
  })
}

/**
 * POST /equipos/{equipoId}/actividades — confirmación (201). El folio y la
 * fecha los devuelve PostgreSQL en la respuesta.
 *
 * Regla de invalidación (State-Agent): tras HTTP success se invalidan
 * folios, historial y auditoría; React re-lee el estado persistido.
 * Errores: el hook NO traduce (error-agnostic); el panel los formatea.
 */
export function useCrearActividad(equipoId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: ActividadCreatePayload) =>
      crearActividad(equipoId, payload),
    onSuccess: () => invalidarActividadesEquipo(queryClient, equipoId),
  })
}
