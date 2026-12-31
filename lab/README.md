# ERP-Bench completo en Odoo 20 Community

El laboratorio ejecuta las tareas 2000 a 2299 de la revisión [6d0d193](https://github.com/abhijayrana/erp-bench/tree/6d0d19392bb72cc1637fd676cafed267ab268c52). Es independiente de la prueba de cantidades de compra con respuestas simuladas. El ZIP se comprueba por SHA-256 antes de ejecutar código. Utilizar exclusivamente una base desechable y la red interna de Docker, sin correo, credenciales reales ni acceso externo.

## Método

- Las variantes comparten escenario con reversión tras cada intento y al final del caso. Las secuencias de PostgreSQL pueden avanzar. El orden inicial alterna por número de tarea.
- Se conserva el enunciado y la lista de modelos de Odoo. La conexión JSON-2 y el ejemplo se sustituyen por las herramientas de SkillForge. El agente usa el chat como administrador de laboratorio. Se aceptan las propuestas dentro del ensayo. El límite es el del producto, 16 pasos. No se entrega la solución al modelo.
- La preparación y los verificadores originales invocan el ORM mediante call_kw en la misma transacción. Los módulos ya están instalados. Los parámetros de texto usan los métodos de Odoo 20. Se conserva el cálculo de puntuación de test.sh y su criterio passed. La calibración con el solucionador se ejecuta por separado.
- La base desactiva el ahorro con skillforge.no_saving. La variante mejorada lo activa. Ambas conservan permisos y protecciones. Cada escenario empieza sin historial aprendido. Esto mide la ruta en frío y no permite atribuir ahorros a Monty, a las correcciones o a la memoria en uso continuado.
- Ollama local usa Qwen3 8B y permite Qwen3 1,7B como modelo rápido con las mejoras. Temperatura 0, semilla 42, razonamiento desactivado, contexto de 16 384 tokens y hasta 2048 tokens generados por llamada. El tiempo incluye chat, herramientas, carga de modelos y transporte, excluye preparar y puntuar. El importe de API es cero. Los tokens incluyen contexto repetido. No se mide electricidad.
- Los archivos *.result contienen el detalle del verificador y las llamadas. Los *.error se reintentan al reiniciar el trabajador. El informe compara solo pares completos.

## Ejecución con Vercel

Se usaron cuatro copias de sfbench y cuatro trabajadores. Para repetirlo, preparar la base sfbench de la sección siguiente sin arrancar Ollama ni los procesos locales. La base debe estar sin conexiones para copiarla. Solo se envían a Vercel las conversaciones del laboratorio. El transporte solicita la clave sin mostrarla. Comprobar el saldo antes de empezar y usar una clave restringida a Token Pass.

```powershell
New-Item -ItemType Directory -Force "$env:TEMP/sf-vercel-work", "$env:TEMP/sf-control"
0..3 | ForEach-Object { docker exec sf-real-db createdb -U odoo -T sfbench sfbench_v$_ }
docker run --rm -v sf-real-data:/var/lib/odoo --entrypoint /bin/bash aipg-v20-odoo:latest -c 'cd /var/lib/odoo/filestore && for i in 0 1 2 3; do cp -a sfbench sfbench_v$i; done'
docker run -d --name sf-control -v "${env:TEMP}/sf-control:/work" --network sf-real-net -v sf-real-data:/var/lib/odoo -v "${env:TEMP}/sf-montylab:/lab:ro" -v "${PWD}/addons:/mnt/extra-addons:ro" -v "${PWD}/lab:/runner:ro" -e PYTHONPATH=/lab:/runner -e MONTY_BIN=/lab/bin/monty --entrypoint /bin/bash aipg-v20-odoo:latest -c 'odoo shell -d sfbench --db_host=sf-real-db -r odoo -w bench-local --max-cron-threads=0 --no-http --limit-time-cpu=0 --limit-time-real=0 --log-level=error < /runner/control.py'
Start-Process -FilePath (Get-Command python).Source -ArgumentList @("lab/bench_report.py","$env:TEMP/sf-vercel-work","--watch") -WindowStyle Hidden -PassThru -RedirectStandardError "$env:TEMP/sf-vercel-report.log"
0..3 | ForEach-Object { docker run -d --name sf-vercel-$_ -e SF_BACKEND=vercel -e SF_INDEX=$_ -e SF_STRIDE=4 -v "${env:TEMP}/sf-vercel-work:/work" --network sf-real-net -v sf-real-data:/var/lib/odoo -v "${env:TEMP}/sf-montylab:/lab:ro" -v "${PWD}/addons:/mnt/extra-addons:ro" -v "${PWD}/lab:/runner:ro" -e PYTHONPATH=/lab:/runner -e MONTY_BIN=/lab/bin/monty --entrypoint /bin/bash aipg-v20-odoo:latest -c "odoo shell -d sfbench_v$_ --db_host=sf-real-db -r odoo -w bench-local --max-cron-threads=0 --no-http --limit-time-cpu=0 --limit-time-real=0 --log-level=error < /runner/start.py" }
python lab/vercel_inference.py "$env:TEMP/sf-vercel-work"
python lab/audit_bench.py "$env:TEMP/sf-vercel-work" "$env:TEMP/sf-control"
```

Los trabajadores saltan resultados guardados. Para repetir una selección tras una interrupción, guardar los números separados por espacios en retry-N.txt dentro de sf-vercel-work y reiniciar el contenedor sf-vercel-N ya detenido. No asignar una tarea activa a dos trabajadores. El transporte espera ante límites de cuota y termina con 600 resultados. El informe excluye las pausas explícitas de cuota de la latencia. El cálculo de consumo usa usage.cost y el de tarifa de mercado usa usage.market_cost. La auditoría compara los identificadores de generación con los registros de Docker, que deben conservarse hasta terminar.

## Ejecución local en PowerShell desde la raíz

Requiere la imagen local de Odoo 20, Python, Docker, ambos modelos ya instalados y el directorio temporal sf-montylab con erp.zip y Monty 1.7.0 para Linux. Usar un directorio de resultados nuevo para cambiar parámetros.

```powershell
New-Item -ItemType Directory -Force "$env:TEMP/sf-real-work"
$env:OLLAMA_HOST = '127.0.0.1:11546'
$env:OLLAMA_CONTEXT_LENGTH = '16384'
Start-Process -FilePath (Get-Command ollama).Source -ArgumentList 'serve' -WindowStyle Hidden
docker network create --internal sf-real-net
docker run -d --name sf-real-db --network sf-real-net -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=bench-local pgvector/pgvector:pg16
do { Start-Sleep -Seconds 2; docker exec sf-real-db pg_isready -U odoo } until ($LASTEXITCODE -eq 0)
docker run --rm --network sf-real-net -v sf-real-data:/var/lib/odoo -v "${env:TEMP}/sf-montylab:/lab:ro" -v "${PWD}/addons:/mnt/extra-addons:ro" -v "${PWD}/lab:/runner:ro" -e PYTHONPATH=/lab:/runner -e MONTY_BIN=/lab/bin/monty --entrypoint odoo aipg-v20-odoo:latest -d sfbench --db_host=sf-real-db -r odoo -w bench-local --max-cron-threads=0 --no-http --limit-time-cpu=0 --limit-time-real=0 -i sale_management,stock,purchase,purchase_stock,stock_dropshipping,mrp,delivery,l10n_us,odoo_ai_skillforge --stop-after-init
Start-Process -FilePath (Get-Command python).Source -ArgumentList @("lab/local_inference.py","$env:TEMP/sf-real-work") -WindowStyle Hidden -PassThru -RedirectStandardError "$env:TEMP/sf-relay.log"
Start-Process -FilePath (Get-Command python).Source -ArgumentList @("lab/bench_report.py","$env:TEMP/sf-real-work","--watch") -WindowStyle Hidden -PassThru -RedirectStandardError "$env:TEMP/sf-report.log"
docker run -d --name sf-real-worker -v "${env:TEMP}/sf-real-work:/work" --network sf-real-net -v sf-real-data:/var/lib/odoo -v "${env:TEMP}/sf-montylab:/lab:ro" -v "${PWD}/addons:/mnt/extra-addons:ro" -v "${PWD}/lab:/runner:ro" -e PYTHONPATH=/lab:/runner -e MONTY_BIN=/lab/bin/monty --entrypoint /bin/bash aipg-v20-odoo:latest -c 'odoo shell -d sfbench --db_host=sf-real-db -r odoo -w bench-local --max-cron-threads=0 --no-http --limit-time-cpu=0 --limit-time-real=0 --log-level=error < /runner/start.py'
docker logs --tail 10 sf-real-worker
Get-Content "$env:TEMP/sf-real-work/report.json"
```

El informe se actualiza cada 30 segundos. Si se detuvo el contenedor, usar `docker start sf-real-worker` con Ollama y el transporte activos. El archivo `paired.csv` incluye una fila por variante de cada pareja. El cálculo final requiere 300 parejas sin errores.
