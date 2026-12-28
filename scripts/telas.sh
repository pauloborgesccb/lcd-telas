#!/bin/sh
# Liga, desliga ou reinicia as duas telas: Liketec (lcd-telas) e Round5 (hongtai-panel).
# Uso: telas.sh [ligar|desligar|atalho]
SERVICOS="lcd-telas.service hongtai-panel.service"

avisar() {
    gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications \
        --method org.freedesktop.Notifications.Notify "Telas LCD" 0 video-display "Telas LCD" "$1" "[]" "{}" 5000 \
        >/dev/null 2>&1 || echo "$1"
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
        # Cria "Ligar telas LCD" no menu, na área de trabalho e na dock do COSMIC,
        # com "Desligar" no clique direito.
        script=$(readlink -f "$0")
        icones="$HOME/.local/share/icons/hicolor/scalable/apps"
        mkdir -p "$icones"
        cp "$(dirname "$script")/../assets/telas-lcd.svg" "$icones/telas-lcd.svg"
        gtk-update-icon-cache -q -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
        entrada="$HOME/.local/share/applications/telas-lcd.desktop"
        mkdir -p "$(dirname "$entrada")"
        cat > "$entrada" <<FIM
[Desktop Entry]
Type=Application
Name=Ligar telas LCD
Comment=Liga o Liketec (lcd-telas) e o Round5 (hongtai-panel)
Exec="$script" ligar
Icon=telas-lcd
Terminal=false
Categories=System;Monitor;
Actions=desligar;

[Desktop Action desligar]
Name=Desligar telas LCD
Exec="$script" desligar
FIM
        update-desktop-database "$(dirname "$entrada")" 2>/dev/null || true
        mesa=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
        if [ -d "$mesa" ]; then
            cp "$entrada" "$mesa/" && chmod +x "$mesa/telas-lcd.desktop"
            gio set "$mesa/telas-lcd.desktop" metadata::trusted true 2>/dev/null || true
        fi
        favoritos="$HOME/.config/cosmic/com.system76.CosmicAppList/v1/favorites"
        if [ -f "$favoritos" ] && ! grep -q '"telas-lcd"' "$favoritos"; then
            # Lista RON: entra como último item antes do "]" final.
            sed -i '$ s/^]$/    "telas-lcd",\n]/' "$favoritos"
            echo "Fixado na dock do COSMIC"
        fi
        echo "Atalho criado: $entrada"
        ;;
    *)
        echo "uso: $0 [ligar|desligar|atalho]" >&2
        exit 2
        ;;
esac
