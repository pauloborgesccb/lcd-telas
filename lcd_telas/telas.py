"""Drivers das telas USB 33c3 (CDC ACM), sempre abertas pelo link em /dev/serial/by-id."""
import fcntl
import glob
import io
import json
import re
import termios
import time

import serial
from PIL import Image

# Padrões dos links persistentes; o número de série do HONGTAI muda de painel para painel.
PADRAO_VMAX = "/dev/serial/by-id/usb-HL_VMAX_*-if00"
PADRAO_HONGTAI = "/dev/serial/by-id/usb-HONGTAI_MONITOR_*-if00"

# Mesma convenção do Image.rotate (graus no sentido anti-horário), sem reamostrar.
TRANSPOSICAO = {
    90: Image.Transpose.ROTATE_90,
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_270,
}


class TelaErro(RuntimeError):
    pass


class Tela:
    """Interface comum: abrir() identifica o painel, enviar() manda um frame do tamanho de `tamanho`."""

    nome = "tela"
    padrao = ""
    baud = 115200
    intervalo = 1.0

    def __init__(self, porta: str | None = None):
        self.porta_fixa = porta
        self.porta = porta or self.padrao
        self.serial: serial.Serial | None = None
        self.tamanho = (0, 0)
        self.rotacao = 0
        self.max_kb = 0

    def localizar(self) -> str:
        """Porta fixa se informada; senão o primeiro link by-id que casar com o padrão da tela."""
        if self.porta_fixa:
            return self.porta_fixa
        achados = sorted(glob.glob(self.padrao))
        if not achados:
            raise TelaErro(f"{self.nome} não encontrada ({self.padrao})")
        return achados[0]

    def abrir(self) -> None:
        self.porta = self.localizar()
        self.serial = serial.Serial(self.porta, self.baud, timeout=0.5, write_timeout=5)
        fcntl.ioctl(self.serial.fileno(), termios.TIOCEXCL)
        self.identificar()

    def fechar(self) -> None:
        if self.serial:
            try:
                self.serial.close()
            finally:
                self.serial = None

    def _escrever(self, dados: bytes) -> None:
        self.serial.write(dados)
        self.serial.flush()

    def _ler_resposta(self, prazo: float = 2.0) -> bytes:
        fim, buf = time.monotonic() + prazo, b""
        while time.monotonic() < fim:
            parte = self.serial.read(4096)
            if parte:
                buf += parte
            elif buf.rstrip(b"\x00"):
                break
        return buf

    def codificar(self, img: Image.Image) -> bytes:
        if self.rotacao:
            img = img.transpose(TRANSPOSICAO[self.rotacao])
        for qualidade in (85, 75, 65, 55, 45):
            b = io.BytesIO()
            img.save(b, "JPEG", quality=qualidade)
            if not self.max_kb or b.tell() <= self.max_kb * 1024:
                return b.getvalue()
        return b.getvalue()

    def identificar(self) -> None:
        raise NotImplementedError

    def enviar(self, img: Image.Image) -> None:
        raise NotImplementedError


class TelaVmax(Tela):
    """Liketec Cygnus (firmware VMAXB16): JPEG cru 462x1920, refresh a cada <=3,5s."""

    nome = "liketec"
    padrao = PADRAO_VMAX
    baud = 9600

    def __init__(self, porta: str | None = None, rotacao: int = 90):
        super().__init__(porta)
        self.rotacao_montagem = rotacao

    def identificar(self) -> None:
        self.serial.dtr = self.serial.rts = True
        self.serial.reset_input_buffer()
        self._escrever(bytes.fromhex("f0a55a0f"))
        resp = self._ler_resposta()
        m = re.match(rb"^VMAXB16(\d{3,4})\*(\d{3,4})", resp)
        if not m:
            raise TelaErro(f"identidade VMAX desconhecida: {resp!r}")
        nativo = (int(m[1]), int(m[2]))
        self.rotacao = self.rotacao_montagem
        self.tamanho = nativo[::-1] if self.rotacao in (90, 270) else nativo

    def enviar(self, img: Image.Image) -> None:
        self._escrever(self.codificar(img))


class TelaHongtai(Tela):
    """Round5 Notus (HONGTAI TXW818): frames 55AA + JPEG com cabeçalho de tamanho, keepalive 0x11."""

    nome = "round5"
    padrao = PADRAO_HONGTAI
    baud = 2_000_000
    LIMPAR = b"\xff\xd9\xff\xd9" + b"\x00" * 4
    INFO, BRILHO, KEEPALIVE = 0x06, 0x03, 0x11

    @staticmethod
    def _checksum(d: bytes) -> bytes:
        return (sum(d) & 0xFFFF).to_bytes(2, "little")

    def _comando(self, op: int, payload: bytes = b"") -> None:
        corpo = b"\x55\xaa" + (len(payload) + 7).to_bytes(2, "little") + bytes([op]) + payload
        self._escrever(corpo + self._checksum(corpo))

    def identificar(self) -> None:
        self._escrever(self.LIMPAR)
        time.sleep(0.3)
        self.serial.reset_input_buffer()
        self._comando(self.INFO)
        resp = self._ler_resposta(3.0)
        try:
            dados = json.loads(resp[5:-2].decode("utf8"))["data"]
        except (ValueError, KeyError) as e:
            raise TelaErro(f"resposta HONGTAI inválida: {resp[:40].hex()}") from e
        self.tamanho = (int(dados["width"]), int(dados["height"]))
        self.rotacao = int(dados.get("angle") or 0)
        if self.rotacao in (90, 270):
            self.tamanho = self.tamanho[::-1]
        self.max_kb = 80 if float(dados.get("version", "0")) > 2.8 else 50
        self._comando(self.KEEPALIVE)

    def brilho(self, nivel: int) -> None:
        self._comando(self.BRILHO, bytes([max(0, min(100, nivel))]))

    def enviar(self, img: Image.Image) -> None:
        jpeg = self.codificar(img)
        corpo = len(jpeg).to_bytes(4, "little") + jpeg
        self._escrever(corpo + self._checksum(corpo))
        self._comando(self.KEEPALIVE)

    def fechar(self) -> None:
        if self.serial:
            try:
                self._escrever(self.LIMPAR)
            except serial.SerialException:
                pass
        super().fechar()
