"""Tradução para português dos textos dos temas VMAX (títulos em inglês ou chinês e dias da semana)."""
import unicodedata

TITULOS = {
    "CPU USAGE": "Uso CPU", "CPU占用": "Uso CPU",
    "CPU TEMP": "Temp. CPU", "CPU温度": "Temp. CPU",
    "CPU FRE": "Freq. CPU", "CPU POWER": "Pot. CPU",
    "GPU USAGE": "Uso GPU", "GPU占用": "Uso GPU",
    "GPU TEMP": "Temp. GPU", "GPU温度": "Temp. GPU",
    "GPU FRE": "Freq. GPU", "GPU POWER": "Pot. GPU",
    "min temp": "Mínima", "max temp": "Máxima",
    "RAM USAGE": "Uso RAM", "内存占用": "Uso RAM",
}
DIAS = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
DIAS_CURTOS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
DOIS_PONTOS = ("：", ":")


def titulo(original: str) -> str:
    """Traduz mantendo a pontuação final do tema (o VMAX usa o dois-pontos largo '：')."""
    base = original.rstrip("".join(DOIS_PONTOS) + " ")
    sufixo = original[len(base):]
    if base.endswith("盘占用"):  # "C盘占用" = uso do disco C
        return f"Disco {base[0]}{sufixo}"
    return TITULOS.get(base, base) + sufixo


def sem_acento(texto: str, suportado) -> str:
    """Troca por letra base os caracteres que a fonte do tema não tem (ex.: ç em fonte pixelada)."""
    return "".join(
        c if suportado(c) else unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode() or c
        for c in texto
    )
