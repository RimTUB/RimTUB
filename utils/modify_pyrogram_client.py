from hashlib import sha256
from pathlib import Path
from typing import Callable, Coroutine, Iterable, List
import asyncio, gc, importlib, itertools, os, sys
from types import FunctionType
from logging import Logger

import pyrogram

import inspect


from kurimod import patch_into, should_patch
import kurimod

@patch_into(pyrogram.handlers.callback_query_handler.CallbackQueryHandler)
class NCallbackQueryHandler():
    
    @should_patch()
    async def resolve_future_or_callback(
        self, client, query, *args
    ):
        listener_does_match, listener = await self.check_if_has_matching_listener(
            client, query
        )

        if listener and listener_does_match:
            client.remove_listener(listener)

            if listener.future and not listener.future.done():
                listener.future.set_result(query)

                raise pyrogram.StopPropagation
            elif listener.callback:
                if inspect.iscoroutinefunction(listener.callback):
                    await listener.callback(client, query, *args)
                else:
                    listener.callback(client, query, *args)

                raise pyrogram.StopPropagation
            else:
                raise ValueError("Listener must have either a future or a callback")
        else:
            await self.original_callback(query, *args)


from kurimod.config import config

from utils.helplist import *
from utils.scripts import check_requirements, get_root, install_requirements, install_requirements_file, read_yaml
from utils.config import Config
config.disable_startup_logs = True  # settings in this shit (kurimod) don't work
from kurimod import Client

from .misc import NCmd, helplist, clients
from .exceptions import LoadError
from .module import Module



__all__ = [
    'ModifyPyrogramClient'
]


