#!/usr/bin/env python3
import asyncio
import logging
import threading
from dataclasses import dataclass
from pymodbus.client import AsyncModbusTcpClient
from asyncua import Server, ua, Node
from src.models.schemas import RootConfig

from src.core.logger import (
    setup_custom_logger
)

logger = setup_custom_logger("OPC Generator")

@dataclass(frozen=True)
class CommandTarget:
    key: tuple          # (reference, channel, item)
    node: Node
    host: str
    port: int
    unit: int
    coil: int

class ModbusCoilWriter:
    """Un cliente por (host, puerto), con lock para serializar las escrituras."""

    def __init__(self):
        self._clients: dict = {}
        self._locks: dict = {}

    async def write_coil(self, target: CommandTarget, state: bool) -> None:
        addr = (target.host, target.port)
        lock = self._locks.setdefault(addr, asyncio.Lock())
        async with lock:
            client = self._clients.get(addr)
            if client is None:
                client = AsyncModbusTcpClient(target.host, port=target.port)
                self._clients[addr] = client
            if not client.connected:
                await client.connect()

            rr = await client.write_coil(target.coil, state, device_id=target.unit)
            if rr.isError():
                raise IOError(f"Modbus write error {target.key}: {rr}")

    async def close(self) -> None:
        for client in self._clients.values():
            client.close()


# ---------- Utilidades ----------
async def print_opc_tree(node, ns_user: int, level: int = 0) -> None:
    """Imprime el árbol del namespace de usuario (ignora el ns=0 estándar)."""
    for child in await node.get_children():
        if child.nodeid.NamespaceIndex != ns_user:
            continue

        name = (await child.read_browse_name()).Name
        line = f"{'    ' * level}{name}  [{child.nodeid.to_string()}]"

        if await child.read_node_class() == ua.NodeClass.Variable:
            levels = await child.get_access_level()
            writable = ua.AccessLevel.CurrentWrite in levels
            line += f"  {'(writable)' if writable else '(read-only)'}"

        logger.info(line)
        await print_opc_tree(child, ns_user, level + 1)


# ---------- Construcción del árbol ----------
async def _add_channel_node(parent, idx: int, ch):
    """Int64 escribible para comandos; Double de solo lectura para sensores."""
    if ch.writable:
        node = await parent.add_variable(idx, ch.item, 0, varianttype=ua.VariantType.Int64)
        await node.set_writable()
    else:
        node = await parent.add_variable(idx, ch.item, 0.0)
    return node


async def build_opcua_tree(idx: int, root, mapping: list[RootConfig]):
    """Devuelve (opcua_map, commands), con commands = {clave: nodo} solo de los escribibles."""
    opcua_map, commands = {}, {}
    for config in mapping:
        folder = await root.add_object(idx, config.file_name or "Root_Map")

        for device in config.devices:
            dev_obj = await folder.add_object(idx, device.reference)

            for register in device.registers:
                for ch in register.channels:
                    key = (device.reference, ch.channel, ch.item)
                    node = await _add_channel_node(dev_obj, idx, ch)
                    opcua_map[key] = {"channel": node}
                    if ch.writable:
                        commands[key] = CommandTarget(
                            key=key,
                            node=node,
                            host=device.gateway,
                            port=502,
                            unit=register.device_id,
                            coil=ch.do_base + ch.channel
                        )

    return opcua_map, commands


# ---------- Comandos entrantes ----------
class CommandHandler:
    def __init__(self, targets_by_nodeid: dict, writer: ModbusCoilWriter):
        self._targets = targets_by_nodeid      # {NodeId: CommandTarget}
        self._writer = writer
        self._last: dict = {}                  # último estado conocido por clave
        self._tasks: set = set()

    def datachange_notification(self, node, val, data):
        target = self._targets.get(node.nodeid)
        if target is None:
            return
        if val not in (0, 1):
            logger.warning("Invalid command %s = %r (expected 0 or 1)", target.key, val)
            return

        state = bool(val)

        # La primera notificación es el valor inicial al suscribirse: se registra
        # pero no se aplica, para no apagar el relé al arrancar.
        if target.key not in self._last:
            self._last[target.key] = state
            return

        task = asyncio.get_running_loop().create_task(self._apply(target, state))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _apply(self, target: CommandTarget, state: bool) -> None:
        try:
            await self._writer.write_coil(target, state)
            self._last[target.key] = state
            logger.info(f"📥 Coil {target.key} -> {int(state)} ({target.host}:{target.unit} coil {target.coil})")
        except Exception:
            logger.exception("Failed to write coil for %s", target.key)

# ---------- Servicio del servidor OPC UA ----------
class OpcUaService:
    """Servidor OPC UA que vive en su propio hilo y event loop."""

    def __init__(self, endpoint: str, uri: str, mapping: list[RootConfig],
                 root_name: str = "accionaSensores", on_command=None):
        self.endpoint = endpoint
        self.uri = uri
        self.mapping = mapping
        self.root_name = root_name
        self.on_command = on_command

        self.opcua_map: dict = {}
        self.loop: asyncio.AbstractEventLoop | None = None

        self._ready = threading.Event()
        self._stop: asyncio.Event | None = None
        self._error: Exception | None = None
        self._thread = threading.Thread(
            target=lambda: asyncio.run(self._serve()),
            name="OPCUA_Server_Thread",
            daemon=True,
        )

    # --- ciclo de vida ---
    def start(self, timeout: float = 15.0) -> None:
        """Arranca el hilo y bloquea hasta que el servidor esté listo (o falle)."""
        self._thread.start()
        if not self._ready.wait(timeout):
            raise TimeoutError("OPC UA server did not start in time")
        if self._error:
            raise self._error

    def stop(self) -> None:
        if self.loop and self._stop:
            self.loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(timeout=5)

    async def _serve(self) -> None:
        self.loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        try:
            server = Server()
            await server.init()
            server.set_endpoint(self.endpoint)
            idx = await server.register_namespace(self.uri)

            root = await server.nodes.objects.add_object(idx, self.root_name)
            self.opcua_map, commands = await build_opcua_tree(idx, root, self.mapping)
            await print_opc_tree(root, idx)

            writer = ModbusCoilWriter()
            async with server:                      # start() y stop() automáticos
                if commands:
                    handler = CommandHandler({t.node.nodeid: t for t in commands.values()}, writer)
                    sub = await server.create_subscription(100, handler)
                    await sub.subscribe_data_change([t.node for t in commands.values()])

                logger.info("OPC UA server active at %s", self.endpoint)
                self._ready.set()
                await self._stop.wait()
            logger.info("OPC UA server stopped")
        except Exception as exc:
            self._error = exc
            self._ready.set()                       # desbloquea start()
            logger.exception("🛑 OPC UA server failed")

    # --- escritura segura desde otros hilos ---
    def write_batch(self, items, timeout: float = 5.0) -> None:
        """items: iterable de (nodo, valor). Se ejecuta en el loop del servidor."""
        async def _write():
            await asyncio.gather(*(node.write_value(val) for node, val in items))

        asyncio.run_coroutine_threadsafe(_write(), self.loop).result(timeout)