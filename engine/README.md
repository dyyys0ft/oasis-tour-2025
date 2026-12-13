# GuitarHero Analyzer Engine

Motor Python independiente del frontend. Recibe audio, separa la pista de guitarra,
la transcribe a MIDI y genera un JSON con cuatro dificultades.

## Requisitos

- Windows 11
- Python 3.11 recomendado
- Para Demucs con CUDA: PyTorch compatible con tu instalación NVIDIA.
- La primera ejecución descarga los modelos; se necesita Internet.

> Nota: Demucs `htdemucs_6s` es un modelo experimental de seis stems que incluye
> guitarra. Puede dejar filtraciones de otros instrumentos. Basic Pitch trabaja
> mejor con una fuente aislada y su transcripción no equivale a tablatura ni a
> reconocimiento perfecto de guitarra.

## Instalar

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Si la instalación de PyTorch no detecta CUDA, instala primero la compilación
adecuada desde https://pytorch.org/get-started/locally/. El modo incluido usa CPU
para maximizar compatibilidad.

## Ejecutar API

Desde la carpeta del proyecto:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Documentación interactiva:
`http://127.0.0.1:8000/docs`

## Integración desde tu frontend

1. `POST http://127.0.0.1:8000/analyze` como `multipart/form-data`, campo `file`.
2. Guarda `job_id` de la respuesta.
3. Consulta `GET /jobs/{job_id}` cada 2-3 segundos.
4. Cuando `status` sea `completed`, descarga `GET /charts/{job_id}`.

Ejemplo JavaScript:

```javascript
const form = new FormData();
form.append("file", audioFile);

const started = await fetch("http://127.0.0.1:8000/analyze", {
  method: "POST",
  body: form
}).then(r => r.json());

let job;
do {
  await new Promise(resolve => setTimeout(resolve, 2500));
  job = await fetch(`http://127.0.0.1:8000/jobs/${started.job_id}`)
    .then(r => r.json());
} while (job.status === "queued" || job.status === "running");

if (job.status !== "completed") throw new Error(job.error || "Analysis failed");

const chart = await fetch(`http://127.0.0.1:8000/charts/${started.job_id}`)
  .then(r => r.json());
console.log(chart);
```

## Qué genera

- `stems/.../guitar.wav`: stem estimado de guitarra.
- `transcription/guitar.mid`: MIDI transcrito.
- `output/chart.json`: chart con `easy`, `medium`, `hard`, `expert`.

## Limitaciones técnicas importantes

- La separación de guitarra de Demucs es experimental y puede contener bleed.
- Basic Pitch es una transcripción polifónica general, no un modelo especializado
  en tablatura de guitarra.
- El mapeo MIDI -> cinco carriles es una heurística inicial. Los carriles de
  Guitar Hero son una abstracción jugable, no las cuerdas/trastes reales.
- Las dificultades se generan automáticamente reduciendo densidad y acordes;
  deben calibrarse con canciones de prueba para tu juego.
- El estado de trabajos vive en memoria; reiniciar el servidor pierde el estado.
  Para producción, sustituye el almacenamiento por SQLite/Redis y ejecuta el
  procesamiento en un worker separado.
- Añade límites de tamaño, autenticación, limpieza de archivos y CORS limitado
  al origen de tu frontend antes de exponer la API en una red.

## Licencias

Revisa las licencias de Demucs, Basic Pitch, PyTorch y sus modelos antes de
distribuir comercialmente la aplicación.
