#!/bin/sh
# Instala o lcd-telas (Liketec) e, opcionalmente, o hongtai-panel (Round5) em qualquer Linux com systemd.
#
#   ./instalar.sh                        tudo, com o layout embutido no Liketec
#   ./instalar.sh --tema "Nome"          Liketec com um tema VMAX de temas-vmax/
#   ./instalar.sh --clima "Cidade"       mínima e máxima do dia nos temas (Open-Meteo)
#   ./instalar.sh --sem-round5           só o Liketec
#   ./instalar.sh --sem-sistema          não instala pacotes nem regra udev (sem sudo)
#
# Gerenciadores suportados: apt (Debian, Ubuntu, Mint, Pop!_OS), dnf (Fedora), pacman (Arch), zypper (openSUSE).
set -eu

DIR=$(cd "$(dirname "$0")" && pwd)
HONGTAI_REPO="https://github.com/pauloborgesccb/hongtai-panel.git"
HONGTAI_DIR="${HONGTAI_DIR:-$HOME/apps/hongtai-panel}"
TEMA=""
CLIMA=""
ROUND5=1
SISTEMA=1
FPS=""

while [ $# -gt 0 ]; do
    case "$1" in
        --tema) TEMA="$2"; shift ;;
        --fps) FPS="$2"; shift ;;
        --clima) CLIMA="$2"; shift ;;
        --sem-round5) ROUND5=0 ;;
        --sem-sistema) SISTEMA=0 ;;
        -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
        *) echo "opção desconhecida: $1" >&2; exit 2 ;;
    esac
    shift
done

passo() { printf '\n\033[1m%s\033[0m\n' "$*"; }
ok() { printf '  \033[32m✓\033[0m %s\n' "$*"; }
aviso() { printf '  \033[33m!\033[0m %s\n' "$*"; }

# -- pacotes do sistema --------------------------------------------------------

pacotes() {
    # $1 = gerenciador. Base do lcd-telas (com GTK4 da janela), depois o resto do hongtai-panel.
    case "$1" in
        apt) base="python3 python3-venv ffmpeg pulseaudio-utils fontconfig git python3-gi gir1.2-gtk-4.0 python3-pil python3-psutil"
             r5="python3-serial python3-gi-cairo gstreamer1.0-pipewire gstreamer1.0-plugins-good" ;;
        dnf) base="python3 ffmpeg-free pulseaudio-utils fontconfig git python3-gobject gtk4 python3-pillow python3-psutil"
             r5="python3-pyserial gstreamer1-plugin-pipewire gstreamer1-plugins-good" ;;
        pacman) base="python ffmpeg libpulse fontconfig git python-gobject gtk4 python-pillow python-psutil"
                r5="python-pyserial gst-plugin-pipewire gst-plugins-good" ;;
        zypper) base="python3 ffmpeg pulseaudio-utils fontconfig git python3-gobject typelib-1_0-Gtk-4_0 python3-Pillow python3-psutil"
                r5="python3-pyserial gstreamer-plugin-pipewire gstreamer-plugins-good" ;;
    esac
    [ "$ROUND5" -eq 1 ] && echo "$base $r5" || echo "$base"
}

instalar_pacotes() {
    for g in apt-get dnf pacman zypper; do
        command -v "$g" >/dev/null && break
        g=""
    done
    case "$g" in
        apt-get) sudo apt-get install -y $(pacotes apt) ;;
        dnf) sudo dnf install -y $(pacotes dnf) ;;
        pacman) sudo pacman -S --needed --noconfirm $(pacotes pacman) ;;
        zypper) sudo zypper install -y $(pacotes zypper) ;;
        *) aviso "gerenciador de pacotes não reconhecido; instale à mão: Python 3.10+ com venv, ffmpeg, parec, fontconfig, git"
           return ;;
    esac
    ok "pacotes instalados ($g)"
}

