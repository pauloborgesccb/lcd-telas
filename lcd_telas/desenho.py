"""Layouts das telas. Cada layout recebe (largura, altura, Amostra) e devolve uma imagem RGB."""
import time
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .telemetria import GPU_NOME, Amostra

FUNDO = (10, 12, 18)
CARTAO = (22, 26, 36)
TEXTO = (235, 238, 245)
SUAVE = (130, 138, 155)
TRILHO = (45, 50, 64)
COR_CPU = (64, 156, 255)
COR_GPU = (118, 220, 90)
COR_RAM = (200, 120, 255)
COR_DISCO = (255, 170, 60)

FONTE_NEGRITO = "/usr/share/fonts/opentype/fira/FiraSansCondensed-Bold.otf"
FONTE_NORMAL = "/usr/share/fonts/opentype/fira/firasanscompressed-book.otf"


@lru_cache(maxsize=None)
def fonte(tamanho: int, negrito: bool = True) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONTE_NEGRITO if negrito else FONTE_NORMAL, tamanho)


def cor_temp(t: float) -> tuple:
    if t >= 85:
        return (255, 80, 80)
    if t >= 70:
        return (255, 170, 60)
    return TEXTO


def barra(d: ImageDraw.ImageDraw, x, y, w, h, pct, cor):
    d.rounded_rectangle((x, y, x + w, y + h), h // 2, fill=TRILHO)
    pct = max(0.0, min(100.0, pct))
    if pct > 0:
        d.rounded_rectangle((x, y, x + max(h, int(w * pct / 100)), y + h), h // 2, fill=cor)


def arco(d: ImageDraw.ImageDraw, cx, cy, r, espessura, pct, cor):
    caixa = (cx - r, cy - r, cx + r, cy + r)
    d.arc(caixa, 135, 405, fill=TRILHO, width=espessura)
    pct = max(0.0, min(100.0, pct))
    if pct > 0:
        d.arc(caixa, 135, 135 + 270 * pct / 100, fill=cor, width=espessura)


def cartao(d, x, y, w, h, titulo, cor, valor, unidade, linhas, pct):
    d.rounded_rectangle((x, y, x + w, y + h), 24, fill=CARTAO)
    d.rectangle((x + 24, y + 24, x + 30, y + 64), fill=cor)
    d.text((x + 44, y + 22), titulo, font=fonte(40), fill=cor)
    d.text((x + 24, y + 80), valor, font=fonte(150), fill=TEXTO)
    vw = d.textlength(valor, font=fonte(150))
    d.text((x + 34 + vw, y + 178), unidade, font=fonte(48, False), fill=SUAVE)
    for i, (rotulo, texto, cor_txt) in enumerate(linhas):
        ly = y + 262 + i * 52
        d.text((x + 24, ly), rotulo, font=fonte(36, False), fill=SUAVE)
        d.text((x + w - 24, ly), texto, font=fonte(38), fill=cor_txt, anchor="ra")
    barra(d, x + 24, y + h - 44, w - 48, 18, pct, cor)


def layout_liketec(w: int, h: int, a: Amostra) -> Image.Image:
    img = Image.new("RGB", (w, h), FUNDO)
    d = ImageDraw.Draw(img)
    m, gap = 16, 16
    cw = (w - 2 * m - 3 * gap) // 4
    ch = h - 2 * m
    cards = [
        ("CPU", COR_CPU, f"{a.cpu_uso:.0f}", "%",
         [("Temperatura", f"{a.cpu_temp:.0f}°C", cor_temp(a.cpu_temp)),
          ("Frequência", f"{a.cpu_freq:.2f} GHz", TEXTO)], a.cpu_uso),
        (f"GPU · {GPU_NOME}" if GPU_NOME != "GPU" else "GPU", COR_GPU, f"{a.gpu_uso:.0f}", "%",
         [("Temperatura", f"{a.gpu_temp:.0f}°C", cor_temp(a.gpu_temp)),
          ("Consumo", f"{a.gpu_watts:.0f} W", TEXTO)], a.gpu_uso),
        ("MEMÓRIA", COR_RAM, f"{a.ram_uso:.0f}", "%",
         [("RAM", f"{a.ram_usada:.1f} / {a.ram_total:.0f} GB", TEXTO),
          ("VRAM", f"{a.gpu_mem_usada:.1f} / {a.gpu_mem_total:.0f} GB", TEXTO)], a.ram_uso),
    ]
    for i, c in enumerate(cards):
        cartao(d, m + i * (cw + gap), m, cw, ch, *c)

    x = m + 3 * (cw + gap)
    d.rounded_rectangle((x, m, x + cw, m + ch), 24, fill=CARTAO)
    agora = time.localtime()
    d.text((x + cw // 2, m + 30), time.strftime("%H:%M", agora), font=fonte(150), fill=TEXTO, anchor="ma")
    d.text((x + cw // 2, m + 200), time.strftime("%d/%m/%Y", agora), font=fonte(44, False), fill=SUAVE, anchor="ma")
    linhas = [("NVMe", f"{a.nvme_temp:.0f}°C", cor_temp(a.nvme_temp)),
              ("Rede ↓", f"{a.rede_rx:.1f} MB/s", TEXTO),
              ("Rede ↑", f"{a.rede_tx:.1f} MB/s", TEXTO)]
    for i, (rotulo, texto, cor) in enumerate(linhas):
        ly = m + 272 + i * 48
        d.text((x + 24, ly), rotulo, font=fonte(36, False), fill=SUAVE)
        d.text((x + cw - 24, ly), texto, font=fonte(38), fill=cor, anchor="ra")
    return img


def layout_round5(w: int, h: int, a: Amostra) -> Image.Image:
    img = Image.new("RGB", (w, h), FUNDO)
    d = ImageDraw.Draw(img)
    r, esp = 88, 16
    for i, (titulo, cor, temp, uso) in enumerate(
        [("CPU", COR_CPU, a.cpu_temp, a.cpu_uso), ("GPU", COR_GPU, a.gpu_temp, a.gpu_uso)]
    ):
        cx, cy = w // 4 + i * w // 2, 118
        arco(d, cx, cy, r, esp, uso, cor)
        d.text((cx, cy - 8), f"{temp:.0f}°", font=fonte(78), fill=cor_temp(temp), anchor="mm")
        d.text((cx, cy + 48), f"{uso:.0f}%", font=fonte(30, False), fill=SUAVE, anchor="mm")
        d.text((cx, cy + r + 8), titulo, font=fonte(34), fill=cor, anchor="mm")
    y = 290
    d.text((20, y), f"RAM {a.ram_uso:.0f}%", font=fonte(26), fill=COR_RAM, anchor="lm")
    barra(d, 140, y - 7, 180, 14, a.ram_uso, COR_RAM)
    d.text((w - 20, y), time.strftime("%H:%M"), font=fonte(34), fill=TEXTO, anchor="rm")
    return img
