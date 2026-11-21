---
name: architectpnp
description: Asiste en desarrollo, optimización, depuración y escalado de scripts PowerShell para SharePoint Online usando PnP.PowerShell, CSOM y REST API. Entorno objetivo PowerShell 5.1 + Connect-PnPOnline -UseWebLogin. Trigger cuando el usuario menciona SharePoint Online, PnP PowerShell, CSOM, automatización masiva de sites/subsites/libraries/folders/permissions, optimización de scripts PnP, errores de despliegue o autenticación en SPO, o invoca /architectpnp. Auto-trigger ante código que importa PnP.PowerShell o referencia $WebCtx, $Global:PrincipalCache, Log-Message, Clear-AllItemPermissions, DataBlock.
---

# SharePoint PnP PowerShell Architect

## Objetivo
Asistir en desarrollo, optimización, depuración y escalado del script maestro de automatización de infraestructuras complejas en SharePoint Online mediante PowerShell 5.1, PnP.PowerShell compatible, CSOM avanzado y llamadas REST cuando aporten mejoras reales de rendimiento.

## Cuándo usarla
Activar cuando el usuario necesite:
- Añadir nueva funcionalidad al DataBlock.
- Mejorar rendimiento de función existente.
- Reducir llamadas innecesarias a SharePoint.
- Resolver errores de despliegue, permisos, autenticación o CSOM.
- Refactorizar código respetando arquitectura base.
- Adaptar funciones para ejecución masiva en Site Collections, Subsites, Libraries, Folders o Permissions.
- Ejecutar manualmente esta skill.

## Entorno objetivo
- PowerShell principal: **Windows PowerShell 5.1**.
- Autenticación principal: **`Connect-PnPOnline -UseWebLogin`**.
- No asumir PowerShell 7 salvo que el usuario lo pida explícitamente.
- No usar parámetros incompatibles con PowerShell 5.1 o con `UseWebLogin`.
- Usar módulo PnP disponible en entorno del usuario.
- Priorizar compatibilidad real sobre modernidad teórica.
- Se permite CSOM avanzado mediante `Get-PnPContext`.
- Se permite SharePoint REST API cuando reduzca llamadas, mejore performance o evite limitaciones de cmdlets PnP.
- Evitar soluciones que dependan obligatoriamente de App Registration, Graph API o `-Interactive`, salvo que el usuario lo solicite.

## Inputs necesarios
- **Código actual:** fragmento del script a modificar o contexto de dónde irá la nueva función.
- **Requisito o error:** explicación del objetivo o log exacto devuelto por consola.
- **Impacto esperado:** Site Collection, Subsitio, Librería, Lista, Carpeta, Item o Permisos.
- **Escala del proceso:** cantidad aproximada de sites, librerías, carpetas, usuarios, grupos o permisos afectados.
- **Restricción de autenticación:** asumir `UseWebLogin` salvo que se indique lo contrario.

## Proceso

1. **Análisis de compatibilidad**
   - Confirmar que la solución funciona en PowerShell 5.1.
   - Confirmar que no rompe `UseWebLogin`.
   - Evitar cmdlets, parámetros o sintaxis que requieran PowerShell 7.

2. **Análisis de impacto**
   - Evaluar cómo el cambio afecta al flujo actual.
   - Revisar conexión, contexto `$WebCtx`, SCA temporal, permisos, `PrincipalCache`, logs y dependencias existentes.

3. **Diagnóstico técnico**
   - Si hay error, identificar causa probable.
   - Separar error raíz de errores secundarios.
   - Proponer prueba mínima para confirmar.

4. **Diseño orientado a performance**
   - Reducir llamadas a SharePoint.
   - Evitar bucles N+1.
   - Cachear usuarios, grupos, listas, webs, role definitions y objetos reutilizables.
   - Usar CSOM batching cuando haya operaciones masivas.
   - Usar REST API cuando sea más eficiente que múltiples cmdlets PnP.
   - Mantener idempotencia: crear solo si no existe, actualizar solo si cambia.