if [ "$SISTEMA" -eq 1 ]; then
    passo "Pacotes do sistema"
    instalar_pacotes

    passo "Permissão das telas (udev)"
    sudo install -m 644 "$DIR/udev/99-lcd-33c3.rules" /etc/udev/rules.d/99-lcd-33c3.rules
    sudo udevadm control --reload-rules
    sudo udevadm trigger --subsystem-match=tty
    ok "regra udev instalada"
fi

command -v systemctl >/dev/null || { echo "systemd é necessário para os serviços de usuário" >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || { echo "Python 3.10 ou mais novo é necessário" >&2; exit 1; }

# -- lcd-telas (Liketec) ----------------------------------------------------------

passo "lcd-telas (Liketec)"
[ -x "$DIR/.venv/bin/python" ] || python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install -q --disable-pip-version-check --upgrade -r "$DIR/requirements.txt"
ok "ambiente Python em $DIR/.venv"

args="--so liketec"
if [ -n "$TEMA" ]; then
    [ -f "$DIR/temas-vmax/$TEMA/Setting.txt" ] || { echo "tema não encontrado em temas-vmax/: $TEMA" >&2; exit 1; }
fi
# Tema, fps e clima vão para ~/.config/lcd-telas/config.json, o mesmo arquivo que a janela edita.
PYTHONPATH="$DIR" "$DIR/.venv/bin/python" - "$TEMA" "$FPS" "$CLIMA" <<'PY'
import sys
from lcd_telas import config
cfg = config.carregar()
tema, fps, clima = sys.argv[1:4]
if tema:
    cfg["tema"] = tema
if fps:
    cfg["fps"] = int(fps)
if clima:
    cfg["clima"] = clima
config.salvar(cfg)
PY
ok "configuração em ${XDG_CONFIG_HOME:-$HOME/.config}/lcd-telas/config.json"
if [ "$ROUND5" -eq 0 ]; then
    # Sem hongtai-panel, o lcd-telas cuida das duas telas; não brigue com um hongtai-panel já instalado.
    if systemctl --user is-enabled hongtai-panel.service >/dev/null 2>&1; then
        aviso "hongtai-panel.service está habilitado; o Round5 continua com ele"
    else
        args="${args#--so liketec}"
    fi
fi

unidades="$HOME/.config/systemd/user"
mkdir -p "$unidades"
sed -e "s|%h/lcd-telas|$DIR|g" \
    -e "s|^ExecStart=.*|ExecStart=$DIR/.venv/bin/python -m lcd_telas $args|" \
    "$DIR/systemd/lcd-telas.service" > "$unidades/lcd-telas.service"
systemctl --user daemon-reload
systemctl --user enable lcd-telas.service >/dev/null 2>&1
systemctl --user restart lcd-telas.service
ok "serviço lcd-telas ativo"

# -- hongtai-panel (Round5) --------------------------------------------------------

if [ "$ROUND5" -eq 1 ]; then
    passo "hongtai-panel (Round5)"
    if [ -d "$HONGTAI_DIR/.git" ]; then
        git -C "$HONGTAI_DIR" pull -q --ff-only || aviso "não consegui atualizar $HONGTAI_DIR"
    else
        mkdir -p "$(dirname "$HONGTAI_DIR")"
        git clone -q "$HONGTAI_REPO" "$HONGTAI_DIR"
    fi
    # A regra udev do lcd-telas já cobre o painel e cria /dev/hongtai-panel.
    (cd "$HONGTAI_DIR" && HONGTAI_SKIP_UDEV=1 ./install.sh)
fi

# -- atalhos ---------------------------------------------------------------------

passo "Atalhos"
"$DIR/scripts/telas.sh" atalho

passo "Pronto"
echo "  Log do Liketec:   journalctl --user -u lcd-telas -f"
[ "$ROUND5" -eq 1 ] && echo "  Personalizar o Round5: Painel LCD (Round5) no menu"
echo "  Temas VMAX: copie para $DIR/temas-vmax/ e rode de novo com --tema \"Nome\""
