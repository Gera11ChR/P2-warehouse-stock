import { skipToken, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  consultarAuditoriaCentral,
  consultarOrganizacion,
  listOrganizaciones,
  solicitarOrganizacion,
  type AuditEvent,
  type AuditFilters,
  type ProvisioningRequestCreate,
} from '../services/plataforma'
import { plataformaQueryKeys } from './queryKeys'
import { getSessionGeneration } from '../services/api'

// T30 — capa de estado del panel de plataforma. El servidor es la autoridad:
// tras solicitar una organización se invalida la lista y React muestra lo que
// devuelve el GET.

export function useOrganizaciones() {
  return useQuery({
    queryKey: plataformaQueryKeys.organizaciones(),
    queryFn: listOrganizaciones,
    retry: false,
  })
}

export function useOrganizacion(id: string | null) {
  return useQuery({
    queryKey: plataformaQueryKeys.organizacion(id ?? ''),
    queryFn: id === null ? skipToken : () => consultarOrganizacion(id),
    retry: false,
  })
}

export function useSolicitarOrganizacion() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: ProvisioningRequestCreate) => solicitarOrganizacion(payload),
    onMutate: () => getSessionGeneration(),
    onSuccess: (_data, _variables, generation) => {
      if (generation !== getSessionGeneration()) return
      return queryClient.invalidateQueries({ queryKey: ['plataforma', 'organizaciones'] })
    },
  })
}

/**
 * Auditoría central: la consulta exige elevación TOTP, por lo que no se lanza
 * al montar. El resultado vive en la caché de React Query (y se descarta al
 * terminar la sesión), nunca en almacenamiento del navegador.
 */
export function useAuditoriaCentral() {
  const queryClient = useQueryClient()
  const resultado = useQuery<AuditEvent[]>({
    queryKey: plataformaQueryKeys.auditoria(),
    queryFn: skipToken,
  })
  const consultar = useMutation({
    mutationFn: (filtros: AuditFilters) => consultarAuditoriaCentral(filtros),
    onMutate: () => getSessionGeneration(),
    onSuccess: (data, _variables, generation) => {
      if (generation !== getSessionGeneration()) return
      queryClient.setQueryData(plataformaQueryKeys.auditoria(), data)
    },
  })
  return { eventos: resultado.data, consultar }
}
