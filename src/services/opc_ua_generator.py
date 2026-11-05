#!/usr/bin/env python3
import threading
import asyncio
from asyncua import Server
import random
import json
from src.models.schemas import (
    RootConfig
)

# Generador árbol opcua
async def opc_ua_tree_generator(idx, myobj, mapping):
    """
    Construye dinámicamente el árbol OPC-UA a partir de la configuración de mapeo
    y retorna el diccionario opcua_map con las referencias a los nodos.
    """
    opcua_map = {}
    
    for config in mapping:
        file_name = config.file_name if config.file_name else "Root_Map"
        file_map = await myobj.add_object(idx, file_name)

        for campaign in config.devices:
            # Cada campaña se convierte en un objeto bajo el archivo/carpeta
            dev_obj = await file_map.add_object(idx, campaign.reference)
            
            # Iteramos sobre los registers
            for channels in campaign.registers:
                for ch_list in channels.channels:
                    # Creamos la variable OPC-UA con valor inicial 0.0
                    var_node = await dev_obj.add_variable(idx, ch_list.item, 0.0)
                    await var_node.set_writable()
                    print(campaign.reference, ch_list.channel, ch_list.item)
                    # Guardamos la referencia en el diccionario usando tu clave única de tupla
                    opcua_map[(campaign.reference, ch_list.channel, ch_list.item)] = {
                        'channel': var_node
                    }

    return opcua_map


# asyncua permite escribir múltiples nodos
async def write_batch(batch_opc_ua):
    tasks = [nodo.write_value(val) for nodo, val in batch_opc_ua]
    await asyncio.gather(*tasks)


# SERVER OPC-UA
def opc_server_worker(server, endpoint_url):
    """Hilo exclusivo que arranca el servidor OPC-UA y su bucle asíncrono."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def run_server():
        await server.start()
        print(f"🚀 Servidor OPC-UA central activo en {endpoint_url}")

        try:
            # Mantiene el servidor vivo indefinidamente en este hilo
            await asyncio.Future()
        finally:
            await server.stop()
            print("🛑 Servidor OPC-UA detenido.")

    try:
        loop.run_until_complete(run_server())
    finally:
        loop.close()