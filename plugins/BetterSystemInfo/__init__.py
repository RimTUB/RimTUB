from utils import *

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

from pyrogram.types import Message


def _psutil():
    import psutil
    return psutil


def _pil():
    from PIL import Image, ImageDraw, ImageFont
    return Image, ImageDraw, ImageFont


E_CHART = emoji(5174983383163339593, "📈")
E_CPU = emoji(5172869086727635492, "🔲")
E_GPU = emoji(5174870983869203111, "🎮")
E_RAM = emoji(5174693704799093859, "🧠")
E_DISK = emoji(5172884106228269676, "💾")
E_NETWORK = emoji(5172888203627070189, "🌐")
E_SYSTEM = emoji(5172685498350567983, "🖥️")
E_TOOLS = emoji(5172474181664637769, "🗄️")
E_CODE = emoji(5174912572037530196, "💻")
E_MONITOR = emoji(5172909279031591716, "🖥️")




def _size(value):
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(value)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.2f} {unit}"
        value /= 1024


def _percent(value):
    return f"{value:.1f}%"


def _short(value, limit=120):
    value = str(value)
    return value if len(value) <= limit else value[:limit - 1] + "…"


def _font(size, bold=False):
    ImageFont = _pil()[2]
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


def _os_name():
    if os.path.exists("/etc/os-release"):
        try:
            values = {}
            with open("/etc/os-release", encoding="utf-8") as source:
                for line in source:
                    key, separator, value = line.partition("=")
                    if separator:
                        values[key] = value.strip().strip('"')
            if values.get("PRETTY_NAME"):
                return values["PRETTY_NAME"]
        except (OSError, UnicodeError):
            pass

    if platform.system() == "Windows":
        version = platform.win32_ver()[0]
        return f"Windows {version}" if version else "Windows"
    if platform.system() == "Darwin":
        return f"macOS {platform.mac_ver()[0]}".strip()
    return platform.platform()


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
        return " / ".join(f"{value:.2f}" for value in _psutil().getloadavg())
    except (AttributeError, OSError):
        return "not available"


def _temperatures():
    try:
        sensors = _psutil().sensors_temperatures()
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
    for name, addresses in _psutil().net_if_addrs().items():
        ips = [address.address for address in addresses if address.family in (socket.AF_INET, socket.AF_INET6)]
        if ips:
            rows.append(f"{name}: {', '.join(ips)}")
    return rows[:8] or ["not available"]


def _disks():
    result = []
    for partition in _psutil().disk_partitions(all=False):
        try:
            usage = _psutil().disk_usage(partition.mountpoint)
        except (OSError, PermissionError):
            continue
        result.append(f"{partition.device or partition.mountpoint}: {_size(usage.used)} / {_size(usage.total)} ({usage.percent:.1f}%)")
    return result or ["not available"]


def _process_info():
    process = _psutil().Process(os.getpid())
    with process.oneshot():
        return (
            f"PID {process.pid} · RSS {_size(process.memory_info().rss)} · "
            f"CPU {process.cpu_percent(None):.1f}% · threads {process.num_threads()}"
        )


