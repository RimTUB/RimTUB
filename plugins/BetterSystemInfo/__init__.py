import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
from io import BytesIO
from datetime import datetime

import psutil
from PIL import Image, ImageDraw, ImageFont
from pyrogram.types import Message

from utils import *


def _size(value):
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(value)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.2f} {unit}"
        value /= 1024


def _percent(value):
    return f"{value:.1f}%"


def _cpu_frequency():
    frequency = psutil.cpu_freq()
    if not frequency:
        return "недоступна"
    return f"{frequency.current:.0f} MHz (min {frequency.min:.0f}, max {frequency.max:.0f})"


def _cpu_model():
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as source:
            for line in source:
                if line.lower().startswith(("model name", "hardware")) and ":" in line:
                    return line.split(":", 1)[1].strip()
    except (OSError, UnicodeError):
        pass
    return platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER", "недоступна")


def _gpu_info():
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        try:
            result = subprocess.run(
                [nvidia_smi, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=3, check=False,
            )
            rows = [row.strip() for row in result.stdout.splitlines() if row.strip()]
            if rows:
                return " | ".join(rows[:4])
        except (OSError, subprocess.SubprocessError):
            pass

    lspci = shutil.which("lspci")
    if lspci:
        try:
            result = subprocess.run([lspci], capture_output=True, text=True, timeout=3, check=False)
            rows = [row for row in result.stdout.splitlines() if re.search(r"vga|3d controller|display", row, re.I)]
            if rows:
                return " | ".join(row.split(": ", 1)[-1] for row in rows[:4])
        except (OSError, subprocess.SubprocessError):
            pass
    return "недоступна"


def _cpu_stats():
    stats = psutil.cpu_stats()
    return f"ctx {stats.ctx_switches:,} | irq {stats.interrupts:,} | softirq {stats.soft_interrupts:,}"


def _cpu_flags():
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as source:
            for line in source:
                if line.lower().startswith(("flags", "features")) and ":" in line:
                    flags = line.split(":", 1)[1].split()
                    return ", ".join(flags[:18]) + ("…" if len(flags) > 18 else "")
    except (OSError, UnicodeError):
        pass
    return "недоступны"


def _network_info():
    rows = []
    for name, addresses in psutil.net_if_addrs().items():
        values = [address.address for address in addresses if address.family in (socket.AF_INET, socket.AF_INET6)]
        if values:
            rows.append(f"{name}: {', '.join(values)}")
    return "\n".join(rows[:8]) or "недоступны"


def _load_average():
    try:
        loads = psutil.getloadavg()
    except (AttributeError, OSError):
        return "недоступна"
    return " / ".join(f"{load:.2f}" for load in loads)


def _battery():
    try:
        battery = psutil.sensors_battery()
    except (AttributeError, OSError):
        return "недоступна"
    if not battery:
        return "недоступна"
    state = "заряжается" if battery.power_plugged else "от батареи"
    return f"{battery.percent:.0f}% ({state})"


def _temperatures():
    try:
        sensors = psutil.sensors_temperatures()
    except (AttributeError, OSError):
        return "недоступны"
    values = []
    for name, entries in sensors.items():
        for entry in entries[:2]:
            if entry.current is not None:
                values.append(f"{name}: {entry.current:.1f}°C")
    return ", ".join(values[:4]) or "недоступны"


def _disk_partitions():
    result = []
    for partition in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(partition.mountpoint)
        except (OSError, PermissionError):
            continue
        result.append(
            f"{partition.device or partition.mountpoint}: {_size(usage.used)}/{_size(usage.total)} "
            f"({_percent(usage.percent)}) [{partition.fstype or 'unknown'}]"
        )
    return result or ["недоступны"]


def _process_info():
    process = psutil.Process(os.getpid())
    with process.oneshot():
        return (
            f"PID: {process.pid}\n"
            f"RSS: {_size(process.memory_info().rss)}\n"
            f"CPU: {_percent(process.cpu_percent(None))}\n"
            f"Потоки: {process.num_threads()}"
        )


def _system_chart(values):
    width, height = 1200, 720
    background = (15, 23, 42)
    panel = (30, 41, 59)
    text = (226, 232, 240)
    muted = (148, 163, 184)
    colors = ((56, 189, 248), (129, 140, 248), (244, 114, 182), (52, 211, 153))

    image = Image.new("RGB", (width, height), background)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=30)
    small_font = ImageFont.load_default(size=22)
    title_font = ImageFont.load_default(size=42)

    draw.text((55, 42), "RimTUB · System dashboard", fill=text, font=title_font)
    draw.text((58, 95), datetime.now().strftime("%d.%m.%Y %H:%M:%S"), fill=muted, font=small_font)

    card_width, card_height = 510, 220
    positions = ((55, 155), (635, 155), (55, 420), (635, 420))
    for (name, value), (x, y), color in zip(values, positions, colors):
        draw.rounded_rectangle((x, y, x + card_width, y + card_height), radius=24, fill=panel)
        draw.text((x + 28, y + 24), name, fill=text, font=font)
        draw.text((x + 28, y + 78), f"{value:.1f}%", fill=color, font=title_font)
        bar_x, bar_y = x + 28, y + 155
        bar_width = card_width - 56
        draw.rounded_rectangle((bar_x, bar_y, bar_x + bar_width, bar_y + 18), radius=9, fill=(51, 65, 85))
        draw.rounded_rectangle(
            (bar_x, bar_y, bar_x + int(bar_width * min(max(value, 0), 100) / 100), bar_y + 18),
            radius=9,
            fill=color,
        )
        draw.text((bar_x, bar_y + 32), "current utilization", fill=muted, font=small_font)

    output = BytesIO()
    output.name = "rimtub-system-dashboard.png"
    image.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output


