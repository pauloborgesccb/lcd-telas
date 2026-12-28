"""Coleta de telemetria do host: CPU, GPU NVIDIA (NVML), RAM, NVMe, discos e rede."""
import time
from dataclasses import dataclass, field
from pathlib import Path

import psutil

try:
    import pynvml

    pynvml.nvmlInit()
    _GPU = pynvml.nvmlDeviceGetHandleByIndex(0)
    GPU_NOME = pynvml.nvmlDeviceGetName(_GPU).replace("NVIDIA GeForce ", "")
except Exception:
    _GPU, GPU_NOME = None, "GPU"


@dataclass
class Amostra:
    cpu_uso: float = 0.0
    cpu_temp: float = 0.0
    cpu_freq: float = 0.0
    gpu_uso: float = 0.0
    gpu_temp: float = 0.0
    gpu_watts: float = 0.0
    gpu_mem_usada: float = 0.0
    gpu_mem_total: float = 0.0
    gpu_fan: float = 0.0
    ram_uso: float = 0.0
    ram_usada: float = 0.0
    ram_total: float = 0.0
    nvme_temp: float = 0.0
    rede_rx: float = 0.0
    rede_tx: float = 0.0
    cpu_watts: float | None = None
    gpu_freq: float = 0.0
    discos: dict = field(default_factory=dict)
    clima_min: float | None = None
    clima_max: float | None = None


RAPL = Path("/sys/class/powercap/intel-rapl:0/energy_uj")


class Coletor:
    def __init__(self, discos: dict[str, str] | None = None, clima=None):
        self.discos = discos or {}
        self.clima = clima
        self._rapl = self._ler_rapl()
        psutil.cpu_percent()
        self._rede = psutil.net_io_counters()
        self._t = time.monotonic()

    @staticmethod
    def _ler_rapl() -> int | None:
        try:
            return int(RAPL.read_text())
        except (OSError, ValueError):
            return None

    @staticmethod
    def _temp(chip: str, rotulo: str | None = None) -> float:
        sensores = psutil.sensors_temperatures().get(chip, [])
        valores = [s.current for s in sensores if rotulo is None or s.label == rotulo]
        return max(valores, default=0.0)

    def coletar(self) -> Amostra:
        a = Amostra()
        a.cpu_uso = psutil.cpu_percent()
        a.cpu_temp = self._temp("coretemp", "Package id 0")
        freq = psutil.cpu_freq()
        a.cpu_freq = freq.current / 1000 if freq else 0.0
        mem = psutil.virtual_memory()
        a.ram_uso, a.ram_usada, a.ram_total = mem.percent, mem.used / 2**30, mem.total / 2**30
        a.nvme_temp = self._temp("nvme")

        agora, rede = time.monotonic(), psutil.net_io_counters()
        dt = max(agora - self._t, 1e-3)
        a.rede_rx = (rede.bytes_recv - self._rede.bytes_recv) / dt / 2**20
        a.rede_tx = (rede.bytes_sent - self._rede.bytes_sent) / dt / 2**20
        energia = self._ler_rapl()
        if energia is not None and self._rapl is not None and energia >= self._rapl:
            a.cpu_watts = (energia - self._rapl) / dt / 1e6
        self._rede, self._t, self._rapl = rede, agora, energia

        if self.clima:
            a.clima_min, a.clima_max = self.clima.minima, self.clima.maxima

        for letra, ponto in self.discos.items():
            try:
                a.discos[letra] = psutil.disk_usage(ponto).percent
            except OSError:
                pass

        if _GPU:
            try:
                a.gpu_uso = pynvml.nvmlDeviceGetUtilizationRates(_GPU).gpu
                a.gpu_temp = pynvml.nvmlDeviceGetTemperature(_GPU, pynvml.NVML_TEMPERATURE_GPU)
                a.gpu_watts = pynvml.nvmlDeviceGetPowerUsage(_GPU) / 1000
                mem_gpu = pynvml.nvmlDeviceGetMemoryInfo(_GPU)
                a.gpu_mem_usada, a.gpu_mem_total = mem_gpu.used / 2**30, mem_gpu.total / 2**30
                a.gpu_freq = pynvml.nvmlDeviceGetClockInfo(_GPU, pynvml.NVML_CLOCK_GRAPHICS)
                a.gpu_fan = pynvml.nvmlDeviceGetFanSpeed(_GPU)
            except pynvml.NVMLError:
                pass
        return a