def _dashboard(metrics):
    Image, ImageDraw, _ = _pil()
    width, height = 1800, 760
    bg, card, border = (11, 18, 32), (22, 32, 52), (51, 65, 85)
    white, muted = (241, 245, 249), (148, 163, 184)
    accents = ((56, 189, 248), (129, 140, 248), (244, 114, 182), (52, 211, 153))
    image = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(image)
    title = _font(48, True)
    heading = _font(28, True)
    small = _font(19)

    draw.text((70, 42), "RimTUB  ·  BETTER SYSTEM INFO", fill=white, font=title)
    draw.text((74, 105), datetime.now().strftime("%d.%m.%Y %H:%M:%S"), fill=muted, font=small)

    card_width, card_height = 810, 220
    for index, (name, value) in enumerate(metrics):
        x = 70 + (index % 2) * 850
        y = 170 + (index // 2) * 270
        color = accents[index]
        draw.rounded_rectangle((x, y, x + card_width, y + card_height), radius=22, fill=card, outline=border, width=2)
        draw.text((x + 25, y + 22), name, fill=white, font=heading)
        draw.text((x + 25, y + 72), f"{value:.1f}%", fill=color, font=title)
        bar_x, bar_y, bar_width = x + 25, y + 145, card_width - 50
        draw.rounded_rectangle((bar_x, bar_y, bar_x + bar_width, bar_y + 15), radius=8, fill=border)
        draw.rounded_rectangle((bar_x, bar_y, bar_x + int(bar_width * min(max(value, 0), 100) / 100), bar_y + 15), radius=8, fill=color)

    output = BytesIO()
    output.name = "rimtub-better-system-info.png"
    image.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output


async def main(app: Client, mod: Module):
    @mod.callback("bsinfo_full")
    async def show_full_info(call: C):
        report = call.extra_data.get("report")
        if not report:
            return await call.answer("Отчёт устарел, запусти .bsinfo ещё раз", show_alert=True)
        await call.answer("Отправляю полный отчёт")
        source_message = getattr(call, "message", None) or call.extra_data.get("message")
        if source_message is None:
            return await call.answer("Не удалось определить чат для отправки отчёта", show_alert=True)
        for offset in range(0, len(report), 4096):
            await app.send_message(
                source_message.chat.id,
                report[offset:offset + 4096],
                reply_to_message_id=source_message.id if offset == 0 else None,
            )

    @mod.cmd("bsinfo")
    async def better_system_info(_, msg: Message):
        psutil = _psutil()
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
            f"<b>CPU</b>  {cpu:.1f}%  ·  {cpu_count} cores ({physical_cpu_count} physical)\n"
            f"<b>RAM</b>  {_size(memory.used)} / {_size(memory.total)}  ·  {memory.percent:.1f}%\n"
            f"<b>Disk</b>  {_size(disk.used)} / {_size(disk.total)}  ·  {disk.percent:.1f}%\n"
            f"<b>Python</b>  {platform.python_version()} · {platform.python_implementation()}\n"
            f"<b>OS</b>  {platform.system()} {platform.release()} · {platform.machine()}\n"
            f"<b>Uptime</b>  {sec_to_str(int(time.time() - psutil.boot_time()))}"
        )
        expanded_plain = "\n".join((
            "<b>Hardware</b>",
            f"CPU model: {_short(_cpu_model())}",
            f"GPU: {_short(_gpu_info())}",
            f"Frequency: {frequency.current:.0f} MHz" if frequency else "Frequency: n/a",
            f"Load: {_load_average()} · temperature: {_short(_temperatures())}",
            f"CPU time: user {cpu_times.user:.1f}% · system {cpu_times.system:.1f}% · idle {cpu_times.idle:.1f}%",
            f"CPU flags: {_cpu_flags()}",
            "",
            "<b>Memory and storage</b>",
            f"RAM available: {_size(memory.available)} · cached: {_size(getattr(memory, 'cached', 0))}",
            f"Swap: {_size(swap.used)}/{_size(swap.total)} ({swap.percent:.1f}%)",
            f"Disk I/O: R {_size(disk_io.read_bytes)} · W {_size(disk_io.write_bytes)}",
            f"Disks: {'; '.join(_disks())}",
            "",
            "<b>Runtime and network</b>",
            f"Host: {socket.gethostname()} · kernel: {_short(platform.platform())}",
            f"Boot: {datetime.fromtimestamp(psutil.boot_time()).strftime('%d.%m.%Y %H:%M:%S')}",
            f"Network: ↑ {_size(network_io.bytes_sent)} · ↓ {_size(network_io.bytes_recv)} · packets {network_io.packets_sent:,}/{network_io.packets_recv:,}",
            f"Interfaces: {'; '.join(_network_interfaces())}",
            f"Processes: {len(psutil.pids())} · ping: {f'{ping:.1f} ms' if ping is not None else 'error'}",
            f"RimTUB: {_process_info()}",
            f"Executable: {sys.executable}",
            f"Working directory: {os.getcwd()}",
        ))
        uptime = sec_to_str(int(time.time() - psutil.boot_time()))
        base = "\n".join((
            f"{E_CHART} <b>Better System Info</b>",
            "",
            f"<b>{E_CPU} Производительность</b>",
            f"  ├ CPU: <b>{cpu:.1f}%</b>",
            f"  └ Ядра: {cpu_count} логических / {physical_cpu_count} физических",
            "",
            f"<b>{E_RAM} Память и диск</b>",
            f"  ├ RAM: <b>{_size(memory.used)}</b> из {_size(memory.total)} ({memory.percent:.1f}%)",
            f"  └ Диск: <b>{_size(disk.used)}</b> из {_size(disk.total)} ({disk.percent:.1f}%)",
            "",
            f"<b>{E_SYSTEM} Система</b>",
            f"  ├ ОС: {platform.system()} {platform.release()} ({platform.machine()})",
            f"  ├ Python: {platform.python_version()} · {platform.python_implementation()}",
            f"  └ Аптайм: {uptime}",
        ))
        expanded_plain = "\n".join((
            f"<b>{E_CPU} Аппаратное обеспечение</b>",
            f"  ├ Модель CPU: {_short(_cpu_model())}",
            f"  ├ GPU: {_short(_gpu_info())}",
            f"  ├ Частота CPU: {frequency.current:.0f} MHz" if frequency else "  ├ Частота CPU: n/a",
            f"  ├ Средняя нагрузка: {_load_average()}",
            f"  ├ Температуры: {_short(_temperatures())}",
            f"  ├ Время CPU: user {cpu_times.user:.1f}% · system {cpu_times.system:.1f}% · idle {cpu_times.idle:.1f}%",
            f"  └ Флаги CPU: {_cpu_flags()}",
            "",
            f"<b>{E_DISK} Память и накопители</b>",
            f"  ├ RAM доступно: {_size(memory.available)}",
            f"  ├ RAM cache: {_size(getattr(memory, 'cached', 0))}",
            f"  ├ Swap: {_size(swap.used)} из {_size(swap.total)} ({swap.percent:.1f}%)",
            f"  ├ Disk I/O: чтение {_size(disk_io.read_bytes)} · запись {_size(disk_io.write_bytes)}",
            "  └ Разделы:",
            *[f"     • {disk_info}" for disk_info in _disks()],
            "",
            f"<b>{E_NETWORK} Сеть и окружение</b>",
            f"  ├ Хост: {socket.gethostname()}",
            f"  ├ Ядро: {_short(platform.platform())}",
            f"  ├ Загрузка системы: {datetime.fromtimestamp(psutil.boot_time()).strftime('%d.%m.%Y %H:%M:%S')}",
            f"  ├ Трафик: ↑ {_size(network_io.bytes_sent)} · ↓ {_size(network_io.bytes_recv)}",
            f"  ├ Пакеты: отправлено {network_io.packets_sent:,} · получено {network_io.packets_recv:,}",
            "  ├ Интерфейсы:",
            *[f"     • {interface}" for interface in _network_interfaces()],
            f"  └ Ping: {f'{ping:.1f} ms' if ping is not None else 'ошибка'}",
            "",
            f"<b>{E_TOOLS} RimTUB</b>",
            f"  ├ Процессы: {len(psutil.pids())}",
            f"  ├ Процесс: {_process_info()}",
            f"  ├ Исполняемый файл: {sys.executable}",
            f"  └ Рабочая папка: {os.getcwd()}",
        ))
        base = "\n".join((
            "📊 <b>Better System Info</b>",
            "",
            "<b>⚡ Производительность</b>",
            f"  ├ CPU: <b>{cpu:.1f}%</b>",
            f"  └ Ядра: {cpu_count} логических / {physical_cpu_count} физических",
            "",
            "<b>💾 Память и диск</b>",
            f"  ├ RAM: <b>{_size(memory.used)}</b> из {_size(memory.total)} ({memory.percent:.1f}%)",
            f"  └ Диск: <b>{_size(disk.used)}</b> из {_size(disk.total)} ({disk.percent:.1f}%)",
            "",
            f"<b>⏱ Аптайм:</b> {uptime}",
        ))
        expanded_plain = "\n".join((
            "<b>🧩 Аппаратное обеспечение</b>",
            f"  ├ Модель CPU: {_short(_cpu_model())}",
            f"  ├ GPU: {_short(_gpu_info())}",
            f"  ├ Частота CPU: {frequency.current:.0f} MHz" if frequency else "  ├ Частота CPU: n/a",
            f"  ├ Средняя нагрузка: {_load_average()}",
            f"  ├ Температуры: {_short(_temperatures())}",
            f"  ├ Время CPU: user {cpu_times.user:.1f}% · system {cpu_times.system:.1f}% · idle {cpu_times.idle:.1f}%",
            f"  └ Флаги CPU: {_cpu_flags()}",
            "",
            "<b>💾 Память и накопители</b>",
            f"  ├ RAM доступно: {_size(memory.available)}",
            f"  ├ RAM cache: {_size(getattr(memory, 'cached', 0))}",
            f"  ├ Swap: {_size(swap.used)} из {_size(swap.total)} ({swap.percent:.1f}%)",
            f"  ├ Disk I/O: чтение {_size(disk_io.read_bytes)} · запись {_size(disk_io.write_bytes)}",
            "  └ Разделы:",
            *[f"     • {disk_info}" for disk_info in _disks()],
            "",
            "<b>🌐 Сеть и окружение</b>",
            f"  ├ ОС: {_os_name()}",
            f"  ├ Python: {platform.python_version()} · {platform.python_implementation()}",
            f"  ├ Хост: {socket.gethostname()}",
            f"  ├ Ядро: {_short(platform.platform())}",
            f"  ├ Загрузка системы: {datetime.fromtimestamp(psutil.boot_time()).strftime('%d.%m.%Y %H:%M:%S')}",
            f"  ├ Трафик: ↑ {_size(network_io.bytes_sent)} · ↓ {_size(network_io.bytes_recv)}",
            f"  ├ Пакеты: отправлено {network_io.packets_sent:,} · получено {network_io.packets_recv:,}",
            "  ├ Интерфейсы:",
            *[f"     • {interface}" for interface in _network_interfaces()],
            f"  └ Ping: {f'{ping:.1f} ms' if ping is not None else 'ошибка'}",
            "",
            "<b>🛠 RimTUB</b>",
            f"  ├ Процессы: {len(psutil.pids())}",
            f"  ├ Процесс: {_process_info()}",
            f"  ├ Исполняемый файл: {sys.executable}",
            f"  └ Рабочая папка: {os.getcwd()}",
        ))
        expanded = expanded_plain
        base = "\n".join((
            f"{E_CHART} <b>Better System Info</b>",
            "",
            f"<b>{E_CPU} Производительность</b>",
            f"  ├ CPU: <b>{cpu:.1f}%</b>",
            f"  └ Ядра: {cpu_count} логических / {physical_cpu_count} физических",
            "",
            f"<b>{E_RAM} Память и диск</b>",
            f"  ├ RAM: <b>{_size(memory.used)}</b> из {_size(memory.total)} ({memory.percent:.1f}%)",
            f"  └ Диск: <b>{_size(disk.used)}</b> из {_size(disk.total)} ({disk.percent:.1f}%)",
            "",
            f"<b>⏱ Аптайм:</b> {uptime}",
        ))
        base = (
            base
            .replace(E_CHART, "📊")
            .replace(E_CPU, "⚡")
            .replace(E_RAM, "💾")
        )
        expanded = (
            expanded_plain
            .replace("🧩", E_CPU)
            .replace("💾", E_DISK)
            .replace("🌐", E_NETWORK)
            .replace("🛠", E_TOOLS)
            .replace("GPU:", f"{E_GPU} GPU:")
            .replace("ОС:", f"{E_SYSTEM} ОС:")
        )
        expanded = "\n".join((
            f"{E_CPU} <b>АППАРАТНОЕ ОБЕСПЕЧЕНИЕ</b>",
            "",
            f"  ├ {E_CPU} <b>Модель CPU:</b> {_short(_cpu_model())}",
            f"  ├ {E_GPU} <b>GPU:</b> {_short(_gpu_info())}",
            f"  ├ {E_CPU} <b>Частота:</b> {frequency.current:.0f} MHz" if frequency else f"  ├ {E_CPU} <b>Частота:</b> n/a",
            f"  ├ {E_MONITOR} <b>Нагрузка:</b> {_load_average()}",
            f"  ├ {E_SYSTEM} <b>Температуры:</b> {_short(_temperatures())}",
            f"  ├ {E_CPU} <b>Время CPU:</b> user {cpu_times.user:.1f}% · system {cpu_times.system:.1f}% · idle {cpu_times.idle:.1f}%",
            f"  └ {E_CPU} <b>Флаги:</b> {_cpu_flags()}",
            "",
            f"{E_RAM} <b>ПАМЯТЬ И НАКОПИТЕЛИ</b>",
            "",
            f"  ├ {E_RAM} <b>Доступно RAM:</b> {_size(memory.available)}",
            f"  ├ {E_RAM} <b>RAM cache:</b> {_size(getattr(memory, 'cached', 0))}",
            f"  ├ {E_RAM} <b>Swap:</b> {_size(swap.used)} из {_size(swap.total)} ({swap.percent:.1f}%)",
            f"  ├ {E_DISK} <b>Disk I/O:</b> чтение {_size(disk_io.read_bytes)} · запись {_size(disk_io.write_bytes)}",
            f"  └ {E_DISK} <b>Разделы:</b>",
            *[f"     • {disk_info}" for disk_info in _disks()],
            "",
            f"{E_NETWORK} <b>СЕТЬ И ОКРУЖЕНИЕ</b>",
            "",
            f"  ├ {E_SYSTEM} <b>ОС:</b> {_os_name()}",
            f"  ├ {E_CODE} <b>Python:</b> {platform.python_version()} · {platform.python_implementation()}",
            f"  ├ {E_TOOLS} <b>Хост:</b> {socket.gethostname()}",
            f"  ├ {E_SYSTEM} <b>Ядро:</b> {_short(platform.platform())}",
            f"  ├ {E_TOOLS} <b>Загрузка:</b> {datetime.fromtimestamp(psutil.boot_time()).strftime('%d.%m.%Y %H:%M:%S')}",
            f"  ├ {E_NETWORK} <b>Трафик:</b> ↑ {_size(network_io.bytes_sent)} · ↓ {_size(network_io.bytes_recv)}",
            f"  ├ {E_NETWORK} <b>Пакеты:</b> отправлено {network_io.packets_sent:,} · получено {network_io.packets_recv:,}",
            f"  ├ {E_NETWORK} <b>Интерфейсы:</b>",
            *[f"     • {interface}" for interface in _network_interfaces()],
            f"  └ {E_NETWORK} <b>Ping:</b> {f'{ping:.1f} ms' if ping is not None else 'ошибка'}",
            "",
            f"{E_TOOLS} <b>RIMTUB</b>",
            "",
            f"  ├ {E_TOOLS} <b>Процессы:</b> {len(psutil.pids())}",
            f"  ├ {E_TOOLS} <b>Процесс:</b> {_process_info()}",
            f"  ├ {E_CODE} <b>Исполняемый файл:</b> {sys.executable}",
            f"  └ {E_CODE} <b>Рабочая папка:</b> {os.getcwd()}",
        ))
        report = expanded
        chart = _dashboard((('CPU', cpu), ('RAM', memory.percent), ('Swap', swap.percent), ('Disk', disk.percent)))
        buttons = Buttons([[
            Button("Показать всё", callback_data="bsinfo_full", extra_data={"report": report}),
        ]])
        await mod.send_buttons(
            msg.chat.id,
            base,
            buttons,
            photo=chart,
            caption=base,
            message_thread_id=msg.message_thread_id,
        )
        await msg.delete()
