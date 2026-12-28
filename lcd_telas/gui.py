"""Janela "Painel LCD (Liketec)": tema com prévia, fps, idioma, clima e discos.

Salva em ~/.config/lcd-telas/config.json e reinicia o serviço lcd-telas.
Roda no Python da distro (precisa de PyGObject/GTK4): python3 -m lcd_telas.gui
"""
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import config  # noqa: E402
from .desenho import layout_liketec  # noqa: E402
from .tema_vmax import PASTA_TEMAS, TemaVmax, listar_temas  # noqa: E402
from .telemetria import Amostra  # noqa: E402

SERVICO = "lcd-telas.service"
EMBUTIDO = "Painel embutido (sem tema)"
IDIOMAS = [("pt", "Português"), ("original", "Original do tema")]
ROTACOES = [(90, "Normal"), (270, "Invertida")]
EXEMPLO = Amostra(cpu_uso=54, cpu_temp=46, cpu_freq=4.7, gpu_uso=32, gpu_temp=46, gpu_freq=2610, gpu_watts=180,
                  ram_uso=23, ram_usada=14.6, ram_total=63, gpu_mem_usada=2.0, gpu_mem_total=16, nvme_temp=45,
                  clima_min=19, clima_max=31, discos={"C": 60, "D": 40, "E": 30, "F": 20})


def systemctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=30)


def em_segundo_plano(trabalho, ao_terminar) -> None:
    """Roda `trabalho` fora da thread do GTK e entrega o resultado em `ao_terminar` na thread do GTK."""
    def rodar():
        try:
            resultado = trabalho()
        except Exception as e:  # mostrado na janela, não derruba a interface
            resultado = e
        GLib.idle_add(ao_terminar, resultado)
    threading.Thread(target=rodar, daemon=True).start()


def linha(rotulo: str, widget: Gtk.Widget, dica: str = "") -> Gtk.Box:
    caixa = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    texto = Gtk.Label(label=rotulo, xalign=0)
    texto.set_size_request(150, -1)
    caixa.append(texto)
    widget.set_hexpand(True)
    caixa.append(widget)
    if dica:
        caixa.set_tooltip_text(dica)
    return caixa


