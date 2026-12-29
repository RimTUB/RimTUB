"""Chat administration helpers and Telegram member tags."""

from datetime import datetime, timedelta

from pyrogram.types import ChatPermissions, Message
from pyrogram.utils import zero_datetime
from pytimeparse2 import parse as timeparse

from utils import Client, Module


TAG_LIMIT = 16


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


def _require_restrictable_chat(msg):
    chat_type = getattr(getattr(msg, "chat", None), "type", "")
    chat_type = getattr(chat_type, "value", chat_type)
    if str(chat_type).lower().split(".")[-1] != "supergroup":
        return "Мут, бан и разбан доступны только в supergroup-чатах Telegram."
    return None


async def main(app: Client, mod: Module):
    @mod.cmd(["tag", "membertag", "title"])
    async def set_tag(_, msg: Message):
        reply = msg.reply_to_message
        if not reply or not reply.from_user:
            raise ValueError("Ответь на сообщение участника.")

        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        tag = parts[1].strip() if len(parts) > 1 else ""
        if len(tag) > TAG_LIMIT:
            raise ValueError(f"Тег должен быть не длиннее {TAG_LIMIT} символов.")
        if any(char in tag for char in "\r\n"):
            raise ValueError("Тег не должен содержать переносы строк.")

        user = reply.from_user
        member = await msg.chat.get_member(user.id)
        if member.privileges:
            me_member = await msg.chat.get_member(app.me.id)
            privileges = me_member.privileges
            if not privileges or not privileges.can_promote_members:
                raise PermissionError("Для изменения тега администратора нужны права на добавление администраторов.")
            await app.set_administrator_title(msg.chat.id, user.id, tag)
        else:
            await app.set_chat_member_tag(msg.chat.id, user.id, tag)

        await msg.edit("✅ Member tag обновлён." if tag else "✅ Member tag удалён.")

    @mod.cmd(["mute", "ro"])
    async def mute(_, msg: Message):
        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        error = _require_restrictable_chat(msg)
        if error:
            return await msg.edit(f"⚠️ {error}")
        _, member = await _target(msg)
        if member.user.id == app.me.id:
            raise ValueError("Нельзя ограничить самого себя.")
        seconds = _duration(parts[1] if len(parts) > 1 else None)
        await app.restrict_chat_member(
            msg.chat.id,
            member.user.id,
            ChatPermissions(
                can_send_messages=False,
                can_send_audios=False,
                can_send_documents=False,
                can_send_photos=False,
                can_send_videos=False,
                can_send_video_notes=False,
                can_send_voice_notes=False,
                can_send_polls=False,
                can_add_web_page_previews=False,
            ),
            _until_date(seconds),
        )
        await msg.edit("✅ Мут выдан." + (f" На {parts[1]}." if len(parts) > 1 else " Навсегда."))

    @mod.cmd(["unmute", "unro"])
    async def unmute(_, msg: Message):
        error = _require_restrictable_chat(msg)
        if error:
            return await msg.edit(f"⚠️ {error}")
        _, member = await _target(msg)
        await app.restrict_chat_member(
            msg.chat.id,
            member.user.id,
            ChatPermissions(
                can_send_messages=True,
                can_send_audios=True,
                can_send_documents=True,
                can_send_photos=True,
                can_send_videos=True,
                can_send_video_notes=True,
                can_send_voice_notes=True,
                can_send_polls=True,
                can_add_web_page_previews=True,
                can_change_info=True,
                can_invite_users=True,
                can_pin_messages=True,
                can_manage_topics=True,
            ),
        )
        await msg.edit("✅ Мут снят.")

    @mod.cmd("ban")
    async def ban(_, msg: Message):
        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        error = _require_restrictable_chat(msg)
        if error:
            return await msg.edit(f"⚠️ {error}")
        _, member = await _target(msg)
        if member.user.id == app.me.id:
            raise ValueError("Нельзя заблокировать самого себя.")
        seconds = _duration(parts[1] if len(parts) > 1 else None)
        await app.ban_chat_member(msg.chat.id, member.user.id, _until_date(seconds))
        await msg.edit("✅ Участник заблокирован." + (f" На {parts[1]}." if len(parts) > 1 else " Навсегда."))

    @mod.cmd("unban")
    async def unban(_, msg: Message):
        error = _require_restrictable_chat(msg)
        if error:
            return await msg.edit(f"⚠️ {error}")
        reply = msg.reply_to_message
        if not reply or not reply.from_user:
            return await msg.edit("⚠️ Ответь на сообщение пользователя, которого нужно разблокировать.")
        await app.unban_chat_member(msg.chat.id, reply.from_user.id)
        await msg.edit("✅ Участник разблокирован.")

    @mod.cmd("kick")
    async def kick(_, msg: Message):
        error = _require_restrictable_chat(msg)
        if error:
            return await msg.edit(f"⚠️ {error}")
        user, _ = await _target(msg)
        if user.id == app.me.id:
            raise ValueError("Нельзя удалить самого себя.")
        await app.ban_chat_member(msg.chat.id, user.id)
        await app.unban_chat_member(msg.chat.id, user.id)
        await msg.edit("✅ Участник удалён из чата.")

    @mod.cmd(["del", "delete"])
    async def delete_message(_, msg: Message):
        reply = msg.reply_to_message
        if not reply:
            raise ValueError("Ответь на сообщение, которое нужно удалить.")
        await app.delete_messages(msg.chat.id, [reply.id, msg.id])

    @mod.cmd("pin")
    async def pin(_, msg: Message):
        reply = msg.reply_to_message
        if not reply:
            raise ValueError("Ответь на сообщение, которое нужно закрепить.")
        await app.pin_chat_message(msg.chat.id, reply.id, disable_notification=True)
        await msg.edit("✅ Сообщение закреплено.")

    @mod.cmd("unpin")
    async def unpin(_, msg: Message):
        if msg.reply_to_message:
            await app.unpin_chat_message(msg.chat.id, msg.reply_to_message.id)
        else:
            await app.unpin_chat_message(msg.chat.id)
        await msg.edit("✅ Сообщение откреплено.")

    @mod.cmd("purge")
    async def purge(_, msg: Message):
        parts = (msg.text or msg.caption or "").split(maxsplit=1)
        count = int(parts[1]) if len(parts) > 1 else 10
        if not 1 <= count <= 100:
            raise ValueError("Количество сообщений: целое число от 1 до 100.")
        messages = [message async for message in app.get_chat_history(msg.chat.id, limit=count + 1)]
        ids = [message.id for message in messages[:count]]
        if msg.id not in ids:
            ids.append(msg.id)
        await app.delete_messages(msg.chat.id, ids)

    @mod.cmd("clean")
    async def clean(_, msg: Message):
        start = msg.reply_to_message
        if not start:
            return await msg.edit("⚠️ Ответь на стартовое сообщение, начиная с которого нужно удалить сообщения.")

        messages = [message async for message in app.get_chat_history(msg.chat.id, limit=100)]
        ids = [message.id for message in messages if start.id <= message.id <= msg.id]
        if start.id not in ids:
            return await msg.edit("⚠️ Стартовое сообщение не найдено среди последних 100 сообщений.")
        if msg.id not in ids:
            ids.append(msg.id)
        await app.delete_messages(msg.chat.id, ids)