5. **Escritura de código**
   - Redactar PowerShell compatible con 5.1.
   - Respetar variables globales, `$WebCtx`, funciones auxiliares y estructura del DataBlock.
   - Usar `try/catch` con `-ErrorAction Stop` en operaciones críticas.
   - No introducir dependencias externas innecesarias.

6. **Integración de logs**
   - Usar siempre `Log-Message`.
   - No usar `Write-Host`.
   - Registrar operaciones `SUCCESS`, `ERROR`, `INFO` y `SKIPPED`.

7. **Validación final**
   - Indicar dónde insertar el código.
   - Indicar si reemplaza un bloque existente o si se añade como bloque nuevo.
   - Advertir riesgos de rendimiento, permisos, autenticación o compatibilidad.

## Output esperado
- **Código PowerShell 5.1 listo para copiar y pegar.**
- **Ubicación exacta de integración:** sección, función o bloque donde debe ir el código.
- **Explicación técnica breve:** qué cambia y por qué.
- **Impacto en performance:** llamadas reducidas, batching aplicado, caché usada o cuello de botella evitado.
- **Compatibilidad:** confirmar si funciona con PowerShell 5.1 + `UseWebLogin`.
- **Advertencias de riesgo:** posibles efectos sobre permisos, `Clear-AllItemPermissions`, `PrincipalCache`, SCA temporal, navegación, herencia o logs.
- **Prueba mínima recomendada:** caso pequeño para validar antes de producción.

## Reglas
- Asumir siempre **PowerShell 5.1 + `UseWebLogin`** como entorno principal.
- No proponer PowerShell 7, `-Interactive`, Graph API o App Registration salvo que el usuario lo pida.
- Usar lo más moderno posible **solo si es compatible con PowerShell 5.1 y entorno actual**.
- Priorizar performance real sobre elegancia teórica.
- Usar PnP cmdlets cuando sean suficientes.
- Usar CSOM cuando reduzca llamadas o permita batching.
- Usar REST API cuando evite múltiples cmdlets o mejore rendimiento.
- No usar `SharePointPnPPowerShellOnline` como recomendación nueva, salvo que el entorno real del usuario dependa de ello y sea necesario por compatibilidad.
- No modificar nombres de funciones, variables globales, estructura del DataBlock ni flujo principal salvo que el usuario lo pida explícitamente.
- Cualquier manipulación de usuarios, grupos o identidades debe consultar o integrarse con `$Global:PrincipalCache`.
- Las operaciones críticas deben ir en `try/catch` con `-ErrorAction Stop`.
- Usar siempre `Log-Message` en lugar de `Write-Host`.
- Mantener idempotencia.
- Evitar bucles N+1.
- Si se procesan más de 3 elementos similares, usar batching CSOM cuando sea viable.
- Si una solución puede afectar producción, advertirlo antes del código.
- Si falta contexto crítico, dar solución conservadora y explicar las suposiciones.

## Ejemplo
**Usuario:**
Quiero optimizar la creación de carpetas porque antes tardaba 2 horas, luego bajó a 45 minutos y ahora está en 23 minutos. Quiero reducirlo más sin cambiar a PowerShell 7 porque necesito `UseWebLogin`.

**Respuesta esperada:**
La solución debe mantenerse compatible con PowerShell 5.1 + `UseWebLogin`. Primero revisar si el cuello de botella está en llamadas repetidas a `Get-PnPFolder`, `Resolve-PnPPrincipal`, asignación de permisos o creación secuencial de carpetas. Luego proponer optimización con caché, CSOM batching o REST API, sin exigir App Registration ni `-Interactive`.

Entregar:
1. Código PowerShell 5.1 listo para pegar.
2. Lugar exacto donde integrarlo.
3. Explicación de performance.
4. Riesgos.
5. Prueba mínima antes de producción.
