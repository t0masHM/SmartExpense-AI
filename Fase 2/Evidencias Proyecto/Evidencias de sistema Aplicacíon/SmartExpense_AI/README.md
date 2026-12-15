# SmartExpense AI

Sistema web para reconstruir boletas dañadas, registrar y categorizar gastos, conservar los documentos originales y consultar gráficos y reportes de auditoría.

La foto se endereza y se limpian manchas, pliegues y rayas. Un OCR en español lee el texto para extraer los datos contables. Si una cifra está dañada, un clasificador de dígitos (regresión logística entrenada con números ocluidos) y el dígito verificador del RUT proponen el carácter que falta. El PDF conserva la imagen restaurada para evitar errores de reescritura del OCR; los campos inferidos se indican en una nota aparte. Es un apoyo de auditoría, no un reemplazo del documento tributario.

## Cómo levantarlo

Hace falta Docker Desktop, con el motor de Linux en marcha.

```bash
docker compose up --build
```

Abra http://localhost:8080

Cuenta de demostración, con rol auditor:

- Correo: `demo@smartexpense.local`
- Contraseña: `Demo1234!`

En **Nueva boleta** puede usar **Usar boleta de ejemplo** o subir una foto JPG, PNG, WEBP o un PDF (máximo 12 MB). Los PDF se leen desde su primera página.

En cada detalle puede corregir manualmente comercio, fecha, monto y categoría. El original se descarga desde **Descargar original** y se conserva byte por byte; los registros archivados no se pueden eliminar. El inicio incluye gráficos de gastos por mes y categoría.

## Qué incluye cada contenedor

| Servicio | Rol |
| --- | --- |
| `web` | Nginx entrega la interfaz y reenvía `/api` |
| `api` | FastAPI, Tesseract, OpenCV, modelo de dígitos y generación de PDF/Excel |
| `db` | PostgreSQL 16, usuarios y boletas |

Los archivos y el modelo entrenado quedan en el volumen `uploads`. La API no se publica al equipo: solo Nginx, en el puerto 8080, habla con ella. Al arrancar, el proceso baja de root al usuario `appuser`.

Cambie `JWT_SECRET` y la clave de Postgres antes de un uso real. El archivo `.env.example` lista las variables.

## Modelo de datos

- **users**: correo, nombre, contraseña (PBKDF2) y rol (`user` o `admin`).
- **receipts**: archivo original, imagen restaurada, PDF, comercio, RUT, folio, fecha, neto, IVA, total, categoría, ítems, líneas OCR, confianza, daño estimado y campos inferidos.

Un usuario ve solo sus boletas. El rol auditor ve y exporta todas.

## Pipeline

1. Se limita el tamaño, se endereza el papel y se mejora el contraste.
2. Una máscara separa manchas, rasgaduras y pliegues del texto, y OpenCV reconstruye esos píxeles (`inpaint`).
3. Tesseract (`spa+eng`) devuelve cada palabra con su caja.
4. En tokens numéricos dañados se corrigen confusiones típicas (`O`/`0`, `l`/`1`) y el clasificador elige el dígito. Si el verificador del RUT no cuadra, se recalcula.
5. El PDF lleva la imagen restaurada en la primera hoja (sin reescribir el OCR sobre el diseño) y, en la segunda, los datos contables, ítems e inferencias para revisión.
6. El Excel trae las hojas Resumen, Items, Trazabilidad y Notas.

## Pruebas

Desde `backend`, con las dependencias de desarrollo:

```bash
pip install -r requirements-dev.txt
pytest
```

Cubren el parseo de montos y RUT chilenos, el clasificador de dígitos y la generación del PDF.

## API

Con la aplicación en marcha, la documentación queda en http://localhost:8080/api/docs.

- `POST /api/auth/register` y `POST /api/auth/login`
- `GET /api/auth/me`
- `POST /api/receipts` con la imagen o PDF y categoría opcional
- `GET /api/receipts` y `GET /api/receipts/{id}`
- `PATCH /api/receipts/{id}` para corregir comercio, fecha, monto y categoría
- `GET /api/receipts/summary` para totales mensuales y por categoría
- `GET /api/receipts/{id}/original` para descargar el archivo original intacto
- `GET /api/receipts/{id}/pdf` y `GET /api/receipts/{id}/image?kind=original|restored`
- `DELETE /api/receipts/{id}` se rechaza (409) para preservar los documentos archivados
- `GET /api/reports/excel?date_from=2026-01-01&date_to=2026-12-31`