class ModifyPyrogramClient(Client):
    """
    Расширенный клиент Pyrogram с поддержкой модулирования и работы с базой данных.

    Attributes:
        num (int): Номер клиента.
        logger (Logger): Логгер для ведения журнала.
        bot (AsyncTeleBot): Асинхронный TeleBot.
        root (pathlib.Path): путь к корню RimTUB
        bot_username (str): Имя пользователя бота.
        _module_tasks (dict[str, asyncio.Task]): Словарь с задачами модулей.
        _group_counter (Iterable): Счетчик групп.
        _module_groups (dict[int, List[str]]): Словарь групп модулей.
    """
    num: int
    logger: Logger
    info: Logger.info
    warning: Logger.warning
    error: Logger.error
    debug: Logger.debug
    critical: Logger.critical
    fatal: Logger.fatal  # type: ignore
    log: Logger.log
    bot: Client
    bot_username: str
    _module_tasks: dict[str, list[asyncio.Task]]
    _group_counter: Iterable
    _module_groups: dict[int, List[str]]
    _all_mods: list[Module]
    

    def __init__(self, *args, num: int, logger: Logger, bot: Client, **kwargs):
        """
        Инициализирует экземпляр ModifyPyrogramClient.

        :param args: Позиционные аргументы для инициализации родительского класса.
        :param num: Уникальный номер клиента.
        :param logger: Объект логгера для записи журналов.
        :param bot: Асинхронный Telegram-бот.
        :param kwargs: Дополнительные именованные аргументы для инициализации.
        """
        
        self.root = get_root(True)
        

        super().__init__(*args, **kwargs)

        self.num = num
        self.app_hash = sha256(bytes(str(self.phone_number).encode())).hexdigest()


        self.logger = logger

        self.bot = bot

        self._module_tasks = {}
        self._group_counter = itertools.count()
        self._module_groups = {}
        self._on_ready_funcs = []
        self._all_mods = []
        self._stopping = False
        
        
    def __del__(self):
        for m in self._module_tasks.values():
            for task in m:
                if not task.done():
                    task.cancel()

    async def invoke(self, query, *args, **kwargs):
        attempts = max(1, Config.NETWORK_RETRY_ATTEMPTS)
        for attempt in range(attempts):
            if self._stopping:
                raise asyncio.CancelledError
            try:
                return await super().invoke(query, *args, **kwargs)
            except (asyncio.TimeoutError, TimeoutError, OSError, ConnectionError) as error:
                if self._stopping:
                    raise asyncio.CancelledError from error
                if attempt + 1 >= attempts:
                    self.logger.warning(
                        "Network request failed after %s attempts: %s",
                        attempts,
                        error,
                    )
                    raise
                delay = Config.NETWORK_RETRY_BACKOFF * (2 ** attempt)
                self.logger.warning(
                    "Network request timed out; retry %s/%s in %.1f s",
                    attempt + 1,
                    attempts - 1,
                    delay,
                )
                await asyncio.sleep(delay)

    async def recover_gaps(self):
        try:
            return await super().recover_gaps()
        except (asyncio.TimeoutError, TimeoutError, OSError, ConnectionError) as error:
            if self._stopping:
                raise asyncio.CancelledError from error
            self.logger.warning("Update recovery skipped after network failure: %s", error)
            return 0, 0

    async def handle_updates(self, updates):
        if self._stopping:
            return
        try:
            await super().handle_updates(updates)
        except (asyncio.TimeoutError, TimeoutError, OSError, ConnectionError) as error:
            if not self._stopping:
                self.logger.warning("Update synchronization skipped: %s", error)
    
    async def stop(self):
        if self._stopping:
            return
        self._stopping = True

        for groups in self._module_groups.values():
            for group in groups:
                self.dispatcher.groups.pop(group, None)

        tasks = [
            task
            for module_tasks in self._module_tasks.values()
            for task in module_tasks
            if not task.done()
        ]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        try:
            await super().stop()
        except ConnectionError:
            self.logger.debug("Client session was already stopped")

        for mod in self._all_mods:
            await mod.db.teardown()
    
    async def _load_dialogs(self):
        """
        Асинхронно загружает диалоги для клиента.

        :return: None
        """
        [_ async for _ in self.get_dialogs(limit=Config.DIALOGS_LIMIT)]

    async def start(self, *args, **kwargs):
        """
        Запускает клиента и загружает необходимые модули.

        :param args: Позиционные аргументы для родительского метода.
        :param kwargs: Именованные аргументы для родительского метода.
        :return: Результат вызова метода родительского класса.
        """
        self.loop = asyncio.get_event_loop()
        
        r = await super().start(*args, **kwargs)

        await self._load_dialogs()

        self.bot_username = self.bot.me.username

        await self.load_modules()
        self.logger.debug("Modules loaded!")

        return r
    
    def on_ready(self, group: int) -> Callable:
        """
        # Устарело! Используй mod.on_ready вместо app.on_ready(group)!
        """
        def decorator(func: FunctionType):
            self._on_ready_funcs.append((group, func))
        return decorator

    async def _start_on_readys(self):
        for module_name in self._module_groups:
            await self._start_on_ready(module_name)
                    

    async def _start_on_ready(self, module_name):
        if module_name in self._module_groups:
            for group in self._module_groups[module_name]:
                for gr, func in self._on_ready_funcs:
                    if group == gr:
                        try:
                            self.logger.debug(f"Running @on_ready (module {module_name}) ...")
                            r = await func(self)
                            self.logger.debug(f"Done")
                            return 'ok', r
                        except Exception as e:
                            self.logger.error(f"Error in @on_ready (module {module_name})", exc_info=True)
                            return 'error', e
        return 'ok', None

    def cmd(self, group: int):
        """
        # Устарело! Используй mod.cmd вместо app.cmd(group)!

        Возвращает объект NCmd для обработки команд в указанной группе.

        :param group: Номер группы команд.
        :return: Объект NCmd, связанный с данной группой.

        ## Пример
        .. code-block:: python
            cmd = app.cmd(app.get_group(__package__))

            @cmd(['cmd', 'my_command'])
            async def _cmd(app: Client, msg: M):
                ...
        """
        return NCmd(self, group)

    async def load_module(self, module_name, restart=False, exception=False, unload_help=False, all_clients=False):
        """
        Загружает указанный модуль.

        :param module_name: Имя модуля для загрузки.
        :param restart: Флаг, указывающий, следует ли перезагрузить модуль.
        :param exception: Флаг, указывающий, следует ли вызывать исключение в случае ошибки.
        :param unload_help: Флаг, указывающий, следует ли удалить модуль из хелплиста.
        :param all_clients: Флаг, указывающий, следует ли загрузить модуль для всех клиентов.
        :return: None
        :raises LoadError: Исключение, если возникла ошибка загрузки.
        """
        if all_clients:
            for client in clients:
                await client.load_module(module_name, restart=restart, exception=exception, unload_help=unload_help, all_clients=False)
            return

        try:
            manifest = read_yaml(Path(get_root(), 'plugins', module_name, 'manifest.yaml')) or {}
        except FileNotFoundError:
            self.logger.error(f"manifest.yaml does not found in module {module_name}. Skipping...")
            return

        if not manifest:
            self.logger.error(f"{Path('plugins', module_name, 'manifest.yaml')} Not found! Skipping...")
            return

        module_path = Path(get_root(), 'plugins', module_name)
        requirements_file = module_path / 'requirements.txt'
        if requirements_file.is_file():
            check_code = manifest.get('check_requirements')
            if check_code and check_requirements(check_code):
                self.logger.debug('Module requirements are already satisfied: %s', module_name)
            else:
                if check_code:
                    self.logger.debug('Module requirements check failed: %s', module_name)
                install_requirements_file(requirements_file)
        elif manifest.get('requirements'):
            self.logger.warning(
                'Module %s uses the legacy manifest requirements format; '
                'add requirements.txt because manifest requirements are deprecated.',
                module_name,
            )
            install_requirements(manifest.get('requirements') or {})

        try:
            if restart:
                await self.stop_module(module_name, unload_help=unload_help, delete_from_sys_modules=True)
                if module_name in self._module_groups:
                    for group in self._module_groups[module_name]:
                        for row in self._on_ready_funcs.copy():
                            if group == row[0]:
                                self._on_ready_funcs.remove(row)

                module = importlib.import_module(f'plugins.{module_name}')
                if 'plugins.'+module_name in sys.modules.keys():
                    module = importlib.reload(sys.modules['plugins.'+module_name])
                
            else:
                module = importlib.import_module(f'plugins.{module_name}')


            helplist = HelpList()
                
            hmod = HModule(
                manifest.get('module_name'),
                description=manifest.get('description'),
                author=manifest.get('author'),
                version=manifest.get('version'),
                ok=True
            )

            for name, section in manifest.get('sections', {}).items():
                section = section or {}
                sect = Section(name, section.get('description'))
                for command in section.get('commands') or []:
                    args = []
                    for arg in command.get('arguments') or []:
                        args.append(Argument(arg.get('text', ''), required=arg.get('req', True)))
                    sect.add_command(Command(command.get('names', []), args, command.get('description', '')))
                for feature in section.get('features') or []:
                    sect.add_feature(Feature(feature.get('title'), feature.get('description')))
                hmod.add_section(sect)
                    
            helplist.add_module(hmod)

        
            


            mod = Module(module_name, self.num)
            self._all_mods.append(mod)
            
            await mod.init(self)
        
            await module.main(self, mod)

            

        except Exception as e:
            self.logger.error(f"Error in module {module_name}: {e}", exc_info=True)
            if exception:
                raise LoadError from e

        else:
            self.logger.debug(f'Module loaded: {module_name}')

    async def stop_module(self, module_name, unload_help=False, all_clients=False, delete_from_sys_modules=True):
        """
        Останавливает указанный модуль.

        :param module_name: Имя модуля для остановки.
        :param unload_help: Флаг, указывающий, следует ли удалить модуль из хелплиста.
        :param all_clients: Флаг, указывающий, следует ли остановить модуль для всех клиентов.
        :return: None
        """
        if all_clients:
            for client in clients:
                await client.stop_module(module_name, unload_help=unload_help, all_clients=False)
            return
        self.logger.debug(f"Stopping module {module_name}")
        if delete_from_sys_modules:
            module_prefix = f'plugins.{module_name}'
            unloaded = [
                name for name in sys.modules
                if name == module_prefix or name.startswith(f'{module_prefix}.')
            ]
            for name in unloaded:
                del sys.modules[name]
            if unloaded:
                self.logger.debug(f"Unloaded {module_name} and {len(unloaded) - 1} submodule(s) from memory")
    
        for task in self._module_tasks.get(module_name, []).copy():
            try: 
                task.cancel()
            except Exception as e: 
                self.logger.warning(f"Failed to cancel Task {task} (module {module_name})", exc_info=True)
            else:
                self.logger.debug(f"Task {task} (module {module_name}) canceled")
                self._module_tasks[module_name].remove(task)
        gc.collect()
        for group in self._module_groups.get(module_name, []):
            for handler in self.dispatcher.groups.get(group, []):
                self.remove_handler(handler, group)
                self.logger.debug(f"Handler {handler} (module {module_name}, group {group}) removed")
        module_groups = self._module_groups.pop(module_name, [])
        self._on_ready_funcs = [
            row for row in self._on_ready_funcs
            if row[0] not in module_groups
        ]
        self._all_mods = [mod for mod in self._all_mods if mod.name != module_name]
        if unload_help:
            try: 
                del helplist.modules[module_name]
            except: 
                pass
            self.logger.debug(f"Module {module_name} has been deleted from HelpList")

    async def load_modules(self):
        """
        Загружает все доступные модули из папки `plugins`.

        :return: None
        """
        modules_path = os.path.join(self.WORKDIR, 'plugins')
        mod = await Module('ModuleHelper', self.num).init(self)
        disabled_modules = await mod.db.get('disabled_modules', [])
        self.logger.debug(f"Disabled modules: {', '.join(disabled_modules)}")
        for _, folders, __ in os.walk(modules_path):
            for module in folders:
                if not module.startswith('__'):
                    if module in disabled_modules:
                        self.logger.debug(f'module {module} is disabled. Skipping...')
                        continue
                    if module == 'PremiumEmojisTools':
                        from utils.scripts import is_normal_linux
                        if not is_normal_linux():
                            self.logger.warning(f"Модуль PremiumEmojisTools не работает на Termux/UserLAnd, так что модуль отключен.")
                            continue
                    self.logger.debug(f'loading {module}...')
                    await self.load_module(module)
            break

    def add_task(self, module_name: str, coro: Coroutine) -> asyncio.Task:
        """
        # Устарело! Используй mod.add_task(coro) вместо app.add_task(__package__, coro)!

        Добавляет новую задачу в очередь выполнения.

        :param module_name: Имя модуля, с которым связана задача.
        :param coro: Корутин, представляющий задачу.
        :return: Объект задачи asyncio.Task.

        ## Пример
        .. code-block:: python
            async def worker(arg):
                ...

            app.add_task(__package__, worker(arg))
        """
        async def __wrapper(coro, logger: Logger):
            try:
                await coro
            except asyncio.CancelledError:
                logger.info(f"Task cancelled (coro {coro!r}, module {module_name}")
            except:
                logger.error(f'Error in {module_name} module', exc_info=True)
        module_name = module_name.removeprefix('plugins.')
        if module_name not in self._module_tasks:
            self._module_tasks[module_name] = []
        ev = asyncio.get_event_loop()
        task = ev.create_task(__wrapper(coro, self.logger))
        self._module_tasks[module_name].append(task)
        task.add_done_callback(
            lambda completed: self._module_tasks.get(module_name, []).remove(completed)
            if completed in self._module_tasks.get(module_name, []) else None
        )
        self.logger.debug(f'Task {task} was created (module {repr(module_name)})')
        return task

    def get_group(self, module):
        """
        # Устарело! Используй mod.group вместо app.get_group(__package__)!


        Получает следующую группу для указанного модуля.

        :param module: Имя модуля.
        :return: Номер группы.
        
        
        ## Пример
        .. code-block:: python
            cmd = app.cmd(app.get_group(__package__))
        """
        group = next(self._group_counter)
        module = module.removeprefix('plugins.')
        groups = self._module_groups.get(module, [])
        groups.append(group)
        self._module_groups[module] = groups
        return group



