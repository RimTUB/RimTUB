import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from io import BytesIO

import psutil
from PIL import Image, ImageDraw, ImageFont
from pyrogram.types import Message

from utils import Client, Module, bq, paste


def _size(value):
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(value)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.2f} {unit}"
        value /= 1024


def _percent(value):
    return f"{value:.1f}%"


def _font(size, bold=False):
    paths = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    )
    for path in paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _cpu_model():
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as source:
            for line in source:
                if line.lower().startswith(("model name", "hardware")) and ":" in line:
                    return line.split(":", 1)[1].strip()
    except (OSError, UnicodeError):
        pass
    return platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER", "Unknown")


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
    return "Unknown / not exposed"


def _cpu_flags():
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as source:
            for line in source:
                if line.lower().startswith(("flags", "features")) and ":" in line:
                    flags = line.split(":", 1)[1].split()
                    return ", ".join(flags[:20]) + ("…" if len(flags) > 20 else "")
    except (OSError, UnicodeError):
        pass
    return "not available"


def _load_average():
    try:
        return " / ".join(f"{value:.2f}" for value in psutil.getloadavg())
    except (AttributeError, OSError):
        return "not available"


def _temperatures():
    try:
        sensors = psutil.sensors_temperatures()
    except (AttributeError, OSError):
        return "not available"
    values = []
    for name, entries in sensors.items():
        for entry in entries[:2]:
            if entry.current is not None:
                values.append(f"{name}: {entry.current:.1f}°C")
    return ", ".join(values[:5]) or "not available"


def _network_interfaces():
    rows = []
    for name, addresses in psutil.net_if_addrs().items():
        ips = [address.address for address in addresses if address.family in (socket.AF_INET, socket.AF_INET6)]
        if ips:
            rows.append(f"{name}: {', '.join(ips)}")
    return rows[:8] or ["not available"]


def _disks():
    result = []
    for partition in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(partition.mountpoint)
        except (OSError, PermissionError):
            continue
        result.append(f"{partition.device or partition.mountpoint}: {_size(usage.used)} / {_size(usage.total)} ({usage.percent:.1f}%)")
    return result or ["not available"]


def _process_info():
    process = psutil.Process(os.getpid())
    with process.oneshot():
        return (
            f"PID {process.pid} · RSS {_size(process.memory_info().rss)} · "
            f"CPU {process.cpu_percent(None):.1f}% · threads {process.num_threads()}"
        )


def _dashboard(metrics, sections):
    width, height = 1800, 1500
    bg, card, border = (11, 18, 32), (22, 32, 52), (51, 65, 85)
    white, muted = (241, 245, 249), (148, 163, 184)
    accents = ((56, 189, 248), (129, 140, 248), (244, 114, 182), (52, 211, 153))
    image = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(image)
    title = _font(48, True)
    heading = _font(28, True)
    body = _font(23)
    small = _font(19)

    draw.text((70, 42), "RimTUB  ·  BETTER SYSTEM INFO", fill=white, font=title)
    draw.text((74, 105), datetime.now().strftime("%d.%m.%Y %H:%M:%S"), fill=muted, font=small)

    card_width, card_height = 395, 190
    for index, (name, value) in enumerate(metrics):
        x = 70 + (index % 4) * 425
        y = 155
        color = accents[index]
        draw.rounded_rectangle((x, y, x + card_width, y + card_height), radius=22, fill=card, outline=border, width=2)
        draw.text((x + 25, y + 22), name, fill=white, font=heading)
        draw.text((x + 25, y + 72), f"{value:.1f}%", fill=color, font=title)
        bar_x, bar_y, bar_width = x + 25, y + 145, card_width - 50
        draw.rounded_rectangle((bar_x, bar_y, bar_x + bar_width, bar_y + 15), radius=8, fill=border)
        draw.rounded_rectangle((bar_x, bar_y, bar_x + int(bar_width * min(max(value, 0), 100) / 100), bar_y + 15), radius=8, fill=color)

    for index, (heading_text, lines) in enumerate(sections):
        column = index % 2
        row = index // 2
        x, y = 70 + column * 850, 390 + row * 340
        draw.rounded_rectangle((x, y, x + 810, y + 300), radius=22, fill=card, outline=border, width=2)
        draw.text((x + 25, y + 20), heading_text, fill=white, font=heading)
        current_y = y + 70
        for line in lines[:9]:
            for chunk in (line[i:i + 88] for i in range(0, len(line), 88)):
                draw.text((x + 25, current_y), chunk, fill=muted, font=body)
                current_y += 30
                if current_y > y + 270:
                    break
            if current_y > y + 270:
                break

    output = BytesIO()
    output.name = "rimtub-better-system-info.png"
    image.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output


