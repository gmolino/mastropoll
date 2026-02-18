import os
import signal
from datetime import datetime, timedelta, timezone
import asyncio
import httpx
from datetime import datetime
from src.services.api_requests import get_pending_trials, change_trial_status
from src.core.config import settings
from src.models.models import (
    TrialStatus
    )

async def stop_trial_after_delay(process, seconds, trial_id):
    """Tarea que vigila la duración del ensayo de forma independiente."""
    await asyncio.sleep(seconds)
    
    if process.returncode is None:
        print(f"[{datetime.now()}] Ending Trial: {trial_id}")
        
        try:
            # Enviamos SIGTERM a todo el grupo de procesos (el signo negativo en el PID)
            # Esto requiere que el proceso haya sido lanzado con start_new_session=True
            os.killpg(os.getpgid(process.pid), signal.SIGTERM)
            
            # Damos un margen pequeño para que limpie y luego esperamos
            await process.wait()
            
        except ProcessLookupError:
            print(f"El proceso {trial_id} ya no existía.")
        except Exception as e:
            print(f"Error al detener proceso: {e}")

        # Actualizamos el status en la API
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
