#!/bin/sh
# Liga, desliga ou reinicia as duas telas: Liketec (lcd-telas) e Round5 (hongtai-panel).
# Uso: telas.sh [ligar|desligar|atalho]
SERVICOS="lcd-telas.service hongtai-panel.service"
SCRIPT=$(readlink -f "$0")
ASSETS="$(dirname "$SCRIPT")/../assets"
APPS="$HOME/.local/share/applications"

avisar() {
    gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications \
        --method org.freedesktop.Notifications.Notify "Telas LCD" 0 video-display "Telas LCD" "$1" "[]" "{}" 5000 \
        >/dev/null 2>&1 || echo "$1"
}

# Copia o PNG e imprime o caminho absoluto: o COSMIC não resolve nome de ícone
# sem index.theme no hicolor local.
instalar_icone() {
    destino="$HOME/.local/share/icons/$1.png"
    mkdir -p "$(dirname "$destino")"
    cp "$ASSETS/$1.png" "$destino"
    echo "$destino"
}

# Publica um .desktop já escrito em $APPS: área de trabalho e dock do COSMIC.
publicar() {
    entrada="$APPS/$1.desktop"
    update-desktop-database "$APPS" 2>/dev/null || true
    mesa=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
    if [ -d "$mesa" ]; then
        cp "$entrada" "$mesa/" && chmod +x "$mesa/$1.desktop"
        gio set "$mesa/$1.desktop" metadata::trusted true 2>/dev/null || true
    fi
    favoritos="$HOME/.config/cosmic/com.system76.CosmicAppList/v1/favorites"
    if [ -f "$favoritos" ] && ! grep -q "\"$1\"" "$favoritos"; then
        # Lista RON: entra como último item antes do "]" final.
        sed -i "\$ s/^]\$/    \"$1\",\\n]/" "$favoritos"
        echo "Fixado na dock do COSMIC: $1"
    fi
    if command -v gsettings >/dev/null && gsettings list-keys org.gnome.shell 2>/dev/null | grep -qx favorite-apps; then
        atuais=$(gsettings get org.gnome.shell favorite-apps)
        case "$atuais" in
            *"'$1.desktop'"*) ;;
            "@as []") gsettings set org.gnome.shell favorite-apps "['$1.desktop']" && echo "Fixado na dock do GNOME: $1" ;;
            *) gsettings set org.gnome.shell favorite-apps "${atuais%]}, '$1.desktop']" && echo "Fixado na dock do GNOME: $1" ;;
        esac
    fi
    echo "Atalho criado: $entrada"
}

atalho_telas() {
    icone=$(instalar_icone telas-lcd)
    cat > "$APPS/telas-lcd.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=Ligar telas LCD
Comment=Liga o Liketec (lcd-telas) e o Round5 (hongtai-panel)
Exec="$SCRIPT" ligar
Icon=$icone
Terminal=false
Categories=System;Monitor;
Actions=desligar;

[Desktop Action desligar]
Name=Desligar telas LCD
Exec="$SCRIPT" desligar
FIM
    publicar telas-lcd
}

# Janela de configuração do Liketec; roda no Python da distro, que tem o GTK4.
atalho_liketec() {
    py=$( [ -x /usr/bin/python3 ] && echo /usr/bin/python3 || command -v python3 )
    "$py" -c 'import gi; gi.require_version("Gtk", "4.0")' 2>/dev/null \
        || { echo "PyGObject/GTK4 ausente no $py; atalho do Liketec ignorado"; return; }
    raiz=$(dirname "$(dirname "$SCRIPT")")
    icone=$(instalar_icone liketec)
    cat > "$APPS/lcd-telas-liketec.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=Painel LCD (Liketec)
Comment=Escolhe o tema e as opções da tela do gabinete (lcd-telas)
Exec=env PYTHONPATH="$raiz" $py -m lcd_telas.gui
Icon=$icone
Terminal=false
Categories=System;Monitor;
StartupWMClass=io.github.pauloborgesccb.LcdTelas
FIM
    publicar lcd-telas-liketec
}

# Substitui o .desktop do hongtai-panel (mesmo id) por um com nome em português e ícone próprio.
atalho_round5() {
    bin=$(command -v hongtai-panel || echo "$HOME/.local/bin/hongtai-panel")
    [ -x "$bin" ] || { echo "hongtai-panel não instalado; atalho do Round5 ignorado"; return; }
    icone=$(instalar_icone round5)
    cat > "$APPS/hongtai-panel.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=Painel LCD (Round5)
Comment=Personaliza a tela do water cooler (hongtai-panel)
Exec="$bin" gui
Icon=$icone
Terminal=false
Categories=System;Monitor;
FIM
    publicar hongtai-panel
}

case "${1:-ligar}" in
    ligar)
        systemctl --user restart $SERVICOS
        sleep 3
        ativos=$(systemctl --user is-active $SERVICOS | grep -c '^active$')
        avisar "$ativos de 2 telas ligadas"
        ;;
    desligar)
        systemctl --user stop $SERVICOS
        avisar "Telas desligadas"
        ;;
    atalho)
        atalho_telas
        atalho_liketec
        atalho_round5
        ;;
    *)
        echo "uso: $0 [ligar|desligar|atalho]" >&2
        exit 2
        ;;
esac
