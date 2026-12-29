import shlex

from utils import *


def _parts(command):
    command = command.strip()
    if command.startswith(Config.PREFIX):
        command = command[len(Config.PREFIX):].lstrip()
    return shlex.split(command)


def find_callback_by_command(app, command):
    command = command.removeprefix(Config.PREFIX)
    for group in app.dispatcher.groups.values():
        for handler in group:
            try:
                if command in handler.filters.base.base.commands:
                    return handler.original_callback
            except AttributeError:
                continue
    return None


def _register_alias(app, cmd, alias, command, logger):
    parts = _parts(command)
    if not parts:
        raise ValueError("Команда не указана.")

    target = parts[0]
    callback = find_callback_by_command(app, target)
    if not callback:
        logger.warning(f"Aliases: command {target} not found! Alias {alias} can't be created")
        return False

    async def alias_callback(client, msg):
        original_text = msg.text
        original_command = msg.command
        text_parts = original_text.split(maxsplit=1) if original_text else []
        invocation_args = text_parts[1] if len(text_parts) > 1 else ""
        target_text = f"{Config.PREFIX}{command}"
        if invocation_args:
            target_text += f" {invocation_args}"

        msg.text = target_text
        msg.command = [*parts, *original_command[1:]]
        try:
            await callback(client, msg)
        finally:
            msg.text = original_text
            msg.command = original_command

    cmd(alias)(alias_callback)
    return True


async def main(app: Client, mod: Module):
    cmd = mod.cmd

    @mod.on_ready
    async def _onr(_):
        aliases = await mod.db.get("aliases", {})
        for alias, command in aliases.items():
            if not isinstance(command, str) or not _register_alias(app, cmd, alias, command, mod.logger):
                mod.logger.warning(f"Aliases: invalid alias {alias!r}")

    @cmd("addalias")
    async def _addalias(_, msg):
        parts = (msg.text or "").split(maxsplit=2)
        if len(parts) < 3:
            return await msg.edit(
                "Используй " + code(f"{Config.PREFIX}{msg.command[0]}") + " " + escape("<алиас> <команда и аргументы>")
            )

        _, alias, command = parts
        try:
            target_parts = _parts(command)
        except ValueError:
            return await msg.edit("⚠️ Некорректные кавычки в команде.")
        if not target_parts:
            return await msg.edit("⚠️ Команда не указана.")
        if not _register_alias(app, cmd, alias, command, mod.logger):
            return await msg.edit("Команда не найдена!")

        aliases: dict = await mod.db.get("aliases", {})
        aliases[alias] = command
        await mod.db.set("aliases", aliases)
        await msg.edit(
            "Алиас добавлен!\n"
            + code(f"{Config.PREFIX}{alias}") + "  " + code("->") + "  "
            + code(f"{Config.PREFIX}{command}")
        )

    @cmd("delalias")
    async def _delalias(_, msg):
        parts = (msg.text or "").split(maxsplit=1)
        if len(parts) < 2:
            return await msg.edit("Используй " + code(f"{Config.PREFIX}{msg.command[0]}") + " " + escape("<алиас>"))

        aliases: dict = await mod.db.get("aliases", {})
        if parts[1] not in aliases:
            return await msg.edit("Алиас не найден!")
        del aliases[parts[1]]
        await mod.db.set("aliases", aliases)
        await msg.edit(f"Алиас {b(parts[1])} удалён!")

    @cmd("aliases")
    async def _aliases(_, msg):
        aliases: dict = await mod.db.get("aliases", {})
        text = "Твои алиасы:\n"
        for alias, command in aliases.items():
            text += code(Config.PREFIX + alias) + "  " + code("->") + "  " + code(Config.PREFIX + command) + "\n"
        await msg.edit(text)