class Janela(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="Painel LCD (Liketec)")
        self.set_default_size(1000, 600)
        self.cfg = config.carregar()
        self._geracao = 0  # descarta prévias que chegam fora de ordem
        self._montar_cabecalho()

        corpo = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for lado in ("top", "bottom", "start", "end"):
            getattr(corpo, f"set_margin_{lado}")(18)
        self.set_child(corpo)

        self.previa = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        self.previa.set_size_request(960, 231)
        moldura = Gtk.AspectFrame(ratio=1920 / 462, obey_child=False, child=self.previa, vexpand=False)
        corpo.append(moldura)
        self.nota = Gtk.Label(label="Prévia com valores de exemplo.", xalign=0)
        self.nota.add_css_class("dim-label")
        corpo.append(self.nota)

        corpo.append(self._montar_opcoes())
        self._atualizar_previa()

    # -- montagem --------------------------------------------------------------

    def _montar_cabecalho(self) -> None:
        cabecalho = Gtk.HeaderBar()
        self.set_titlebar(cabecalho)
        self.chave = Gtk.Switch(valign=Gtk.Align.CENTER, tooltip_text="Liga ou desliga o serviço da tela")
        self.chave.set_active(systemctl("is-active", SERVICO).stdout.strip() == "active")
        self.chave.connect("state-set", self._ao_ligar)
        cabecalho.pack_start(Gtk.Label(label="Tela"))
        cabecalho.pack_start(self.chave)

        aplicar = Gtk.Button(label="Aplicar", tooltip_text="Salva e reinicia o serviço da tela")
        aplicar.add_css_class("suggested-action")
        aplicar.connect("clicked", self._ao_aplicar)
        cabecalho.pack_end(aplicar)
        self.status = Gtk.Label(label="")
        self.status.add_css_class("dim-label")
        cabecalho.pack_end(self.status)

    def _montar_opcoes(self) -> Gtk.Widget:
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        temas = Gtk.Box(spacing=6)
        self.tema = Gtk.DropDown.new_from_strings([EMBUTIDO])
        self.tema.set_hexpand(True)
        self._recarregar_temas()
        self.tema.connect("notify::selected", lambda *_: self._atualizar_previa())
        temas.append(self.tema)
        importar = Gtk.Button(label="Importar do Windows…",
                              tooltip_text="Escolha a pasta AppData/Local/Vmax/themes da partição do Windows")
        importar.connect("clicked", self._ao_importar)
        temas.append(importar)
        caixa.append(linha("Tema", temas))

        self.fps = Gtk.SpinButton.new_with_range(5, 30, 1)
        self.fps.set_value(self.cfg["fps"])
        caixa.append(linha("Quadros por segundo", self.fps, "15 é o padrão; 30 deixa o vídeo mais fluido"))

        self.idioma = Gtk.DropDown.new_from_strings([nome for _, nome in IDIOMAS])
        self.idioma.set_selected(next((i for i, (k, _) in enumerate(IDIOMAS) if k == self.cfg["idioma"]), 0))
        self.idioma.connect("notify::selected", lambda *_: self._atualizar_previa())
        caixa.append(linha("Textos", self.idioma, "Títulos e dia da semana em português ou como vieram no tema"))

        self.contorno = Gtk.Switch(active=self.cfg["contorno"], halign=Gtk.Align.START)
        self.contorno.connect("notify::active", lambda *_: self._atualizar_previa())
        caixa.append(linha("Contorno nos textos", self.contorno,
                           "Borda clara ou escura em volta das letras, para ler sobre qualquer fundo"))

        self.clima = Gtk.Entry(text=self.cfg["clima"] or "", placeholder_text="ex.: Brasília (vazio desliga)")
        caixa.append(linha("Cidade do clima", self.clima, "Mínima e máxima do dia pelo Open-Meteo; precisa de internet"))

        self.discos = Gtk.Entry(text=" ".join(self.cfg["disco"]), placeholder_text="C=/ D=/home")
        caixa.append(linha("Discos", self.discos, "O que os campos Disco C/D/E/F dos temas medem"))

        self.rotacao = Gtk.DropDown.new_from_strings([nome for _, nome in ROTACOES])
        self.rotacao.set_selected(next((i for i, (g, _) in enumerate(ROTACOES) if g == self.cfg["vmax_rotacao"]), 0))
        caixa.append(linha("Orientação", self.rotacao, "Use Invertida se a imagem sair de cabeça para baixo"))
        return caixa

    def _recarregar_temas(self, selecionar: str | None = None) -> None:
        self.nomes = [None] + listar_temas()
        self.tema.set_model(Gtk.StringList.new([EMBUTIDO] + self.nomes[1:]))
        alvo = selecionar or self.cfg["tema"]
        self.tema.set_selected(self.nomes.index(alvo) if alvo in self.nomes else 0)

    # -- estado ------------------------------------------------------------------

    def _ler(self) -> dict:
        cfg = dict(self.cfg)
        cfg["tema"] = self.nomes[self.tema.get_selected()] if self.tema.get_selected() < len(self.nomes) else None
        cfg["fps"] = int(self.fps.get_value())
        cfg["idioma"] = IDIOMAS[self.idioma.get_selected()][0]
        cfg["contorno"] = self.contorno.get_active()
        cfg["clima"] = self.clima.get_text().strip() or None
        cfg["disco"] = [d for d in self.discos.get_text().split() if "=" in d] or ["C=/"]
        cfg["vmax_rotacao"] = ROTACOES[self.rotacao.get_selected()][0]
        return cfg

    def _avisar(self, texto: str) -> None:
        self.status.set_text(texto)
        GLib.timeout_add_seconds(6, lambda: self.status.set_text("") or False)

    def _atualizar_previa(self) -> None:
        cfg = self._ler()
        self._geracao += 1
        geracao = self._geracao

        def renderizar():
            if cfg["tema"]:
                return TemaVmax(cfg["tema"], idioma=cfg["idioma"], contorno=cfg["contorno"]).previa(EXEMPLO)
            return layout_liketec(1920, 462, EXEMPLO)

        def mostrar(img):
            if geracao != self._geracao:
                return False
            if isinstance(img, Exception):
                self.nota.set_text(f"Prévia indisponível: {img}")
                return False
            dados = GLib.Bytes.new(img.tobytes())
            textura = Gdk.MemoryTexture.new(img.width, img.height, Gdk.MemoryFormat.R8G8B8, dados, img.width * 3)
            self.previa.set_paintable(textura)
            self.nota.set_text("Prévia com valores de exemplo. Clique em Aplicar para enviar à tela.")
            return False

        em_segundo_plano(renderizar, mostrar)

    # -- ações -----------------------------------------------------------------

    def _ao_aplicar(self, _botao) -> None:
        self.cfg = self._ler()
        config.salvar(self.cfg)
        self._avisar("Aplicando…")

        def terminou(r):
            ok = not isinstance(r, Exception) and r.returncode == 0
            self._avisar("Aplicado" if ok else "Falha ao reiniciar o serviço")
            self.chave.set_state(ok)
            return False

        em_segundo_plano(lambda: systemctl("restart", SERVICO), terminou)

    def _ao_ligar(self, _chave, ligado: bool) -> bool:
        def terminou(r):
            ok = not isinstance(r, Exception) and r.returncode == 0
            self.chave.set_state(ligado if ok else not ligado)
            if not ok:
                self._avisar("Falha ao " + ("ligar" if ligado else "desligar"))
            return False

        em_segundo_plano(lambda: systemctl("start" if ligado else "stop", SERVICO), terminou)
        return True  # o estado real chega em terminou()

    def _ao_importar(self, _botao) -> None:
        dialogo = Gtk.FileDialog(title="Pasta de temas do VMAX (AppData/Local/Vmax/themes)")
        dialogo.select_folder(self, None, self._importar_pasta)

    def _importar_pasta(self, dialogo, resultado) -> None:
        try:
            pasta = Path(dialogo.select_folder_finish(resultado).get_path())
        except GLib.Error:
            return  # cancelado
        origens = [pasta] if (pasta / "Setting.txt").exists() else [d for d in pasta.iterdir() if (d / "Setting.txt").exists()]
        importados = []
        for origem in origens:
            linhas = (origem / "Setting.txt").read_text(encoding="utf-8-sig", errors="replace").splitlines()
            nome = next((l.split(":", 1)[1].strip() for l in linhas if l.startswith("name:")), origem.name)
            destino = PASTA_TEMAS / nome
            if destino.exists():
                shutil.rmtree(destino)
            shutil.copytree(origem, destino)
            importados.append(nome)
        if importados:
            self._recarregar_temas(selecionar=importados[0])
            self._avisar(f"{len(importados)} tema(s) importado(s)")
        else:
            self._avisar("Nenhum tema do VMAX nessa pasta")


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.pauloborgesccb.LcdTelas", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        (self.get_active_window() or Janela(self)).present()


def main() -> int:
    return App().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
