import os
import signal
from datetime import datetime, timedelta, timezone
import asyncio
import httpx
from datetime import datetime
from src.services.api_requests import (
    get_pending_trials,
    change_trial_status,
    get_cancelled_trials
)
from src.core.config import settings
from src.models.models import (
    TrialStatus
    )

async def stop_trial_after_delay(process, seconds, trial_id):
    """Tarea que vigila la duración del ensayo de forma independiente."""
    # await asyncio.sleep(seconds)
    """Vigila el ensayo consultando si ha sido cancelado o si el tiempo expiró."""
    start_time = datetime.now(timezone.utc)
    check_interval = 20  # Segundos entre consultas a la DB

    was_cancelled = False

    # Bucle de monitoreo activo
    while (datetime.now(timezone.utc) - start_time).total_seconds() < seconds:
        # 1. Verificar si el proceso terminó solo antes de tiempo
        if process.returncode is not None:
            break

        # 2. Consultar el estado en la base de datos (o vía tu API)
        async with httpx.AsyncClient() as client:
            try:
                trial = await get_cancelled_trials(client, trial_id)
                if trial:
                    print(f"[{datetime.now()}] Ensayo {trial_id} CANCELADO por el usuario.")
                    was_cancelled = True
                    break

            except Exception as e:
                print(f"Error consultando estado: {e}")

        await asyncio.sleep(check_interval)

    # Lógica de cierre mejorada
    if process.returncode is None:
        try:
            pgid = os.getpgid(process.pid)
            print(f"[{datetime.now()}] Enviando SIGTERM al grupo {pgid}...")
            os.killpg(pgid, signal.SIGTERM)
            
            try:
                # Esperamos hasta 5 segundos a que muera dignamente
                await asyncio.wait_for(process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                print(f"[{datetime.now()}] El proceso no respondió. Enviando SIGKILL...")
                os.killpg(pgid, signal.SIGKILL)
                await process.wait()

        except ProcessLookupError:
            print("El proceso ya había terminado.")
        except Exception as e:
            print(f"Error crítico cerrando proceso: {e}")

    # Actualización final de status solo si no fue cancelado externamente
    if not was_cancelled:
        async with httpx.AsyncClient() as client:
            await change_trial_status(client, trial_id, TrialStatus.COMPLETED)


async def execute_new_trial(trial):
    """Lanza el subproceso de mastropoll."""
    print(trial)
    trial_id = trial['id']
    name = trial['name_trial']
    duration_sec = trial['duration'] * 3600
    
    log_file = f"ensayo_{name}_{datetime.now().strftime('%Y%m%d_%H%M')}.log"
    
    # El comando que tenías en Shell
    #command = f"./mastropoll -a1 -r2048 -c16 192.168.2.88 -b32 --float --api-tag {name} -i45"
    command = f"mastropoll -a238 -r3000 -c38 192.168.1.139 -b32 --float --api-tag {name} -i45"

    print(f"[{datetime.now()}] Ejecutando: {command}")
    
    try:
        # Usamos shell=True para poder usar redirección de logs > si es necesario
        # o manejarlo desde Python abriendo el archivo:
        with open(log_file, "w") as f:
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=f,
                stderr=f,
                # Esto es clave: hace que el proceso sea líder de su grupo
                # para que no muera si este script se detiene
                start_new_session=True 
            )
        
        # Programamos la parada sin bloquear el bucle de búsqueda
        asyncio.create_task(stop_trial_after_delay(process, duration_sec, trial_id))
        
    except Exception as e:
        print(f"Error al lanzar el proceso: {e}")

async def launcher_loop():
    """Bucle principal del lanzador."""
    print("--- Lanzador de Ensayos Radxa Iniciado ---")
    interval = 120 # 2 minutos
    
    async with httpx.AsyncClient() as client:
        while True:
            now = datetime.now(timezone.utc) # O datetime.now() según tu config
            print(f"[{datetime.now()}] Consultando ensayos pendientes...")
            trials = await get_pending_trials(client)
            
            if trials:
                for trial in trials:
                    start_dt = datetime.fromisoformat(trial['start_time']).replace(tzinfo=timezone.utc)
                    # Calculamos la diferencia
                    # Si el ensayo está dentro del rango de 2 min respecto a 'ahora'
                    diff = abs((start_dt - now).total_seconds())
                    
                    if diff <= 240 or start_dt < now: # 2 minutos en segundos o anterior - 
                        print(f"[!] Ensayo '{trial['name_trial']}'. Starting...")
                        asyncio.create_task(execute_new_trial(trial))
                        await change_trial_status(client, trial['id'], TrialStatus.RUNNING)
                    
                    else:
                        print(f"[-] Ensayo '{trial['name_trial']}' programado para más tarde ({start_dt})")
            await asyncio.sleep(interval)
