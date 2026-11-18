import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  actualizarPermisos,
  consultarPermisos,
  crearUsuario,
  editarUsuario,
  listUsuarios,
  type UserCreatePayload,
  type UserUpdatePayload,
} from '../services/usuarios'
import { listEquipos } from '../services/equipos'
import { adminQueryKeys, invalidarAdministracion } from './queryKeys'

// T29 — capa de estado de Usuarios y Permisos. El servidor es la autoridad:
// tras cada mutación exitosa se invalidan las consultas y React renderiza lo
// que devuelve el GET, nunca un valor calculado en el cliente.

export function useUsuarios() {
  return useQuery({
    queryKey: adminQueryKeys.usuarios(),
    queryFn: listUsuarios,
    retry: false,
  })
}

export function usePermisos() {
  return useQuery({
    queryKey: adminQueryKeys.permisos(),
    queryFn: consultarPermisos,
    retry: false,
  })
}

export function useCrearUsuario() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: UserCreatePayload) => crearUsuario(payload),
    onSuccess: () => invalidarAdministracion(queryClient),
  })
}

export function useEditarUsuario() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (v: { accountId: string; payload: UserUpdatePayload }) =>
      editarUsuario(v.accountId, v.payload),
    onSuccess: () => invalidarAdministracion(queryClient),
  })
}

export function useActualizarPermisos() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (v: { accountId: string; permissions: string[] }) =>
      actualizarPermisos(v.accountId, v.permissions),
    onSuccess: () => invalidarAdministracion(queryClient),
  })
}

/** Unidades asignables (GET /equipos); misma clave que el resto de la app. */
export function useUnidadesAsignables(enabled: boolean) {
  return useQuery({
    queryKey: ['equipos'],
    queryFn: listEquipos,
    enabled,
    retry: false,
  })
}
