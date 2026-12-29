# Requerimientos Operativos — Enraizamiento y Capacidad Finita

- **Fecha:** 2026-12-29
- **Rama:** `deploy/regional-planning`
- **Origen:** Hallazgos en operación real durante cierre `S2652` y apertura/inventario `S2653`
- **Destinatario:** Auditoría → Desarrollo

---

## 1. Bloqueo / Marca de Agua en PDF de `BORRADOR_PLANO`
- **Contexto:** Se permitió imprimir el plano operativo de `S2653` (`28/12/2026`, `71` camas) antes de cerrar/aprobar `S2652` y sin inventario de `S2653` guardado, generando una hoja desfasada frente al plano real (`95` camas).
- **Requerimiento:**
  - Deshabilitar el botón de impresión/descarga PDF oficial del Plano Operativo mientras `bloqueo_inventario_anterior == true` o `estado_semana == 'BORRADOR_PLANO'`.
  - Si se permite previsualización en borrador, estampar marca de agua visible `"BORRADOR — NO APTO PARA CLAVADO"`.
- **Criterio de aceptación:** En `S` bloqueada o en borrador, no se puede emitir PDF oficial sin marca de borrador.

---

## 2. Tope Físico por Inventario Real al Redondear a Cama Completa (`5.200`)
- **Contexto:** En `S2653`, variedades con requerimiento cercano a cama completa (`Nivea` `8.900`, `Alma` `14.500`, `Delirock Pink` `13.200`) quedaron pidiendo `10.400`, `15.600` y `15.600` en el plano, superando las existencias físicas en cuarto frío + recepción.
- **Requerimiento:**
  - Topar `Esquejes_Efectivos_Clavar <= Total_Disponible` (ajustando al múltiplo entero de bandejas de `112` disponibles: `floor(Total_Disponible / 112) * 112`) cuando `Total_Disponible < Esquejes_Requeridos_Redondeados`, o exigir confirmación explícita con alerta roja de faltante físico antes de fijar el plano.
- **Criterio de aceptación:** El plano fijado nunca exige clavar más bandejas de las disponibles en inventario sin alerta explícita.

---

## 3. Alinear Columna *A Clavar* en Inventario cuando `Req = 0` y sin Compensación
- **Contexto:** Variedades sin requerimiento en `S2653` (`Sherpa`, `Zippo`, `Lovato Purple`) mostraban `Esquejes_Efectivos_Clavar` igual a su stock (`46.800`, `52.000`, `5.200`) en la tabla de inventario, aunque el Plano Operativo final (`df_plano_detallado`) las dejaba en `0`.
- **Requerimiento:**
  - Cuando `Esquejes_Requeridos == 0` y `Compensacion_Volumen == 0`, mantener `Esquejes_Efectivos_Clavar = 0` en la tabla de inventario y clasificar el saldo como stock en cuarto frío.
- **Criterio de aceptación:** La suma de `Esquejes_Efectivos_Clavar` en la tabla de inventario coincide con el total del Plano Operativo.

---

## 4. Alerta Accionable para Reabsorber Excedentes Bloqueados por Picos (`S202705`)
- **Contexto:** Respetando el tope físico de `1.128` camas en `S202705` y la regla de cuarto frío máximo `+1 semana`, las semanas `S202702`–`S202704` reportan `55.8` camas (`247.956` tallos) sin capacidad que no logran saltar `S202705` en `+1 semana`.
- **Requerimiento:**
  - Exponer en **Balance / Capacidad** la lista de semanas futuras cercanas con holgura física real (ej. `S202706`–`S202708`) donde el planeador pueda reubicar pedidos nuevos antes de entrar a ventana en piedra (`+24w`).
- **Criterio de aceptación:** Cuando `capacidad_finita.tiene_brecha == true`, la UI muestra las semanas sugeridas con camas libres disponibles para reabsorción.