async def main(app: Client, mod: Module):
    @mod.cmd("bsinfo")
    async def better_system_info(_, msg: Message):
        started = time.perf_counter()
        cpu = psutil.cpu_percent()
        cpu_times = psutil.cpu_times_percent()
        memory = psutil.virtual_memory()
        swap = psutil.swap_memory()
        disk = psutil.disk_usage(os.path.abspath(os.sep))
        disk_io = psutil.disk_io_counters()
        network_io = psutil.net_io_counters()
        cpu_count = psutil.cpu_count(logical=True) or 0
        physical_cpu_count = psutil.cpu_count(logical=False) or 0
        frequency = psutil.cpu_freq()

        try:
            await app.get_me()
            ping = (time.perf_counter() - started) * 1000
        except (OSError, TimeoutError):
            ping = None

        base = (
            "📊 <b>Better System Info</b>\n\n"
            f"🔧 CPU: {cpu:.1f}% | cores {cpu_count} (physical {physical_cpu_count})\n"
            f"📊 RAM: {_size(memory.used)}/{_size(memory.total)} ({memory.percent:.1f}%)\n"
            f"💾 Disk: {_size(disk.used)}/{_size(disk.total)} ({disk.percent:.1f}%)\n"
            f"🐍 Python: {platform.python_version()} | {platform.python_implementation()}\n"
            f"🖥 OS: {platform.system()} {platform.release()} | {platform.machine()}\n"
            f"🕒 Uptime: {_size(time.time() - psutil.boot_time())}"
        )
        expanded_plain = "\n".join((
            "<b>Hardware</b>",
            f"CPU model: {_cpu_model()}",
            f"CPU frequency: {frequency.current:.0f} MHz" if frequency else "CPU frequency: not available",
            f"GPU: {_gpu_info()}",
            f"CPU time: user {cpu_times.user:.1f}% · system {cpu_times.system:.1f}% · idle {cpu_times.idle:.1f}%",
            f"CPU load average: {_load_average()}",
            f"Temperatures: {_temperatures()}",
            f"CPU flags: {_cpu_flags()}",
            "",
            "<b>Memory and storage</b>",
            f"RAM available: {_size(memory.available)} · cached: {_size(getattr(memory, 'cached', 0))}",
            f"Swap: {_size(swap.used)}/{_size(swap.total)} ({swap.percent:.1f}%)",
            f"Disk I/O: read {_size(disk_io.read_bytes)} · write {_size(disk_io.write_bytes)}",
            f"Disks: {'; '.join(_disks())}",
            "",
            "<b>Runtime and network</b>",
            f"Hostname: {socket.gethostname()}",
            f"Kernel: {platform.platform()}",
            f"Boot: {datetime.fromtimestamp(psutil.boot_time()).strftime('%d.%m.%Y %H:%M:%S')}",
            f"Network: ↑ {_size(network_io.bytes_sent)} · ↓ {_size(network_io.bytes_recv)} · packets {network_io.packets_sent:,}/{network_io.packets_recv:,}",
            f"Interfaces: {'; '.join(_network_interfaces())}",
            f"Processes: {len(psutil.pids())} · RimTUB: {_process_info()}",
            f"Ping API: {f'{ping:.2f} ms' if ping is not None else 'error'}",
            f"Executable: {sys.executable}",
            f"Working directory: {os.getcwd()}",
        ))
        expanded = bq(expanded_plain, expandable=True, escape_html=False)
        report = f"{base}\n\n{expanded}"

        sections = (
            ("Hardware", [f"CPU  {_cpu_model()}", f"GPU  {_gpu_info()}", f"Frequency  {frequency.current:.0f} MHz" if frequency else "Frequency  n/a", f"Load  {_load_average()}"]),
            ("Runtime", [f"OS  {platform.platform()}", f"Python  {platform.python_version()} ({platform.python_implementation()})", f"Host  {socket.gethostname()}", f"PID  {os.getpid()}"]),
            ("Memory / storage", [f"RAM  {_size(memory.used)} / {_size(memory.total)}", f"Available  {_size(memory.available)}", f"Swap  {_size(swap.used)} / {_size(swap.total)}", f"Disk I/O  R {_size(disk_io.read_bytes)} · W {_size(disk_io.write_bytes)}"]),
            ("Network / process", [f"Traffic  ↑ {_size(network_io.bytes_sent)} · ↓ {_size(network_io.bytes_recv)}", f"Packets  {network_io.packets_sent:,} / {network_io.packets_recv:,}", f"Interfaces  {len(_network_interfaces())}", _process_info()]),
        )
        chart = _dashboard((('CPU', cpu), ('RAM', memory.percent), ('Swap', swap.percent), ('Disk', disk.percent)), sections)

        if len(report) > 1024:
            caption = f"{base}\n\n📊 Подробный dashboard внутри изображения\nПолный текст: {await paste(report)}"
        else:
            caption = report
        await msg.reply_photo(chart, caption=caption[:1024])
        await msg.delete()
