"""Chat administration helpers and Telegram member tags."""

from datetime import datetime, timedelta
from html import escape

import aiohttp
from pyrogram.types import ChatPermissions, Message
from pyrogram.utils import zero_datetime

from utils import Client, Config, Module
from pytimeparse2 import parse as timeparse


TAG_LIMIT = 16
BOT_API_TIMEOUT = 15
def _duration(value):
    if not value:
        return None
    seconds = timeparse(value.strip())
    if seconds is None or seconds <= 0:
        raise ValueError("Укажи длительность в формате 30s, 10m, 2h, 1d или 1w.")
    return int(seconds)


async def _target(msg):
    reply = msg.reply_to_message
    if not reply or not reply.from_user:
        raise ValueError("Ответь на сообщение участника.")
    return reply.from_user, await msg.chat.get_member(reply.from_user.id)


def _until_date(seconds):
    return datetime.now() + timedelta(seconds=seconds) if seconds else zero_datetime()


async def _edit_error(msg, error):
    return await msg.edit(f"❌ {escape(str(error))}")


async def _set_member_tag(chat_id, user_id, tag):
    url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/setChatMemberTag"
    timeout = aiohttp.ClientTimeout(total=BOT_API_TIMEOUT)
    payload = {"chat_id": chat_id, "user_id": user_id}
    if tag:
        payload["tag"] = tag
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(url, json=payload) as response:
            data = await response.json(content_type=None)
    if response.status >= 400 or not data.get("ok"):
        raise RuntimeError(data.get("description", f"HTTP {response.status}"))


