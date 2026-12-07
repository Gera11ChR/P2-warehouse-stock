import {
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import {
  borrarNotificacion,
  listarNotificaciones,
  marcarNotificacionLeida,
} from '../services/notificaciones'
import { invalidarNotificaciones, queryKeys } from './queryKeys'

/** `[PLAN-P01]`: intervalo de refresco de la campana (REQ-NOTIF-012). */
export const NOTIFICACIONES_REFETCH_MS = 60_000

/** Opciones de la consulta de la campana; exportadas para fijarlas en pruebas. */
export const notificacionesQueryOptions = queryOptions({
  queryKey: queryKeys.notificaciones(),
  queryFn: listarNotificaciones,
  refetchInterval: NOTIFICACIONES_REFETCH_MS,
  // El valor global de la app es `false` con `staleTime` 30 s; la campana
  // activa el foco y considera obsoleto cada resultado, de modo que todo
  // regreso a la ventana vuelve a consultar al servidor.
  refetchOnWindowFocus: true,
  staleTime: 0,
})

/**
 * Avisos visibles de la sesión (REQ-NOTIF-011/012): se cargan al montar,
 * cada 60 s, al recuperar el foco de la ventana y tras una invalidación
 * (Leída, Borrar o la confirmación de una transferencia propia).
 */
export function useNotificaciones() {
  return useQuery(notificacionesQueryOptions)
}

/** POST .../leida y recarga del estado persistido (nunca se parchea la caché). */
export function useMarcarNotificacionLeida() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: marcarNotificacionLeida,
    onSettled: () => invalidarNotificaciones(queryClient),
  })
}

/** DELETE del aviso (solo leídos) y recarga del estado persistido. */
export function useBorrarNotificacion() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: borrarNotificacion,
    onSettled: () => invalidarNotificaciones(queryClient),
  })
}
