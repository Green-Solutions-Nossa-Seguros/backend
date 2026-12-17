"""Modelo de dados: apólice, observação, evento, decisão, pagamento, notificação e auditoria."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, agora


class Utilizador(Base):
    __tablename__ = "utilizadores"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    nome: Mapped[str] = mapped_column(String(120))
    perfil: Mapped[str] = mapped_column(String(16))  # cliente | gestor | operador
    senha_hash: Mapped[str] = mapped_column(String(255))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class ConfigProduto(Base):
    """Cada alteração das regras cria uma nova versão; as anteriores nunca são apagadas."""
    __tablename__ = "config_produto"
    __table_args__ = (UniqueConstraint("produto_id", "versao"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    produto_id: Mapped[str] = mapped_column(String(64))
    versao: Mapped[int] = mapped_column(Integer)
    conteudo: Mapped[dict] = mapped_column(JSON)
    motivo: Mapped[str] = mapped_column(Text, default="")
    criado_por: Mapped[str] = mapped_column(String(64))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class Apolice(Base):
    __tablename__ = "apolices"
    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(String(32), unique=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("utilizadores.id"))
    agricultor_nome: Mapped[str] = mapped_column(String(120))
    regiao: Mapped[str] = mapped_column(String(32))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    cultura: Mapped[str] = mapped_column(String(32))
    area_ha: Mapped[float] = mapped_column(Float)
    fase: Mapped[str] = mapped_column(String(48))
    risco: Mapped[str] = mapped_column(String(48))
    data_sementeira: Mapped[date] = mapped_column(Date)
    janela_inicio: Mapped[date] = mapped_column(Date)
    janela_fim: Mapped[date] = mapped_column(Date)
    capital: Mapped[float] = mapped_column(Float)
    premio: Mapped[float] = mapped_column(Float)
    premio_detalhe: Mapped[dict] = mapped_column(JSON)
    limiares: Mapped[dict] = mapped_column(JSON)
    taxas: Mapped[dict] = mapped_column(JSON)
    produto_id: Mapped[str] = mapped_column(String(64))
    config_versao: Mapped[int] = mapped_column(Integer)
    estado: Mapped[str] = mapped_column(String(24), default="EMITIDA")
    emitida_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class Evento(Base):
    """Mensagem recebida de uma fonte (INAMET, GGPEN, CHIRPS, simulação...). Idempotente pela chave."""
    __tablename__ = "eventos"
    id: Mapped[int] = mapped_column(primary_key=True)
    chave_idempotencia: Mapped[str] = mapped_column(String(160), unique=True)
    fonte: Mapped[str] = mapped_column(String(48))
    tipo: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    estado: Mapped[str] = mapped_column(String(24))
    recebido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    recebido_por: Mapped[str] = mapped_column(String(64))


class Observacao(Base):
    """Leitura diária de precipitação. Uma correcção cria nova versão; nada é apagado."""
    __tablename__ = "observacoes"
    __table_args__ = (UniqueConstraint("fonte", "regiao", "data", "versao"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    regiao: Mapped[str] = mapped_column(String(32))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    data: Mapped[date] = mapped_column(Date)
    valor_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    fonte: Mapped[str] = mapped_column(String(48))
    dataset: Mapped[str] = mapped_column(String(120))
    versao: Mapped[int] = mapped_column(Integer, default=1)
    evento_id: Mapped[int | None] = mapped_column(ForeignKey("eventos.id"), nullable=True)
    recebida_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class Decisao(Base):
    """Resultado do motor de sinistros para uma apólice e uma janela. Uma só por chave de evento."""
    __tablename__ = "decisoes"
    id: Mapped[int] = mapped_column(primary_key=True)
    chave_evento: Mapped[str] = mapped_column(String(160), unique=True)
    apolice_id: Mapped[int] = mapped_column(ForeignKey("apolices.id"))
    fonte: Mapped[str] = mapped_column(String(48))
    p30: Mapped[float] = mapped_column(Float)
    nivel: Mapped[str] = mapped_column(String(16))
    taxa: Mapped[float] = mapped_column(Float)
    montante: Mapped[float] = mapped_column(Float)
    estado: Mapped[str] = mapped_column(String(32))  # SEM_INDEMNIZACAO | PAGAMENTO_PENDENTE | PENDENTE_OPERADOR | PAGO
    qualidade: Mapped[dict] = mapped_column(JSON)
    passos: Mapped[list] = mapped_column(JSON)
    explicacao: Mapped[str] = mapped_column(Text)
    config_versao: Mapped[int] = mapped_column(Integer)
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class Pagamento(Base):
    __tablename__ = "pagamentos"
    id: Mapped[int] = mapped_column(primary_key=True)
    decisao_id: Mapped[int] = mapped_column(ForeignKey("decisoes.id"), unique=True)  # nunca dois pagamentos por decisão
    chave: Mapped[str] = mapped_column(String(80), unique=True)  # apólice|início da janela: nunca dois pagamentos por janela
    apolice_id: Mapped[int] = mapped_column(ForeignKey("apolices.id"))
    montante: Mapped[float] = mapped_column(Float)
    estado: Mapped[str] = mapped_column(String(16))  # PAGO (simulado)
    referencia: Mapped[str] = mapped_column(String(48))
    aprovado_por: Mapped[str] = mapped_column(String(64))
    pago_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class Notificacao(Base):
    __tablename__ = "notificacoes"
    id: Mapped[int] = mapped_column(primary_key=True)
    utilizador_id: Mapped[int] = mapped_column(ForeignKey("utilizadores.id"))
    apolice_id: Mapped[int | None] = mapped_column(ForeignKey("apolices.id"), nullable=True)
    semaforo: Mapped[str] = mapped_column(String(10))  # verde | amarelo | vermelho
    titulo: Mapped[str] = mapped_column(String(160))
    mensagem: Mapped[str] = mapped_column(Text)
    lida: Mapped[bool] = mapped_column(Boolean, default=False)
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class RegistoAuditoria(Base):
    """Registo só de acrescentar. Cada linha guarda o hash da anterior (cadeia SHA-256)."""
    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    momento: Mapped[str] = mapped_column(String(40))  # ISO 8601 UTC, guardado como texto para o hash ser estável
    actor: Mapped[str] = mapped_column(String(64))
    accao: Mapped[str] = mapped_column(String(64))
    entidade: Mapped[str] = mapped_column(String(32))
    entidade_id: Mapped[str] = mapped_column(String(64))
    estado_anterior: Mapped[str | None] = mapped_column(String(32), nullable=True)
    estado_novo: Mapped[str | None] = mapped_column(String(32), nullable=True)
    evidencia: Mapped[dict] = mapped_column(JSON)
    hash_anterior: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)
