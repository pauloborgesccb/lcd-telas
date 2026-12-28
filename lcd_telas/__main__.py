"""Daemon: uma thread por tela, telemetria compartilhada, reconexão automática."""
import argparse
import logging
import signal
import threading
import time

import serial

from . import config
from .clima import Clima
from .desenho import layout_liketec, layout_round5
from .tema_vmax import TemaVmax, listar_temas
from .telas import Tela, TelaHongtai, TelaVmax
from .telemetria import Amostra, Coletor

log = logging.getLogger("lcd-telas")
parar = threading.Event()


class Estado:
    def __init__(self):
        self.amostra = Amostra()
        self.lock = threading.Lock()


def coletar(estado: Estado, coletor: Coletor, intervalo: float) -> None:
    while not parar.wait(intervalo):
        a = coletor.coletar()
        with estado.lock:
            estado.amostra = a


def rodar_tela(tela: Tela, layout, estado: Estado) -> None:
    """O layout pode ditar o próprio ritmo (tema com vídeo) pelo atributo `intervalo`."""
    intervalo = getattr(layout, "intervalo", tela.intervalo)
    while not parar.is_set():
        try:
            tela.abrir()
            log.info("%s conectada em %s, %sx%s", tela.nome, tela.porta, *tela.tamanho)
            while not parar.is_set():
                inicio = time.monotonic()
                with estado.lock:
                    a = estado.amostra
                tela.enviar(layout(*tela.tamanho, a))
                parar.wait(max(0.0, intervalo - (time.monotonic() - inicio)))
        except (serial.SerialException, OSError, RuntimeError) as e:
            log.warning("%s: %s; tentando de novo em 5s", tela.nome, e)
            parar.wait(5)
        finally:
            tela.fechar()
    if hasattr(layout, "parar"):
        layout.parar()


def _discos(valores: list[str]) -> dict[str, str]:
    """C=/ D=/home ... (letras do VMAX para pontos de montagem do Linux)."""
    return dict(v.split("=", 1) for v in valores)


def main() -> None:
    p = argparse.ArgumentParser(prog="lcd-telas")
    p.add_argument("--so", choices=["liketec", "round5"], help="roda só uma das telas")
    p.add_argument("--vmax-rotacao", type=int, default=90, help="rotação do Liketec (padrão 90)")
    p.add_argument("--intervalo", type=float, default=1.0, help="segundos entre amostras de telemetria")
    p.add_argument("--tema", help="tema VMAX (pasta em temas-vmax/) para o Liketec")
    p.add_argument("--fps", type=int, default=15, help="quadros por segundo do tema VMAX")
    p.add_argument("--idioma", choices=["pt", "original"], default="pt", help="textos do tema VMAX")
    p.add_argument("--disco", action="append", default=["C=/"], metavar="LETRA=PONTO",
                   help="mapeia DiskXUsed do VMAX para um ponto de montagem (repetível)")
    p.add_argument("--contorno", action=argparse.BooleanOptionalAction,
                   help="contorno de contraste nos textos do tema (padrão: ligado)")
    p.add_argument("--clima", metavar="CIDADE", help='mínima e máxima do dia pelo Open-Meteo ("Cidade" ou "lat,lon")')
    p.add_argument("--listar-temas", action="store_true")
    # O arquivo de configuração (editado pela janela) vira o padrão; a linha de comando passa por cima.
    p.set_defaults(**config.carregar())
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.listar_temas:
        print("\n".join(listar_temas()))
        return

    signal.signal(signal.SIGTERM, lambda *_: parar.set())
    signal.signal(signal.SIGINT, lambda *_: parar.set())

    layout_vmax = layout_liketec
    if args.tema:
        try:
            layout_vmax = TemaVmax(args.tema, args.fps, args.idioma, args.contorno)
        except FileNotFoundError as e:
            log.warning("%s; usando o painel embutido", e)
    estado = Estado()
    telas = [(TelaVmax(rotacao=args.vmax_rotacao), layout_vmax), (TelaHongtai(), layout_round5)]
    if args.so:
        telas = [t for t in telas if t[0].nome == args.so]
    for tela, _ in telas:
        tela.intervalo = args.intervalo

    coletor = Coletor(_discos(args.disco), Clima(args.clima) if args.clima else None)
    threads = [threading.Thread(target=coletar, args=(estado, coletor, args.intervalo), daemon=True)]
    threads += [threading.Thread(target=rodar_tela, args=(t, l, estado), name=t.nome) for t, l in telas]
    for t in threads:
        t.start()
    for t in threads[1:]:
        t.join()


if __name__ == "__main__":
    main()
