"""Configuração persistente do lcd-telas, editada pela janela e lida pelo serviço.

Opções de linha de comando continuam valendo e passam por cima do arquivo.
"""
import json
import os
from pathlib import Path

ARQUIVO = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "lcd-telas" / "config.json"

PADRAO = {
    "tema": None,          # nome da pasta em temas-vmax/; None = painel embutido
    "fps": 15,
    "idioma": "pt",        # "pt" ou "original"
    "contorno": True,      # contorno de contraste nos textos dos temas
    "clima": None,         # "Cidade" ou "lat,lon"
    "disco": ["C=/"],      # LETRA=PONTO para os campos Disco C/D/E/F dos temas
    "vmax_rotacao": 90,
    "intervalo": 1.0,
}


def carregar() -> dict:
    cfg = dict(PADRAO)
    try:
        cfg.update({k: v for k, v in json.loads(ARQUIVO.read_text()).items() if k in PADRAO})
    except (OSError, ValueError):
        pass
    return cfg


def salvar(cfg: dict) -> None:
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    temporario = ARQUIVO.with_suffix(".tmp")
    temporario.write_text(json.dumps({k: cfg.get(k, v) for k, v in PADRAO.items()}, indent=2, ensure_ascii=False))
    temporario.replace(ARQUIVO)
