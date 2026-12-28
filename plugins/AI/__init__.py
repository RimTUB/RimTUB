from utils import *


async def main(app: Client, mod: Module):
    cmd = mod.cmd

    @cmd(["ai", "ask"])
    async def ai(_, msg):
        await msg.edit("AI-модуль вырезан. Используйте @Mira")
