# app.py
# API pública que serve os dados de transmissão de jogos a partir de um
# banco SQLite publicado diariamente no GitHub.

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from contextlib import contextmanager
from typing import List, Optional
import sqlite3
import urllib.request
import os
import time
import threading

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
# URL "raw" do banco no GitHub. Troque SEU_USUARIO e SEU_REPO pelos seus.
# Se o seu branch padrão for "master" em vez de "main", ajuste também.
URL_DB = os.environ.get(
    "URL_DB",
    "https://raw.githubusercontent.com/SEU_USUARIO/SEU_REPO/main/banco_transmissao_jogos.db",
)

# Caminho local no servidor (disco efêmero). O arquivo é rebaixado quando preciso.
DB_LOCAL = "/tmp/banco_transmissao_jogos.db"

TABELA = "minha_tabela"
COLUNAS = ["title", "channel", "channel_id", "start", "stop"]

# A cada quantos segundos rebaixar o banco do GitHub (6 horas).
INTERVALO_ATUALIZACAO = 6 * 60 * 60


# ---------------------------------------------------------------------------
# Download do banco
# ---------------------------------------------------------------------------
def baixar_banco() -> None:
    try:
        urllib.request.urlretrieve(URL_DB, DB_LOCAL)
        print("Banco atualizado a partir do GitHub.")
    except Exception as e:
        print(f"Falha ao baixar o banco: {e}")


def atualizador_periodico() -> None:
    while True:
        time.sleep(INTERVALO_ATUALIZACAO)
        baixar_banco()


# ---------------------------------------------------------------------------
# Aplicação
# ---------------------------------------------------------------------------
app = FastAPI(
    title="API de Transmissão de Jogos",
    description="Consulta a grade de transmissão de jogos (título, canal, horários).",
    version="1.0.0",
)

# Libera o acesso a partir de qualquer site/front-end (API de domínio público).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    baixar_banco()  # baixa assim que a API sobe
    threading.Thread(target=atualizador_periodico, daemon=True).start()


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_LOCAL, check_same_thread=False)
    conn.row_factory = sqlite3.Row  # retorna linhas como dicionários
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/")
def health():
    return {"status": "ok", "mensagem": "API no ar. Veja /docs para a documentação."}


@app.get("/transmissoes", response_model=List[dict])
def listar_transmissoes(
    limit: int = Query(100, le=1000, description="Quantidade máxima de registros"),
    offset: int = Query(0, description="Quantos registros pular (paginação)"),
    channel: Optional[str] = Query(None, description="Filtrar por nome do canal"),
):
    """Lista as transmissões. Permite paginar e filtrar por canal."""
    consulta = f"SELECT {', '.join(COLUNAS)} FROM {TABELA}"
    params: list = []

    if channel:
        consulta += " WHERE channel LIKE ?"
        params.append(f"%{channel}%")

    consulta += " LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    with get_db() as conn:
        rows = conn.execute(consulta, params).fetchall()
        return [dict(r) for r in rows]


@app.get("/buscar", response_model=List[dict])
def buscar_por_titulo(
    q: str = Query(..., description="Texto a procurar no título"),
    limit: int = Query(100, le=1000),
):
    """Busca transmissões cujo título contenha o texto informado."""
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT {', '.join(COLUNAS)} FROM {TABELA} "
            f"WHERE title LIKE ? LIMIT ?",
            (f"%{q}%", limit),
        ).fetchall()
        return [dict(r) for r in rows]


@app.get("/canais", response_model=List[dict])
def listar_canais():
    """Lista os canais distintos presentes na base."""
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT DISTINCT channel, channel_id FROM {TABELA} ORDER BY channel"
        ).fetchall()
        return [dict(r) for r in rows]
