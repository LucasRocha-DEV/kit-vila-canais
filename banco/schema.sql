-- Schema das tabelas da Vila dos Canais no OpenBot (SQLite via openbot.execute_data).
-- Cole ou execute via Diretor na primeira configuração da equipe.

CREATE TABLE IF NOT EXISTS videos_esteira (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_key TEXT NOT NULL UNIQUE,
  canal TEXT NOT NULL,
  formato TEXT NOT NULL,
  tema TEXT,
  etapa TEXT NOT NULL DEFAULT 'fila',
  responsavel TEXT,
  status TEXT NOT NULL DEFAULT 'na_fila',
  prioridade INTEGER NOT NULL DEFAULT 5,
  depois_de TEXT,
  pasta TEXT,
  arquivo_final TEXT,
  thumb TEXT,
  resumo TEXT,
  pedido_por TEXT,
  criado_em TEXT NOT NULL DEFAULT (datetime('now')),
  atualizado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS correcoes_do_criador (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  regra_key TEXT NOT NULL UNIQUE,
  canal TEXT NOT NULL,
  etapa TEXT NOT NULL,
  regra TEXT NOT NULL,
  porque TEXT,
  video_origem TEXT,
  ativa INTEGER NOT NULL DEFAULT 1,
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS vigia_estado (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chave TEXT NOT NULL UNIQUE,
  valor TEXT,
  atualizado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS canais_nota_semanal (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nota_key TEXT NOT NULL UNIQUE,
  canal TEXT NOT NULL,
  semana TEXT NOT NULL,
  nota TEXT NOT NULL,
  inscritos INTEGER,
  views_7d INTEGER,
  ctr_medio REAL,
  retencao_media REAL,
  melhor_video TEXT,
  pior_video TEXT,
  observacao TEXT,
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS roteiros_aprovados (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  roteiro_key TEXT NOT NULL UNIQUE,
  casa_key TEXT NOT NULL,
  video_key TEXT,
  titulo TEXT,
  arquivo TEXT NOT NULL,
  nota_fiscal REAL,
  retencao_real REAL,
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS casas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  casa_key TEXT NOT NULL UNIQUE,
  nome TEXT NOT NULL,
  nicho TEXT,
  idioma TEXT NOT NULL DEFAULT 'pt-BR',
  formato TEXT NOT NULL DEFAULT 'longo',
  voz TEXT,
  gerador_imagem TEXT,
  gerador_clipes TEXT,
  pasta TEXT,
  energia INTEGER NOT NULL DEFAULT 1,
  nivel INTEGER NOT NULL DEFAULT 1,
  xp INTEGER NOT NULL DEFAULT 0,
  nota_semana TEXT,
  status TEXT NOT NULL DEFAULT 'ativa',
  criado_em TEXT NOT NULL DEFAULT (datetime('now')),
  atualizado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS vila_xp (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  evento_key TEXT NOT NULL UNIQUE,
  tipo TEXT NOT NULL,
  quem TEXT NOT NULL,
  casa_key TEXT,
  video_key TEXT,
  etapa TEXT,
  pontos INTEGER NOT NULL,
  motivo TEXT,
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);