async def main(app: Client, mod: Module):
    @mod.cmd("bsinfo")
    async def better_system_info(_, msg: Message):
        started = time.perf_counter()
        memory = psutil.virtual_memory()
        swap = psutil.swap_memory()
        disk = psutil.disk_usage(os.path.abspath(os.sep))
        cpu_usage = psutil.cpu_percent()
        cpu_times = psutil.cpu_times_percent()
        disk_io = psutil.disk_io_counters()
        network_io = psutil.net_io_counters()
        cpu_count = psutil.cpu_count(logical=True) or 0
        physical_cpu_count = psutil.cpu_count(logical=False) or 0

        try:
            await app.get_me()
            ping = (time.perf_counter() - started) * 1000
        except (OSError, TimeoutError):
            ping = None

        base = (
            "📊 <b>Базовая системная информация</b>\n\n"
            f"🔧 CPU: {psutil.cpu_percent()}% | ядер: {cpu_count} (физ. {physical_cpu_count})\n"
            f"📊 Память: {_size(memory.used)}/{_size(memory.total)} ({_percent(memory.percent)})\n"
            f"💾 Диск: {_size(disk.used)}/{_size(disk.total)} ({_percent(disk.percent)})\n"
            f"🐍 Python: {platform.python_version()} | {platform.python_implementation()}\n"
            f"🖥 ОС: {platform.system()} {platform.release()} | {platform.machine()}\n"
            f"🕒 Аптайм: {int(time.time() - psutil.boot_time())} сек."
        )

        expanded = (
            f"CPU model: {_cpu_model()}\n"
            f"GPU: {_gpu_info()}\n"
            f"CPU stats: {_cpu_stats()}\n"
            f"CPU flags: {_cpu_flags()}\n"
            f"CPU time: user {cpu_times.user:.1f}% | system {cpu_times.system:.1f}% | idle {cpu_times.idle:.1f}%\n"
            f"RAM available: {_size(memory.available)} | cached: {_size(getattr(memory, 'cached', 0))}\n"
            f"Network: ↑ {_size(network_io.bytes_sent)} | ↓ {_size(network_io.bytes_recv)} | packets: {network_io.packets_sent:,}/{network_io.packets_recv:,}\n"
            f"Disk I/O: read {_size(disk_io.read_bytes)} | write {_size(disk_io.write_bytes)}\n"
            f"Interfaces:\n{_network_info()}\n"
            "<b>Расширенная информация</b>\n\n"
            f"🌐 Hostname: {socket.gethostname()}\n"
            f"🧬 Kernel: {platform.platform()}\n"
            f"📅 Запуск ОС: {datetime.fromtimestamp(psutil.boot_time()).strftime('%d.%m.%Y %H:%M:%S')}\n"
            f"📈 Load average: {_load_average()}\n"
            f"⚙️ Частота CPU: {_cpu_frequency()}\n"
            f"🔋 Батарея: {_battery()}\n"
            f"🌡 Температуры: {_temperatures()}\n"
            f"💿 Swap: {_size(swap.used)}/{_size(swap.total)} ({_percent(swap.percent)})\n"
            f"🧵 Процессы: {len(psutil.pids())}\n"
            f"📡 Сеть: ↑ {_size(psutil.net_io_counters().bytes_sent)} | ↓ {_size(psutil.net_io_counters().bytes_recv)}\n"
            f"⚡ Ping API: {f'{ping:.2f} ms' if ping is not None else 'ошибка'}\n\n"
            f"<b>Процесс RimTUB</b>\n{_process_info()}\n\n"
            "<b>Разделы диска</b>\n" + "\n".join(_disk_partitions()) + "\n\n"
            f"📦 PID процесса: {os.getpid()}\n"
            f"📁 Рабочая директория: {os.getcwd()}\n"
            f"🧩 Архитектура: {platform.architecture()[0]}"
        )

        expanded = bq(expanded, expandable=True, escape_html=False)
        text = f"{base}\n\n{expanded}"

        chart = _system_chart((
            ("CPU", cpu_usage),
            ("RAM", memory.percent),
            ("Swap", swap.percent),
            ("Disk", disk.percent),
        ))
        if len(text) > 1024:
            full_report = await paste(text)
            caption = f"{base}\n\nПолный отчёт: {full_report}"
        else:
            caption = text
        await msg.reply_photo(chart, caption=caption[:1024])
        await msg.delete()
