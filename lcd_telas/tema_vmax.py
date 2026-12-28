"""Player de temas do VMAX (Windows): lê o Setting.txt do tema e desenha com a telemetria do Linux.

Elementos suportados: Text, BorderLine (barra), imagem (*.png) e AudioVisualizerControl.
Clima (LowWeather/Heightweather) vem do Open-Meteo com --clima; sem ele aparece como "--".
"""
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import traducao
from .midia import Espectro, FundoImagem, FundoVideo, quadro_unico
from .telemetria import Amostra

PASTA_TEMAS = Path(__file__).resolve().parent.parent / "temas-vmax"
DIAS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DIAS_ZH = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
ESTILO_ALIBABA = {"L": "Light", "R": "Regular", "M": "Medium", "B": "Bold", "H": "Heavy"}
FONTE_PADRAO = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def listar_temas() -> list[str]:
    return sorted(p.name for p in PASTA_TEMAS.iterdir() if (p / "Setting.txt").exists())


def cor(valor: str) -> tuple[int, int, int, int]:
    """#AARRGGBB (WPF) ou #RRGGBB para RGBA."""
    h = valor.lstrip("#")
    if len(h) == 6:
        h = "FF" + h
    a, r, g, b = (int(h[i:i + 2], 16) for i in range(0, 8, 2))
    return r, g, b, a


