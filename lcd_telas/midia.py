"""Fontes contínuas em thread: fundo de vídeo (ffmpeg em loop) e espectro de áudio (parec)."""
import subprocess
import threading
from pathlib import Path

from PIL import Image

try:
    import numpy as np
except ImportError:  # visualizador fica parado sem numpy
    np = None


class FundoImagem:
    def __init__(self, caminho: Path, tamanho: tuple[int, int]):
        with Image.open(caminho) as im:
            self._quadro = im.convert("RGB").resize(tamanho)

    def quadro(self) -> Image.Image:
        return self._quadro.copy()

    def parar(self) -> None:
        pass


def quadro_unico(caminho: Path, tamanho: tuple[int, int], segundo: float = 1.0) -> Image.Image:
    """Um quadro do vídeo (ou a própria imagem), para prévia sem deixar o ffmpeg rodando."""
    if caminho.suffix.lower() != ".mp4":
        return FundoImagem(caminho, tamanho).quadro()
    cmd = ["ffmpeg", "-loglevel", "error", "-ss", str(segundo), "-i", str(caminho), "-frames:v", "1",
           "-vf", f"scale={tamanho[0]}:{tamanho[1]}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    dados = subprocess.run(cmd, capture_output=True, timeout=15).stdout
    if len(dados) < tamanho[0] * tamanho[1] * 3:
        return Image.new("RGB", tamanho)
    return Image.frombytes("RGB", tamanho, dados[: tamanho[0] * tamanho[1] * 3])


class FundoVideo:
    """Decodifica o vídeo em loop no ritmo nativo e guarda só o quadro mais recente."""

    def __init__(self, caminho: Path, tamanho: tuple[int, int], fps: int):
        self.tamanho = tamanho
        self._bytes = tamanho[0] * tamanho[1] * 3
        self._ultimo = Image.new("RGB", tamanho)
        self._parar = threading.Event()
        cmd = ["ffmpeg", "-loglevel", "error", "-stream_loop", "-1", "-re", "-i", str(caminho),
               "-vf", f"fps={fps},scale={tamanho[0]}:{tamanho[1]}", "-an",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        threading.Thread(target=self._ler, daemon=True, name="fundo-video").start()

    def _ler(self) -> None:
        while not self._parar.is_set():
            dados = self._proc.stdout.read(self._bytes)
            if len(dados) < self._bytes:
                return
            self._ultimo = Image.frombytes("RGB", self.tamanho, dados)

    def quadro(self) -> Image.Image:
        return self._ultimo.copy()

    def parar(self) -> None:
        self._parar.set()
        self._proc.kill()
        self._proc.wait()


class Espectro:
    """Captura o monitor da saída de áudio padrão e entrega níveis 0..1 por banda."""

    TAXA, JANELA = 44100, 2048

    def __init__(self):
        self.niveis = None if np is None else np.zeros(64)
        self._parar = threading.Event()
        self._proc = None
        if np is not None:
            cmd = ["parec", "--device=@DEFAULT_MONITOR@", "--format=s16le", f"--rate={self.TAXA}",
                   "--channels=1", "--latency-msec=30"]
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
            threading.Thread(target=self._ler, daemon=True, name="espectro").start()

    def _ler(self) -> None:
        bordas = np.geomspace(40, 16000, 65)
        freqs = np.fft.rfftfreq(self.JANELA, 1 / self.TAXA)
        indices = np.searchsorted(freqs, bordas)
        janela = np.hanning(self.JANELA)
        while not self._parar.is_set():
            dados = self._proc.stdout.read(self.JANELA * 2)
            if len(dados) < self.JANELA * 2:
                return
            amostras = np.frombuffer(dados, dtype="<i2") / 32768.0
            mag = np.abs(np.fft.rfft(amostras * janela))
            bandas = np.array([mag[a:max(b, a + 1)].mean() for a, b in zip(indices[:-1], indices[1:])])
            novo = np.clip(np.log10(1 + bandas * 4) / 1.6, 0, 1)
            self.niveis = np.maximum(novo, self.niveis * 0.82)

    def bandas(self, n: int) -> list[float]:
        if self.niveis is None or n <= 0:
            return [0.0] * max(n, 0)
        return list(np.interp(np.linspace(0, 63, n), np.arange(64), self.niveis))

    def parar(self) -> None:
        self._parar.set()
        if self._proc:
            self._proc.kill()
            self._proc.wait()
