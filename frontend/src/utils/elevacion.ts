/** El operador canceló la verificación TOTP: no es un error de la operación. */
export class ElevacionCancelada extends Error {
  constructor() {
    super('Verificación TOTP cancelada')
    this.name = 'ElevacionCancelada'
  }
}

export function esElevacionCancelada(error: unknown): boolean {
  return error instanceof ElevacionCancelada
}
