import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Sidebar from '../Sidebar'

// REQ-P2-UI-001: logo corporativo en la esquina superior izquierda.
describe('Sidebar — marca corporativa', () => {
  it('muestra el logo corporativo con texto alternativo accesible', () => {
    render(<Sidebar current={{ page: 'seccion-general' }} onNavigate={vi.fn()} />)

    const logo = screen.getByRole('img', { name: 'Logotipo corporativo DMS Telecom' })
    expect(logo).toBeInTheDocument()
    expect(logo.getAttribute('src')).toMatch(/company_logobrand/)
  })

  it('ubica el logo en la cabecera, antes de la navegación (esquina superior izquierda)', () => {
    const { container } = render(
      <Sidebar current={{ page: 'seccion-general' }} onNavigate={vi.fn()} />,
    )

    const aside = container.querySelector('aside')
    const logo = screen.getByRole('img', { name: 'Logotipo corporativo DMS Telecom' })
    const nav = screen.getByRole('navigation')

    // El logo es el primer contenido del aside (cabecera) y precede al menú.
    expect(aside?.firstElementChild?.contains(logo)).toBe(true)
    expect(
      logo.compareDocumentPosition(nav) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    // La marca textual acompaña al logo en la misma cabecera.
    expect(aside?.firstElementChild).toHaveTextContent('DMS - TELECOM')
  })

  it('no conserva rótulos legacy de DESPLIEGUE en el menú', () => {
    render(<Sidebar current={{ page: 'seccion-general' }} onNavigate={vi.fn()} />)

    expect(screen.queryByText(/despliegue/i)).not.toBeInTheDocument()
  })

  it('mantiene la navegación a Reportes', async () => {
    const user = userEvent.setup()
    const onNavigate = vi.fn()
    render(<Sidebar current={{ page: 'seccion-general' }} onNavigate={onNavigate} />)

    await user.click(screen.getByRole('button', { name: /reportes/i }))
    expect(onNavigate).toHaveBeenCalledWith(expect.objectContaining({ page: 'reportes' }))
  })
})

// T28 (REQ-UI-004): entradas según los permisos de /auth/me.
describe('Sidebar — entradas por permisos', () => {
  it('sin permisos explícitos conserva las seis entradas operativas y ninguna de S01', () => {
    render(<Sidebar current={{ page: 'seccion-general' }} onNavigate={vi.fn()} />)
    expect(screen.getAllByRole('button')).toHaveLength(6)
    expect(screen.queryByRole('button', { name: 'Usuarios' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Panel de plataforma' })).not.toBeInTheDocument()
  })

  it('con permisos explícitos oculta lo no permitido y navega a lo permitido', async () => {
    const user = userEvent.setup()
    const onNavigate = vi.fn()
    render(
      <Sidebar
        current={{ page: 'reportes' }}
        onNavigate={onNavigate}
        permissions={['reportes.ver', 'usuarios.admin']}
      />,
    )
    expect(screen.queryByRole('button', { name: /Sección General/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Permisos' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Usuarios' }))
    expect(onNavigate).toHaveBeenCalledWith(expect.objectContaining({ page: 'usuarios' }))
    expect(screen.getByRole('button', { name: /Reportes/ })).toHaveAttribute('aria-current', 'page')
  })

  it('S05: «Gestión de catálogo» va en Configuración tras Usuarios y Permisos y navega a «catalogo»', async () => {
    const user = userEvent.setup()
    const onNavigate = vi.fn()
    render(
      <Sidebar
        current={{ page: 'seccion-general' }}
        onNavigate={onNavigate}
        permissions={['usuarios.admin', 'permisos.admin', 'catalogo.ver', 'catalogo.admin']}
      />,
    )
    const grupo = screen.getByRole('group', { name: 'Configuración' })
    expect(within(grupo).getAllByRole('button').map((b) => b.getAttribute('title'))).toEqual([
      'Usuarios',
      'Permisos',
      'Gestión de catálogo',
    ])
    await user.click(within(grupo).getByRole('button', { name: 'Gestión de catálogo' }))
    expect(onNavigate).toHaveBeenCalledWith(expect.objectContaining({ page: 'catalogo' }))
  })

  it('S05: con solo catalogo.ver no aparece «Gestión de catálogo»', () => {
    render(
      <Sidebar
        current={{ page: 'reportes' }}
        onNavigate={vi.fn()}
        permissions={['reportes.ver', 'catalogo.ver']}
      />,
    )
    expect(screen.queryByRole('button', { name: 'Gestión de catálogo' })).not.toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Configuración' })).not.toBeInTheDocument()
  })

  it('S06: «Métricas» es la primera entrada con metricas.ver y navega a «metricas» (AC-UI-001.1)', async () => {
    const user = userEvent.setup()
    const onNavigate = vi.fn()
    render(
      <Sidebar
        current={{ page: 'seccion-general' }}
        onNavigate={onNavigate}
        permissions={['inv_general.ver', 'reportes.ver', 'usuarios.admin', 'metricas.ver']}
      />,
    )
    const titulos = within(screen.getByRole('navigation'))
      .getAllByRole('button')
      .map((b) => b.getAttribute('title'))
    expect(titulos).toEqual(['Métricas', 'Sección General', 'Reportes', 'Usuarios'])
    await user.click(screen.getByRole('button', { name: 'Métricas' }))
    expect(onNavigate).toHaveBeenCalledWith(expect.objectContaining({ page: 'metricas' }))
  })

  it('S06: sin metricas.ver (o sin permisos explícitos) no aparece «Métricas»', () => {
    const { unmount } = render(
      <Sidebar
        current={{ page: 'reportes' }}
        onNavigate={vi.fn()}
        permissions={['reportes.ver', 'inv_general.ver', 'inv_fo.ver']}
      />,
    )
    expect(screen.queryByRole('button', { name: 'Métricas' })).not.toBeInTheDocument()
    unmount()
    render(<Sidebar current={{ page: 'seccion-general' }} onNavigate={vi.fn()} />)
    expect(screen.queryByRole('button', { name: 'Métricas' })).not.toBeInTheDocument()
  })

  it('sin permisos explícitos tampoco muestra «Gestión de catálogo»', () => {
    render(<Sidebar current={{ page: 'seccion-general' }} onNavigate={vi.fn()} />)
    expect(screen.queryByText(/cat[aá]logo/i)).not.toBeInTheDocument()
  })
})
