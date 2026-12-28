# lcd-telas

Telas LCD USB de gabinete e de water cooler funcionando no Linux, sem Windows nem VM.

Feito e testado no Pop!_OS 24.04 (COSMIC/Wayland) com:

| Tela | USB | Firmware informado | Software no Windows |
|---|---|---|---|
| Gabinete **Liketec Cygnus** (1920×462) | `33c3:f101` `HL VMAX` | `VMAXB16`, 462×1920 | VMAX |
| Water cooler **Round5 Notus** (3,5") | `33c3:7791` `HONGTAI MONITOR` | `TXW818-ST7796-3.5inch-hor`, 480×320, fw 3.2 | R5ync |

Outros gabinetes e coolers com os mesmos IDs USB e firmware devem funcionar, mas não foram testados.

O que este projeto faz:

- **Liketec:** toca os **temas do VMAX** que você já tem no Windows (vídeo de fundo, textos, barras, imagens e visualizador de áudio), com telemetria real do Linux e textos traduzidos para português. Sem tema, mostra um painel próprio de CPU, GPU, memória, rede e relógio.
- **Round5:** fica com o [hongtai-panel](https://github.com/pauloborgesccb/hongtai-panel) (fork com rotação de 180° corrigida e interface em português), que tem interface gráfica com fundo em imagem ou vídeo, layouts e cores. O `lcd-telas` também tem um layout simples para o Round5, se preferir um processo só.

## Instalação rápida

Funciona em qualquer distro com **systemd**. O instalador reconhece `apt` (Debian, Ubuntu, Mint, Pop!_OS), `dnf` (Fedora), `pacman` (Arch, Manjaro) e `zypper` (openSUSE). Foi testado no Pop!_OS 24.04; nas outras os nomes de pacote seguem a documentação de cada distro, mas não foram testados.

```bash
git clone https://github.com/pauloborgesccb/lcd-telas.git ~/lcd-telas
cd ~/lcd-telas
./instalar.sh
```

Ele instala os pacotes (pede a senha do sudo), a regra udev, o ambiente Python, o serviço do Liketec, o hongtai-panel para o Round5 e os atalhos. Depois, abra o **Painel LCD (Liketec)** para importar os temas do VMAX, escolher o tema e a cidade da previsão. Também dá pela linha de comando:

```bash
./instalar.sh --tema "Nome do tema" --clima "Sua cidade"
```

Opções: `--sem-round5` (o `lcd-telas` cuida das duas telas), `--sem-sistema` (pula pacotes e udev, sem sudo), `--fps N`. Rodar de novo é seguro.

As seções abaixo descrevem a instalação manual, passo a passo.

## 1. Pré-requisitos

No Debian e derivados (nas outras distros, veja `pacotes()` em `instalar.sh`):

```bash
sudo apt install python3-venv ffmpeg pulseaudio-utils fontconfig
```

- Python 3.10 ou mais novo.
- `ffmpeg` toca o vídeo de fundo dos temas; `parec` (do `pulseaudio-utils`, funciona com PipeWire) alimenta o visualizador de áudio.
- GPU NVIDIA é lida pelo NVML (vem com o driver). Sem NVIDIA, os campos de GPU aparecem como `--`.

## 2. Permissão das telas (udev)

As duas telas aparecem como porta serial (`/dev/ttyACM*`). Libere o acesso para o seu usuário:

```bash
sudo cp udev/99-lcd-33c3.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=tty
```

Confira (as duas linhas precisam de `crw-rw-rw-`):

```bash
ls -l /dev/serial/by-id/
ls -l /dev/ttyACM*
```

## 3. Liketec Cygnus (lcd-telas)

### Instalar

```bash
git clone https://github.com/pauloborgesccb/lcd-telas.git ~/lcd-telas
cd ~/lcd-telas
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Teste com o layout embutido (Ctrl+C para sair):

```bash
.venv/bin/python -m lcd_telas --so liketec
```

### Copiar os temas do Windows

Os temas do VMAX ficam, já descompactados, em:

```
C:\Users\<seu usuário>\AppData\Local\Vmax\themes\
```

Com a partição do Windows montada (no gerenciador de arquivos, ou `udisksctl mount -b /dev/<partição> -o ro`), copie cada pasta para `temas-vmax/`, usando o nome do tema (linha `name:` do `Setting.txt`):

```bash
cd "/media/$USER/<partição do Windows>/Users/<seu usuário>/AppData/Local/Vmax/themes"
for d in */; do
  n=$(sed -n 's/^\xEF\xBB\xBF//; s/^name://p' "$d/Setting.txt" | head -1 | tr -d '\r')
  cp -r "$d" ~/lcd-telas/temas-vmax/"$n"
done
```

Liste e teste:

```bash
cd ~/lcd-telas
.venv/bin/python -m lcd_telas --listar-temas
.venv/bin/python -m lcd_telas --so liketec --tema "Nome do tema" --fps 15
```

Os temas, vídeos e fontes do VMAX são dos autores deles e **não** vêm neste repositório.

### Painel LCD (Liketec)

Janela para configurar a tela do gabinete, no estilo do VMAX: escolhe o tema com prévia, quadros por segundo, idioma dos textos, contorno nos textos, cidade do clima, discos e orientação, e tem o botão **Importar do Windows…** para copiar os temas da pasta `AppData/Local/Vmax/themes`. **Aplicar** salva e reinicia o serviço.

Abra pelo menu (**Painel LCD (Liketec)**, criado por `scripts/telas.sh atalho`) ou:

```bash
PYTHONPATH=~/lcd-telas /usr/bin/python3 -m lcd_telas.gui
```

Ela roda no Python da distro, que tem o GTK4 (`python3-gi`, `gir1.2-gtk-4.0`, `python3-pil`). A prévia usa valores de exemplo.

### Opções

Ficam em `~/.config/lcd-telas/config.json` (o arquivo que a janela edita). Na linha de comando, passam por cima do arquivo:

| Opção | Padrão | O que faz |
|---|---|---|
| `--tema NOME` | nenhum | tema VMAX da pasta `temas-vmax/` |
| `--fps N` | 15 | quadros por segundo do tema (30 funciona, mas 15 é o padrão por segurança) |
| `--idioma pt\|original` | `pt` | traduz títulos e dia da semana do tema |
| `--contorno` / `--no-contorno` | ligado | borda clara ou escura em volta dos textos, para ler sobre qualquer fundo |
| `--disco LETRA=PONTO` | `C=/` | o que os campos "Disco C/D/E/F" medem (repetível) |
| `--clima CIDADE` | nenhum | mínima e máxima do dia pelo [Open-Meteo](https://open-meteo.com) ("Cidade" ou "lat,lon") |
| `--vmax-rotacao GRAUS` | 90 | rotação do Liketec (a tela é 462×1920 em pé) |
| `--so liketec\|round5` | as duas | roda só uma tela |
| `--intervalo S` | 1.0 | segundos entre leituras de sensores |

### Rodar como serviço (inicia no login)

O serviço lê o `config.json`; o `instalar.sh` já faz isto. À mão:

```bash
mkdir -p ~/.config/systemd/user
cp systemd/lcd-telas.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now lcd-telas
```

Log e reinício:

```bash
journalctl --user -u lcd-telas -f
systemctl --user restart lcd-telas
```

### O que dos temas VMAX é suportado

| Elemento / dado | Situação |
|---|---|
| Fundo `back.mp4` ou `back.png` | ok (vídeo em loop pelo ffmpeg) |
| `Text`, `BorderLine` (barras), imagens `.png` | ok, com as fontes do próprio tema |
| `AudioVisualizerControl` | ok, espectro do áudio que está tocando |
| CPU/GPU: uso, temperatura, frequência; potência da GPU | ok |
| Potência da CPU (`CpuTEC`) | `--`: o RAPL do kernel só é legível pelo root |
| Clima (`LowWeather`, `Heightweather`) | com `--clima`, pelo Open-Meteo (gratuito, sem chave; só a cidade sai da máquina) |
| Data (`CurrentDates`) | `dd/mm/aaaa` em português, `aaaa.mm.dd` com `--idioma original` |
| Disco C/D/E/F | conforme `--disco` |

Quando a fonte do tema não tem um caractere acentuado (ex.: `ç` na fonte pixelada do ROG FANS), o texto sai sem o acento em vez de um quadrado.

## 4. Round5 Notus (hongtai-panel)

Use o fork [pauloborgesccb/hongtai-panel](https://github.com/pauloborgesccb/hongtai-panel), que corrige a imagem de cabeça para baixo (o painel informa `angle=180` e o projeto original ignorava) e traduz a interface e os rótulos do painel.

```bash
sudo apt install ffmpeg python3-pil python3-psutil python3-serial python3-gi python3-gi-cairo \
  gir1.2-gtk-4.0 gstreamer1.0-pipewire gstreamer1.0-plugins-good
git clone https://github.com/pauloborgesccb/hongtai-panel.git ~/apps/hongtai-panel
cd ~/apps/hongtai-panel && ./install.sh
```

Se o Python do sistema recusar o `pip install --user` (PEP 668, "externally managed"), o `install.sh` do fork instala um wrapper que roda direto do clone, já que as dependências vieram da distro. Ele prefere o `/usr/bin/python3` a shims de pyenv/conda, que não enxergam o GTK.

Depois abra **Painel LCD** no menu (ou `hongtai-panel gui`) para escolher layout, cores e fundo.

Observação para COSMIC: o modo **Espelhar uma tela** não funciona rodando como serviço, porque o COSMIC não abre o diálogo de compartilhamento para o processo em segundo plano. O painel congela no último quadro; volte para "Exibir no painel".

## Rodar as duas telas ao mesmo tempo

Cada tela só pode ter um programa. Combinação recomendada:

- `lcd-telas --so liketec --tema ...` para o Liketec
- `hongtai-panel` para o Round5

Ou só o `lcd-telas`, sem `--so`, com o layout simples dele no Round5.

### Atalho para ligar e desligar

Com os dois serviços instalados, crie o atalho **Ligar telas LCD**, com ícone próprio, no menu de aplicativos, na área de trabalho e fixado na dock do COSMIC (clique direito: **Desligar telas LCD**):

```bash
~/lcd-telas/scripts/telas.sh atalho
```

O mesmo comando cria também **Painel LCD (Liketec)** e, se o hongtai-panel estiver instalado, **Painel LCD (Round5)**, cada um com ícone próprio e fixado na dock (COSMIC ou GNOME).

O mesmo script funciona no terminal com `ligar` ou `desligar`.

## Protocolos (resumo)

- **Liketec / VMAXB16** (`33c3:f101`): identidade com `F0 A5 5A 0F` (responde `VMAXB16<largura>*<altura>...`); depois cada quadro é um JPEG cru 462×1920, enviado pelo menos a cada 3,5 s.
- **HONGTAI** (`33c3:7791`): quadros de controle `55 AA <tam u16> <opcode> <payload> <soma u16>`; `0x06` devolve JSON com modelo, resolução e ângulo; `0x11` é keepalive; imagem é `<tam u32> <JPEG> <soma u16>` (firmware > 2.8).

## Créditos

Protocolos aprendidos com [LexYoung2005/ds916-linux](https://github.com/LexYoung2005/ds916-linux) (VMAXB16) e [GOG1071/hongtai-panel](https://github.com/GOG1071/hongtai-panel) (HONGTAI). O código deste repositório é próprio, sob licença MIT.