async def main(app: Client, mod: Module):
    @mod.cmd(["tag", "membertag", "title"])
    async def set_tag(_, msg: Message):
        reply = msg.reply_to_message
        if not reply or not reply.from_user:
            return await msg.edit("Ответь на сообщение участника.")

        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        tag = parts[1].strip() if len(parts) > 1 else ""
        if len(tag) > TAG_LIMIT:
            return await msg.edit(f"Тег должен быть не длиннее {TAG_LIMIT} символов.")
        if any(char in tag for char in "\r\n"):
            return await msg.edit("Тег не должен содержать переносы строк.")

        user = reply.from_user
        try:
            member = await msg.chat.get_member(user.id)
        except Exception as error:
            return await msg.edit(f"Не удалось получить участника: {error}")

        try:
            if member.privileges:
                me_member = await msg.chat.get_member(app.me.id)
                privileges = me_member.privileges
                if not privileges or not privileges.can_promote_members:
                    return await msg.edit("Для изменения тега администратора нужны права на добавление администраторов.")
                await app.set_administrator_title(msg.chat.id, user.id, tag)
            else:
                await _set_member_tag(msg.chat.id, user.id, tag)
        except aiohttp.ClientError as error:
            return await msg.edit(f"Не удалось установить member tag: {error}")
        except Exception as error:
            return await msg.edit(f"Не удалось установить member tag: {error}")

        return await msg.edit("✅ Member tag обновлён." if tag else "✅ Member tag удалён.")

    @mod.cmd(["mute", "ro"])
    async def mute(_, msg: Message):
        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        try:
            _, member = await _target(msg)
            if member.user.id == app.me.id:
                raise ValueError("Нельзя ограничить самого себя.")
            seconds = _duration(parts[1] if len(parts) > 1 else None)
            await app.restrict_chat_member(
                msg.chat.id,
                member.user.id,
                ChatPermissions(
                    can_send_messages=False,
                    can_send_media_messages=False,
                    can_send_other_messages=False,
                    can_send_polls=False,
                    can_add_web_page_previews=False,
                ),
                _until_date(seconds),
            )
        except ValueError as error:
            return await _edit_error(msg, error)
        except Exception as error:
            return await _edit_error(msg, f"Не удалось выдать мут: {error}")
        return await msg.edit("✅ Мут выдан." + (f" На {parts[1]}." if len(parts) > 1 else " Навсегда."))

    @mod.cmd(["unmute", "unro"])
    async def unmute(_, msg: Message):
        try:
            _, member = await _target(msg)
            await app.restrict_chat_member(
                msg.chat.id,
                member.user.id,
                ChatPermissions(
                    can_send_messages=True,
                    can_send_media_messages=True,
                    can_send_other_messages=True,
                    can_send_polls=True,
                    can_add_web_page_previews=True,
                    can_change_info=True,
                    can_invite_users=True,
                    can_pin_messages=True,
                    can_manage_topics=True,
                ),
            )
        except Exception as error:
            return await _edit_error(msg, f"Не удалось снять мут: {error}")
        return await msg.edit("✅ Мут снят.")

    @mod.cmd("ban")
    async def ban(_, msg: Message):
        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        try:
            _, member = await _target(msg)
            if member.user.id == app.me.id:
                raise ValueError("Нельзя заблокировать самого себя.")
            seconds = _duration(parts[1] if len(parts) > 1 else None)
            await app.ban_chat_member(msg.chat.id, member.user.id, _until_date(seconds))
        except ValueError as error:
            return await _edit_error(msg, error)
        except Exception as error:
            return await _edit_error(msg, f"Не удалось заблокировать участника: {error}")
        return await msg.edit("✅ Участник заблокирован." + (f" На {parts[1]}." if len(parts) > 1 else " Навсегда."))

    @mod.cmd("unban")
    async def unban(_, msg: Message):
        try:
            user, _ = await _target(msg)
            await app.unban_chat_member(msg.chat.id, user.id)
        except Exception as error:
            return await _edit_error(msg, f"Не удалось разблокировать участника: {error}")
        return await msg.edit("✅ Участник разблокирован.")

    @mod.cmd("kick")
    async def kick(_, msg: Message):
        try:
            user, _ = await _target(msg)
            if user.id == app.me.id:
                raise ValueError("Нельзя удалить самого себя.")
            await app.ban_chat_member(msg.chat.id, user.id)
            await app.unban_chat_member(msg.chat.id, user.id)
        except ValueError as error:
            return await _edit_error(msg, error)
        except Exception as error:
            return await _edit_error(msg, f"Не удалось удалить участника: {error}")
        return await msg.edit("✅ Участник удалён из чата.")

    @mod.cmd(["del", "delete"])
    async def delete_message(_, msg: Message):
        reply = msg.reply_to_message
        if not reply:
            return await _edit_error(msg, "Ответь на сообщение, которое нужно удалить.")
        try:
            await app.delete_messages(msg.chat.id, [reply.id, msg.id])
        except Exception as error:
            return await _edit_error(msg, f"Не удалось удалить сообщения: {error}")

    @mod.cmd("pin")
    async def pin(_, msg: Message):
        reply = msg.reply_to_message
        if not reply:
            return await _edit_error(msg, "Ответь на сообщение, которое нужно закрепить.")
        try:
            await app.pin_chat_message(msg.chat.id, reply.id, disable_notification=True)
        except Exception as error:
            return await _edit_error(msg, f"Не удалось закрепить сообщение: {error}")
        return await msg.edit("✅ Сообщение закреплено.")

    @mod.cmd("unpin")
    async def unpin(_, msg: Message):
        try:
            if msg.reply_to_message:
                await app.unpin_chat_message(msg.chat.id, msg.reply_to_message.id)
            else:
                await app.unpin_chat_message(msg.chat.id)
        except Exception as error:
            return await _edit_error(msg, f"Не удалось открепить сообщение: {error}")
        return await msg.edit("✅ Сообщение откреплено.")

    @mod.cmd(["purge", "clean"])
    async def purge(_, msg: Message):
        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        try:
            count = int(parts[1]) if len(parts) > 1 else 10
            if not 1 <= count <= 100:
                raise ValueError
            messages = [message async for message in app.get_chat_history(msg.chat.id, limit=count + 1)]
            ids = [message.id for message in messages[:count]]
            if msg.id not in ids:
                ids.append(msg.id)
            await app.delete_messages(msg.chat.id, ids)
        except ValueError:
            return await _edit_error(msg, "Количество сообщений: целое число от 1 до 100.")
        except Exception as error:
            return await _edit_error(msg, f"Не удалось очистить сообщения: {error}")
