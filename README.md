# Agenda deportiva para GitHub — v3 con historial de actualizaciones
Versión genérica sin logotipos. Está preparada para un repositorio **independiente** con un sitio informativo de horarios deportivos, sin transacciones, cuentas, credenciales ni enlaces de reproducción.

## 1. Crear repositorio
En GitHub: New repository → nombre sugerido `agenda-deportiva`. Crea una rama principal (por ejemplo `main`). Si tu plan permite Pages en esa clase de repositorio, y el uso se ajusta a las condiciones de GitHub Pages, sube todos los archivos del ZIP **descomprimidos**, conservando los directorios. No subas el ZIP como único archivo.

Estructura:
```
.github/
  workflows/
    actualizar-agenda.yml
.gitignore
index.html
build_site.py
update_agenda.py
publication_status.py
README.md
```

Si el cargador web no conserva la carpeta oculta .github, crea el archivo en GitHub con Add file → Create new file y escribe como nombre `.github/workflows/actualizar-agenda.yml`, luego pega el contenido del archivo correspondiente del ZIP.

## 2. Activar Pages
- Settings → Pages → Build and deployment → Source → **GitHub Actions**.
- Pestaña Actions → Publicar agenda deportiva → Run workflow → seleccionar **demo** → Run workflow.
- Cuando termine el despliegue, abre la URL que aparece en Pages, aproximadamente `https://TU-USUARIO.github.io/agenda-deportiva/` (ejemplo, no una URL asignada).
- Comprueba en un TV Box que las flechas, fechas, agrupaciones y búsqueda funcionen como deseas. En modo demo se muestra una indicación clara de datos ficticios.

## 3. Activar datos reales (tras verificar permisos)
EPG dobleM documenta sus archivos XMLTV públicos, pero no se ha verificado autorización comercial expresa. Confirma los permisos de la fuente y el uso de datos de terceros antes de habilitar la descarga periódica y su publicación.

- Settings → Secrets and variables → Actions → Variables → New repository variable.
- Nombre: `EPG_AUTHORIZED`; valor: `true`. Esto confirma tu autorización; **no** otorga permiso de la fuente.
- Opcional: variable `EPG_URL` con otra URL HTTPS autorizada de XMLTV.
- Actions → Publicar agenda deportiva → Run workflow → **live** → Run workflow.
- El sitio anterior permanece desplegado si falla la generación o el despliegue posterior.

A partir de ahí el flujo se ejecuta a las 09:20, 13:20, 17:20 y 21:20, hora de Madrid, después de las publicaciones anunciadas por dobleM. GitHub puede retrasar o no ejecutar alguna programación, especialmente con alta demanda. En repositorios públicos, GitHub puede deshabilitar cron si no hay actividad durante 60 días; revisa Actions y reactívalo si sucede. Después de cada publicación real correcta, el flujo guarda automáticamente un registro de estado en el repositorio. Estos cambios reales ayudan a mantener la actividad, aunque GitHub no garantiza qué eventos tienen en cuenta para esa regla.

No se necesita API de pago. Solo se publica HTML y agenda.json; el XML completo no se entrega a cada cliente. La web vuelve a consultar el JSON cada 15 minutos; las emisiones cuyo horario terminó desaparecen localmente cada minuto. El botón Actualizar refresca manualmente. El horario EPG no confirma el final deportivo real.

## 4. Registro automático de publicaciones
Después de que GitHub Pages confirme un despliegue real, se guarda o actualiza `estado-agenda.json` en la rama principal. El registro contiene la fecha de extracción, fecha de registro, número de emisiones, huella SHA-256 de los datos publicados e identificador del flujo. El historial de commits conserva los cambios y permite comprobar las publicaciones previas.
- No se hacen commits de mantenimiento vacíos ni se publica la EPG completa en Git.
- El modo demo y las extracciones o despliegues fallidos no crean registros de publicación correcta.
- Solo el trabajo de registro tiene permiso `contents: write`. No requiere contraseñas ni tokens personales; utiliza el token interno de GitHub Actions.
- Si las reglas de protección de la rama impiden guardar el registro, la publicación ya realizada continúa disponible, pero el trabajo de registro mostrará un error. No desactives protecciones sin evaluar el impacto; revisa los registros de Actions.
- La actividad de repositorio no garantiza que GitHub mantenga el cron para siempre. Vigila el estado de Actions y los avisos de programación antigua en la cartelera.

## 5. Límites y uso
GitHub Pages tiene condiciones de uso y límites de alojamiento/ancho de banda; no está diseñado como alojamiento gratuito de un negocio en línea, ecommerce o SaaS. Esta propuesta es una cartelera informativa estática: comprueba que ese uso encaje con las condiciones del servicio y, si no, usa otro alojamiento estático autorizado para clientes. Controla el tráfico real. La fuente puede tener huecos, repeticiones no marcadas o cambios de programación.

Documentación oficial:
- https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages
- https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
- https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits
- https://github.com/davidmuma/EPG_dobleM
