// Marcador de las entradas de navegación de S01 cuyas pantallas se entregan en
// tareas posteriores (Usuarios/Permisos: T29; Panel de plataforma: T30). No
// consulta la API ni muestra datos.
export default function SeccionPendiente({ titulo }: { titulo: string }) {
  return (
    <section
      aria-labelledby="seccion-pendiente-titulo"
      className="rounded-[15px] border border-[#E2E8F0] bg-white p-6 shadow-[0_2px_12px_#182e4d09]"
    >
      <h1 id="seccion-pendiente-titulo" className="text-xl font-bold text-[#17243a]">
        {titulo}
      </h1>
      <p className="mt-2 text-sm text-[#6b7b90]">
        Esta pantalla aún no está disponible.
      </p>
    </section>
  )
}