def contraste(rgba: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """Contorno que separa o texto de qualquer fundo: claro para texto escuro, escuro para texto claro."""
    r, g, b, _ = rgba
    luminancia = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return (255, 255, 255, 210) if luminancia < 128 else (0, 0, 0, 200)


def valor(chave: str, a: Amostra, agora: time.struct_time, idioma: str = "pt"):
    """Valor de uma métrica do VMAX; número, texto ou None quando não há fonte no Linux."""
    pt = idioma == "pt"
    if chave.startswith("Disk") and chave.endswith("Used"):
        return a.discos.get(chave[4:-4])
    return {
        "CpuUsage": a.cpu_uso, "CPUTemp": a.cpu_temp, "CpuFrequency": a.cpu_freq * 1000,
        "CpuTEC": a.cpu_watts,
        "GpuUsage": a.gpu_uso, "GPUTemp": a.gpu_temp, "GpuFrequency": a.gpu_freq,
        "GpuTEC": a.gpu_watts,
        "RamUsage": a.ram_uso,
        "CurrentTimeShut": time.strftime("%H:%M", agora),
        "CurrentDates": time.strftime("%d/%m/%Y" if pt else "%Y.%m.%d", agora),
        "LowWeather": a.clima_min, "Heightweather": a.clima_max,
        "WeekDays": (traducao.DIAS if pt else DIAS_EN)[agora.tm_wday],
        "CurrentWeek": (traducao.DIAS_CURTOS if pt else DIAS_ZH)[agora.tm_wday],
    }.get(chave)


@dataclass
class Elemento:
    tipo: str
    attrs: dict
    z: int

    def num(self, chave: str, padrao: float = 0.0) -> float:
        try:
            return float(self.attrs.get(chave, padrao))
        except ValueError:
            return padrao

    @property
    def pos(self) -> tuple[int, int]:
        return round(self.num("x")), round(self.num("y"))


def ler_setting(caminho: Path) -> tuple[dict, list[Elemento]]:
    cabecalho, elementos = {}, []
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        tipo, _, resto = linha.strip().partition(":")
        if not resto:
            continue
        if "@" not in resto:
            cabecalho[tipo] = resto
            continue
        attrs = dict(p.split("@", 1) for p in resto.split(",") if "@" in p)
        elementos.append(Elemento(tipo, attrs, int(float(attrs.get("z", 0)))))
    return cabecalho, sorted(elementos, key=lambda e: e.z)


class Fontes:
    """Resolve o FontFamily do VMAX para os arquivos de fonte que vêm no tema."""

    def __init__(self, pasta: Path):
        self._arquivos = {}
        for f in sorted(pasta.glob("font/*")):
            try:
                familia, estilo = ImageFont.truetype(str(f), 10).getname()
            except OSError:
                continue
            self._arquivos[(familia.replace(" ", "").lower(), estilo.lower())] = str(f)
        self._cache = {}
        self._cobertura = {}

    @staticmethod
    def _faixas(arquivo: str) -> list[tuple[int, int]]:
        """Faixas de codepoints da fonte, pelo fontconfig (o Pillow desenha .notdef sem avisar)."""
        saida = subprocess.run(["fc-query", "-f", "%{charset}", arquivo], capture_output=True, text=True).stdout
        faixas = []
        for parte in saida.split():
            ini, _, fim = parte.partition("-")
            faixas.append((int(ini, 16), int(fim or ini, 16)))
        return faixas

    def suporta(self, nome: str, caractere: str) -> bool:
        arquivo = self._arquivo(nome)
        if arquivo not in self._cobertura:
            self._cobertura[arquivo] = self._faixas(arquivo)
        faixas = self._cobertura[arquivo]
        return not faixas or caractere.isspace() or any(a <= ord(caractere) <= b for a, b in faixas)

    def _arquivo(self, nome: str) -> str:
        nome = nome.lstrip("#").strip()
        if nome.startswith("阿里巴巴普惠体"):
            estilo = ESTILO_ALIBABA.get(nome.split()[-1], "Regular").lower()
            chave = ("alibabapuhuiti", estilo)
            if chave in self._arquivos:
                return self._arquivos[chave]
            familia = "alibabapuhuiti"
        else:
            familia = nome.replace(" ", "").lower()
        mesmos = [arq for (fam, _), arq in self._arquivos.items() if fam == familia]
        return (mesmos or list(self._arquivos.values()) or [FONTE_PADRAO])[0]

    def fonte(self, nome: str, tamanho: float) -> ImageFont.FreeTypeFont:
        chave = (nome, round(tamanho))
        if chave not in self._cache:
            self._cache[chave] = ImageFont.truetype(self._arquivo(nome), round(tamanho))
        return self._cache[chave]


DECIMAIS = {"CpuTEC": 1, "GpuTEC": 1}


def _formatar(v, chave: str) -> str:
    if v is None:
        return "--"
    if isinstance(v, (int, float)):
        return f"{v:.{DECIMAIS.get(chave, 0)}f}"
    return str(v)


class TemaVmax:
    """Layout para o lcd-telas: chamável com (largura, altura, amostra), com o próprio intervalo."""

    def __init__(self, nome: str, fps: int = 15, idioma: str = "pt", contorno: bool = True):
        self.pasta = PASTA_TEMAS / nome
        if not (self.pasta / "Setting.txt").exists():
            raise FileNotFoundError(f"tema VMAX não encontrado: {nome} (disponíveis: {', '.join(listar_temas())})")
        self.cabecalho, self.elementos = ler_setting(self.pasta / "Setting.txt")
        self.tamanho = (int(self.cabecalho.get("width", 1920)), int(self.cabecalho.get("height", 462)))
        self.fps = fps
        self.idioma = idioma
        self.contorno = contorno
        self.intervalo = 1 / fps
        self.fontes = Fontes(self.pasta)
        self.imagens = {e.tipo: self._carregar_imagem(e) for e in self.elementos if self._e_imagem(e)}
        self.visualizadores = [e for e in self.elementos if e.tipo == "AudioVisualizerControl"]
        self._fundo = None
        self._espectro = None
        self._camada = None
        self._chave_camada = None

    @staticmethod
    def _e_imagem(e: Elemento) -> bool:
        return e.tipo.lower().endswith((".png", ".jpg", ".jpeg", ".gif"))

    def _carregar_imagem(self, e: Elemento) -> Image.Image:
        caminho = next((p for p in (self.pasta / "source" / e.tipo, self.pasta / e.tipo) if p.exists()), None)
        if caminho is None:
            return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        with Image.open(caminho) as im:
            return im.convert("RGBA").resize((round(e.num("width")), round(e.num("height"))))

    def iniciar(self) -> None:
        if self._fundo is None:
            video, imagem = self.pasta / "back.mp4", self.pasta / "back.png"
            if video.exists():
                self._fundo = FundoVideo(video, self.tamanho, self.fps)
            elif imagem.exists():
                self._fundo = FundoImagem(imagem, self.tamanho)
        if self.visualizadores and self._espectro is None:
            self._espectro = Espectro()

    def parar(self) -> None:
        for recurso in (self._fundo, self._espectro):
            if recurso:
                recurso.parar()
        self._fundo = self._espectro = None

    # -- desenho -----------------------------------------------------------

    def _texto(self, camada: Image.Image, e: Elemento, a: Amostra, agora) -> None:
        chave = e.attrs.get("data", "")
        unidade, titulo = e.attrs.get("unit", ""), e.attrs.get("Title", "")
        if titulo and self.idioma == "pt":
            titulo = traducao.titulo(titulo)
        texto = (f"{titulo} " if titulo else "") + _formatar(valor(chave, a, agora, self.idioma), chave) \
            + (f" {unidade}" if unidade else "")
        familia = e.attrs.get("FontFamily", "")
        texto = traducao.sem_acento(texto, lambda c: self.fontes.suporta(familia, c))
        tamanho = e.num("FontSize", 30)
        fonte = self.fontes.fonte(familia, tamanho)
        frente = cor(e.attrs.get("Foreground", "#FFFFFFFF"))
        extra = {}
        if self.contorno:
            extra = {"stroke_width": max(2, round(tamanho / 14)), "stroke_fill": contraste(frente)}
        ImageDraw.Draw(camada).text(e.pos, texto, font=fonte, fill=frente, **extra)

    def _barra(self, camada: Image.Image, e: Elemento, a: Amostra, agora) -> None:
        w, h = round(e.num("maxwidth")), round(e.num("maxheight"))
        if w <= 0 or h <= 0:
            return
        v = valor(e.attrs.get("data", ""), a, agora, self.idioma)
        pct = max(0.0, min(1.0, (v if isinstance(v, (int, float)) else 0) / (e.num("MaxNum", 100) or 100)))
        raio = min(round(float(e.attrs.get("CornerRadius", "0").split()[0])), h // 2)
        borda = round(e.num("BorderThicknes"))
        peca = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(peca)
        d.rounded_rectangle((0, 0, w - 1, h - 1), raio, fill=cor(e.attrs.get("BackColor", "#00000000")))
        if pct > 0:
            preenchido = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            ImageDraw.Draw(preenchido).rounded_rectangle((0, 0, max(1, round(w * pct)) - 1, h - 1), raio,
                                                         fill=cor(e.attrs.get("Fill", "#FFFFFFFF")))
            peca.alpha_composite(preenchido)
        if borda > 0:
            d.rounded_rectangle((0, 0, w - 1, h - 1), raio, outline=cor(e.attrs.get("BorderFill", "#FFFFFFFF")),
                                width=borda)
        self._colar(camada, peca, e.pos)

    def _visualizador(self, quadro: Image.Image, e: Elemento) -> None:
        x, y = e.pos
        w, h = round(e.num("Width")), round(e.num("Height"))
        banda = max(2, round(e.num("BandWidth", 10)))
        passo = banda + max(2, banda // 3)
        n = max(1, w // passo)
        niveis = self._espectro.bandas(n) if self._espectro else [0.0] * n
        c1, c2 = cor(e.attrs.get("Color", "#FFFFFFFF")), cor(e.attrs.get("SeColor", "#FFFFFFFF"))
        peca = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(peca)
        for i, nivel in enumerate(niveis):
            t = i / max(1, n - 1)
            c = tuple(round(c1[k] + (c2[k] - c1[k]) * t) for k in range(4))
            altura = max(3, round(h * nivel))
            d.rectangle((i * passo, h - altura, i * passo + banda - 1, h - 1), fill=c)
        self._colar(quadro, peca, (x, y))

    @staticmethod
    def _colar(destino: Image.Image, peca: Image.Image, pos: tuple[int, int]) -> None:
        """alpha_composite que aceita posição negativa ou fora da tela (o VMAX usa x<0)."""
        x, y = pos
        recorte = peca.crop((max(0, -x), max(0, -y), min(peca.width, destino.width - x),
                             min(peca.height, destino.height - y)))
        if recorte.width > 0 and recorte.height > 0:
            destino.alpha_composite(recorte, (max(0, x), max(0, y)))

    def _camada_estatica(self, a: Amostra) -> Image.Image:
        """Textos, barras e imagens mudam no máximo 1x por amostra: cacheia entre os quadros."""
        agora = time.localtime()
        chave = (id(a), agora.tm_min)
        if chave != self._chave_camada:
            camada = Image.new("RGBA", self.tamanho, (0, 0, 0, 0))
            for e in self.elementos:
                if e.tipo == "Text":
                    self._texto(camada, e, a, agora)
                elif e.tipo == "BorderLine":
                    self._barra(camada, e, a, agora)
                elif e.tipo in self.imagens:
                    self._colar(camada, self.imagens[e.tipo], e.pos)
            self._camada, self._chave_camada = camada, chave
        return self._camada

    def previa(self, a: Amostra) -> Image.Image:
        """Quadro estático do tema (fundo parado, visualizador em repouso), sem threads."""
        fundo = next((p for p in (self.pasta / "back.mp4", self.pasta / "back.png") if p.exists()), None)
        quadro = (quadro_unico(fundo, self.tamanho) if fundo else Image.new("RGB", self.tamanho)).convert("RGBA")
        for e in self.visualizadores:
            self._visualizador(quadro, e)
        quadro.alpha_composite(self._camada_estatica(a))
        return quadro.convert("RGB")

    def __call__(self, largura: int, altura: int, a: Amostra) -> Image.Image:
        self.iniciar()
        quadro = (self._fundo.quadro() if self._fundo else Image.new("RGB", self.tamanho)).convert("RGBA")
        for e in self.visualizadores:
            self._visualizador(quadro, e)
        quadro.alpha_composite(self._camada_estatica(a))
        quadro = quadro.convert("RGB")
        return quadro if quadro.size == (largura, altura) else quadro.resize((largura, altura))
