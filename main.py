import os
import re
from datetime import datetime, timedelta, timezone
from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "chave_secreta_bancadapro_saas")

TZ_BR = timezone(timedelta(hours=-3))


def agora_br():
    return datetime.now(TZ_BR)


# Configuração da Base de Dados
database_url = os.environ.get("DATABASE_URL")

if database_url:
    database_url = database_url.strip().strip('"').strip("'")
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg2://", 1)
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///lung_infocell.db'

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


def apenas_numeros(texto):
    if not texto:
        return ""
    return re.sub(r'\D', '', str(texto))


def parse_valor_moeda(valor):
    if valor is None:
        return None
    texto = str(valor).strip().lower()
    if not texto or "definir" in texto:
        return None
    limpo = texto.replace("r$", "").replace(" ", "").replace(".", "").replace(",", ".")
    limpo_num = re.sub(r'[^0-9.-]', '', limpo)
    try:
        quantia = float(limpo_num)
        if quantia < 0:
            return None
        return round(quantia, 2)
    except ValueError:
        return None


def formatar_brl(valor):
    quantia = float(valor or 0.0)
    return f"R$ {quantia:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def parse_data_mov(data_str):
    if not data_str:
        return None
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(data_str).strip(), fmt)
        except ValueError:
            continue
    return None


def parse_data_br(data_str):
    if not data_str:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(data_str).strip(), fmt)
        except ValueError:
            continue
    return None


def parse_filtro_mes(mes_str):
    """Aceita 'YYYY-MM' ou 'MM/YYYY' e retorna (ano, mes) ou None."""
    if not mes_str:
        return None
    texto = str(mes_str).strip()
    for fmt in ("%Y-%m", "%m/%Y"):
        try:
            dt = datetime.strptime(texto, fmt)
            return dt.year, dt.month
        except ValueError:
            continue
    return None


def validar_senha_forte(senha):
    if not senha or len(senha) < 8:
        return False, "A senha deve ter pelo menos 8 caracteres."
    if not re.search(r'[A-Z]', senha):
        return False, "A senha deve conter pelo menos uma letra maiúscula."
    if not re.search(r'[a-z]', senha):
        return False, "A senha deve conter pelo menos uma letra minúscula."
    if not re.search(r'[0-9]', senha):
        return False, "A senha deve conter pelo menos um número."
    if not re.search(r'[^A-Za-z0-9]', senha):
        return False, "A senha deve conter pelo menos um caractere especial."
    return True, ""


# --- MODELOS DO BANCO DE DADOS ---

class Empresa(db.Model):
    __tablename__ = 'empresas'
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(50), unique=True, nullable=False)
    telefone_whatsapp = db.Column(db.String(30), nullable=False)
    endereco = db.Column(db.String(200), nullable=False)
    horario = db.Column(db.String(100), nullable=True)
    cor_primaria = db.Column(db.String(20), nullable=False, default="#ff3b30")
    servicos = db.Column(db.Text, nullable=True, default="tela_bateria,conector,computadores,acessorios")
    ativo = db.Column(db.Boolean, nullable=False, default=False)
    data_criacao = db.Column(db.String(30), nullable=True)
    data_vencimento = db.Column(db.String(30), nullable=True)

    tecnicos = db.relationship('Tecnico', backref='empresa', lazy=True)
    ordens = db.relationship('OrdemServico', backref='empresa', lazy=True)
    clientes = db.relationship('Cliente', backref='empresa', lazy=True)
    fornecedores = db.relationship('Fornecedor', backref='empresa', lazy=True)
    produtos = db.relationship('Produto', backref='empresa', lazy=True)
    movimentacoes_caixa = db.relationship('MovimentacaoCaixa', backref='empresa', lazy=True)


class Tecnico(db.Model):
    __tablename__ = 'tecnicos'
    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey('empresas.id'), nullable=False, default=1)
    usuario = db.Column(db.String(50), nullable=True, default="admin")
    senha = db.Column(db.String(100), nullable=False, default="Admin@2026")


class Cliente(db.Model):
    __tablename__ = 'clientes'
    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey('empresas.id'), nullable=False)
    nome = db.Column(db.String(100), nullable=False)
    telefone = db.Column(db.String(30), nullable=False)
    endereco = db.Column(db.String(200), nullable=True)
    documento = db.Column(db.String(30), nullable=True)


class OrdemServico(db.Model):
    __tablename__ = 'ordens_servico'
    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey('empresas.id'), nullable=False, default=1)
    codigo = db.Column(db.String(30), nullable=False)
    cliente = db.Column(db.String(100), nullable=False)
    documento = db.Column(db.String(30), nullable=True)
    telefone = db.Column(db.String(30), nullable=False)
    endereco = db.Column(db.String(200), nullable=False)
    aparelho = db.Column(db.String(100), nullable=False)
    defeito = db.Column(db.String(200), nullable=False)
    relatorio = db.Column(db.Text, nullable=True)
    avarias = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(50), nullable=False, default="Em Análise Técnica")
    valor = db.Column(db.String(50), nullable=False, default="A definir")
    custo_peca = db.Column(db.Float, nullable=False, default=0.0)
    forma_pagamento = db.Column(db.String(40), nullable=True)
    garantia = db.Column(db.String(50), nullable=True, default="90 Dias")
    termos = db.Column(db.Text, nullable=True)
    data_criacao = db.Column(db.String(30), nullable=True)
    data_atualizacao = db.Column(db.String(30), nullable=True)


class Fornecedor(db.Model):
    __tablename__ = 'fornecedores'
    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey('empresas.id'), nullable=False, index=True)
    nome = db.Column(db.String(120), nullable=False)
    contato = db.Column(db.String(100), nullable=True)
    telefone = db.Column(db.String(30), nullable=True)
    documento = db.Column(db.String(30), nullable=True)
    categoria = db.Column(db.String(80), nullable=True)
    observacoes = db.Column(db.Text, nullable=True)
    data_cadastro = db.Column(db.String(30), nullable=True)


class Produto(db.Model):
    __tablename__ = 'produtos'
    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey('empresas.id'), nullable=False, index=True)
    fornecedor_id = db.Column(db.Integer, db.ForeignKey('fornecedores.id'), nullable=True)
    nome = db.Column(db.String(120), nullable=False)
    sku = db.Column(db.String(50), nullable=True)
    categoria = db.Column(db.String(80), nullable=True)
    preco_custo = db.Column(db.Float, nullable=False, default=0.0)
    preco_venda = db.Column(db.Float, nullable=False, default=0.0)
    estoque = db.Column(db.Integer, nullable=False, default=0)
    data_cadastro = db.Column(db.String(30), nullable=True)


class MovimentacaoCaixa(db.Model):
    __tablename__ = 'movimentacoes_caixa'
    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey('empresas.id'), nullable=False, index=True)
    tipo = db.Column(db.String(20), nullable=False, default="entrada")  # entrada | saida
    origem = db.Column(db.String(30), nullable=False, default="venda_manual")  # os_entregue | venda_manual | despesa
    os_codigo = db.Column(db.String(30), nullable=True, index=True)
    produto_id = db.Column(db.Integer, db.ForeignKey('produtos.id'), nullable=True)
    descricao = db.Column(db.String(200), nullable=False)
    forma_pagamento = db.Column(db.String(40), nullable=True, default="Pix")
    valor = db.Column(db.Float, nullable=False, default=0.0)
    data_movimento = db.Column(db.String(30), nullable=False)


# --- MIGRAÇÃO AUTOMÁTICA E INICIALIZAÇÃO ---
def inicializar_banco():
    db.create_all()

    engine_name = db.engine.dialect.name
    inspector = db.inspect(db.engine)

    colunas_esperadas = {
        "empresas": {
            "ativo": "BOOLEAN DEFAULT 0" if engine_name == "sqlite" else "BOOLEAN DEFAULT FALSE",
            "data_criacao": "VARCHAR(30)",
            "data_vencimento": "VARCHAR(30)",
        },
        "tecnicos": {
            "empresa_id": "INTEGER DEFAULT 1",
            "usuario": "VARCHAR(50) DEFAULT 'admin'",
        },
        "ordens_servico": {
            "empresa_id": "INTEGER DEFAULT 1",
            "documento": "VARCHAR(30)",
            "relatorio": "TEXT",
            "avarias": "TEXT",
            "status": "VARCHAR(50) DEFAULT 'Em Análise Técnica'",
            "valor": "VARCHAR(50) DEFAULT 'A definir'",
            "custo_peca": "FLOAT DEFAULT 0",
            "forma_pagamento": "VARCHAR(40)",
            "garantia": "VARCHAR(50) DEFAULT '90 Dias'",
            "termos": "TEXT",
            "data_criacao": "VARCHAR(30)",
            "data_atualizacao": "VARCHAR(30)",
        },
        "clientes": {
            "empresa_id": "INTEGER DEFAULT 1",
            "endereco": "VARCHAR(200)",
            "documento": "VARCHAR(30)",
        },
        "fornecedores": {
            "empresa_id": "INTEGER DEFAULT 1",
            "categoria": "VARCHAR(80)",
            "observacoes": "TEXT",
            "data_cadastro": "VARCHAR(30)",
        },
        "produtos": {
            "empresa_id": "INTEGER DEFAULT 1",
            "fornecedor_id": "INTEGER",
            "sku": "VARCHAR(50)",
            "categoria": "VARCHAR(80)",
            "preco_custo": "FLOAT DEFAULT 0",
            "preco_venda": "FLOAT DEFAULT 0",
            "estoque": "INTEGER DEFAULT 0",
            "data_cadastro": "VARCHAR(30)",
        },
        "movimentacoes_caixa": {
            "empresa_id": "INTEGER DEFAULT 1",
            "origem": "VARCHAR(30) DEFAULT 'venda_manual'",
            "os_codigo": "VARCHAR(30)",
            "produto_id": "INTEGER",
            "forma_pagamento": "VARCHAR(40) DEFAULT 'Pix'",
            "data_movimento": "VARCHAR(30)",
        },
    }

    for tabela, colunas in colunas_esperadas.items():
        if not inspector.has_table(tabela):
            continue
        colunas_existentes = {col["name"] for col in inspector.get_columns(tabela)}
        for coluna, tipo in colunas.items():
            if coluna not in colunas_existentes:
                try:
                    db.session.execute(db.text(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}"))
                    db.session.commit()
                except Exception:
                    db.session.rollback()

    empresa_padrao = Empresa.query.filter_by(id=1).first()
    agora = agora_br()
    hoje_str = agora.strftime("%d/%m/%Y")
    venc_padrao_str = (agora + timedelta(days=365)).strftime("%d/%m/%Y")

    if not empresa_padrao:
        empresa_padrao = Empresa(
            id=1,
            nome="Lung InfoCell",
            slug="lung-infocell",
            telefone_whatsapp="5531972148479",
            endereco="Rua Olga Assunção, 1212 - Novo Horizonte, Betim - MG",
            horario="Seg a Sex: 08:00 - 18:00 | Sáb: 08:00 - 12:00",
            cor_primaria="#ff3b30",
            servicos="tela_bateria,conector,computadores,acessorios",
            ativo=True,
            data_criacao=hoje_str,
            data_vencimento=venc_padrao_str,
        )
        db.session.add(empresa_padrao)
        db.session.commit()
    else:
        alterou_empresa = False
        if not empresa_padrao.ativo:
            empresa_padrao.ativo = True
            alterou_empresa = True
        if not empresa_padrao.data_criacao:
            empresa_padrao.data_criacao = hoje_str
            alterou_empresa = True
        if not empresa_padrao.data_vencimento:
            empresa_padrao.data_vencimento = venc_padrao_str
            alterou_empresa = True
        if alterou_empresa:
            db.session.commit()

    tecnico = Tecnico.query.filter_by(empresa_id=1).first()
    if not tecnico:
        db.session.add(Tecnico(empresa_id=1, usuario="admin", senha="Admin@2026"))
        db.session.commit()


with app.app_context():
    try:
        inicializar_banco()
    except Exception as e:
        db.session.rollback()
        print(f"Aviso na inicialização do banco: {e}")


def obter_status_assinatura(empresa, persistir=False):
    """Calcula o estado real da assinatura sem confundir plano ativo longo com teste."""
    if not empresa:
        return {
            "ativo_valido": False,
            "em_teste": False,
            "vencido": True,
            "dias_restantes": 0,
            "status_label": "Inativa",
            "tipo_plano": "Inativo",
        }

    hoje_data = agora_br().date()
    venc_dt = parse_data_br(empresa.data_vencimento)
    criacao_dt = parse_data_br(empresa.data_criacao)

    vencido = False
    dias_restantes = None
    if venc_dt is not None:
        venc_data = venc_dt.date()
        dias_restantes = (venc_data - hoje_data).days
        vencido = hoje_data > venc_data

    if vencido and empresa.ativo:
        empresa.ativo = False
        if persistir:
            try:
                db.session.commit()
            except Exception:
                db.session.rollback()

    ativo_valido = bool(empresa.ativo) and not vencido

    em_teste = False
    if ativo_valido and criacao_dt is not None and venc_dt is not None:
        duracao_inicial = (venc_dt.date() - criacao_dt.date()).days
        idade_conta = (hoje_data - criacao_dt.date()).days
        if 0 <= duracao_inicial <= 7 and idade_conta <= 7 and (dias_restantes is not None and dias_restantes <= 7):
            em_teste = True

    if not ativo_valido:
        status_label = "Vencida / Inativa" if vencido else "Suspensa"
        tipo_plano = "Inativo"
    elif em_teste:
        status_label = "Teste Grátis"
        tipo_plano = "Teste (7 dias)"
    else:
        status_label = "Plano Ativo"
        tipo_plano = "Mensal / Ativo"

    return {
        "ativo_valido": ativo_valido,
        "em_teste": em_teste,
        "vencido": vencido,
        "dias_restantes": dias_restantes,
        "status_label": status_label,
        "tipo_plano": tipo_plano,
    }


def verificar_vencimento_empresa(empresa):
    info = obter_status_assinatura(empresa, persistir=True)
    return info["ativo_valido"]


def calcular_novo_vencimento_30_dias(empresa):
    hoje_data = agora_br().date()
    venc_dt = parse_data_br(empresa.data_vencimento) if empresa else None
    if venc_dt is not None and venc_dt.date() >= hoje_data:
        base_data = venc_dt.date()
    else:
        base_data = hoje_data
    return (base_data + timedelta(days=30)).strftime("%d/%m/%Y")


def buscar_empresa_por_slug(slug):
    if not slug:
        return None
    limpo = re.sub(r'[^a-z0-9-]', '', str(slug).strip().lower())
    if not limpo:
        return None
    return Empresa.query.filter(db.func.lower(Empresa.slug) == limpo).first()


def resolver_empresa_sessao(slug_explicito=None):
    if slug_explicito:
        empresa = buscar_empresa_por_slug(slug_explicito)
        if empresa:
            session['empresa_id'] = empresa.id
            session['loja_slug'] = empresa.slug
            return empresa

    empresa_id = session.get('empresa_id')
    if empresa_id:
        empresa = Empresa.query.get(empresa_id)
        if empresa:
            session['loja_slug'] = empresa.slug
            return empresa

    loja_slug = session.get('loja_slug')
    if loja_slug:
        empresa = buscar_empresa_por_slug(loja_slug)
        if empresa:
            session['empresa_id'] = empresa.id
            return empresa

    return Empresa.query.filter_by(id=1).first()


def url_login_loja(empresa=None, slug=None):
    slug_final = slug or (empresa.slug if empresa else session.get('loja_slug'))
    if slug_final:
        return url_for('login', loja=slug_final)
    return url_for('login')


def get_empresa_atual():
    return resolver_empresa_sessao()


def sincronizar_os_no_caixa(os_item, data_ref_str=None):
    """Garante que OS com status 'Entregue' exista no caixa sem duplicar, e remove se mudar de status."""
    mov_existente = MovimentacaoCaixa.query.filter_by(
        empresa_id=os_item.empresa_id,
        os_codigo=os_item.codigo,
        origem="os_entregue"
    ).first()

    valor_num = parse_valor_moeda(os_item.valor)
    status_entregue = (os_item.status or "").strip().lower() == "entregue"

    if status_entregue and valor_num is not None:
        descricao = f"OS {os_item.codigo} - {os_item.cliente} ({os_item.aparelho})"[:200]
        data_mov = data_ref_str or os_item.data_atualizacao or agora_br().strftime("%d/%m/%Y %H:%M")
        forma_pgto = (os_item.forma_pagamento or "OS Entregue")[:40]
        if mov_existente:
            mov_existente.descricao = descricao
            mov_existente.valor = valor_num
            mov_existente.data_movimento = data_mov
            if os_item.forma_pagamento:
                mov_existente.forma_pagamento = forma_pgto
        else:
            db.session.add(MovimentacaoCaixa(
                empresa_id=os_item.empresa_id,
                tipo="entrada",
                origem="os_entregue",
                os_codigo=os_item.codigo,
                descricao=descricao,
                forma_pagamento=forma_pgto,
                valor=valor_num,
                data_movimento=data_mov
            ))
    elif mov_existente:
        db.session.delete(mov_existente)


def calcular_resumo_caixa(empresa_id):
    movs = MovimentacaoCaixa.query.filter_by(empresa_id=empresa_id).order_by(MovimentacaoCaixa.id.desc()).all()

    entradas = 0.0
    saidas = 0.0
    agora = agora_br().replace(tzinfo=None)

    dias_labels = []
    dias_entradas = {}
    dias_saidas = {}
    for offset in range(6, -1, -1):
        dia = (agora - timedelta(days=offset)).strftime("%d/%m")
        dias_labels.append(dia)
        dias_entradas[dia] = 0.0
        dias_saidas[dia] = 0.0

    meses_chaves = []
    meses_entradas = {}
    meses_saidas = {}
    ano_atual = agora.year
    mes_atual = agora.month
    for offset in range(5, -1, -1):
        total_meses = (ano_atual * 12 + (mes_atual - 1)) - offset
        ano_m, mes_m = divmod(total_meses, 12)
        chave = f"{mes_m + 1:02d}/{ano_m}"
        meses_chaves.append(chave)
        meses_entradas[chave] = 0.0
        meses_saidas[chave] = 0.0

    lista_movs = []
    for m in movs:
        val = float(m.valor or 0.0)
        if m.tipo == "saida":
            saidas += val
        else:
            entradas += val

        dt = parse_data_mov(m.data_movimento)
        if dt:
            dia_key = dt.strftime("%d/%m")
            if dia_key in dias_entradas:
                if m.tipo == "saida":
                    dias_saidas[dia_key] += val
                else:
                    dias_entradas[dia_key] += val

            mes_key = dt.strftime("%m/%Y")
            if mes_key in meses_entradas:
                if m.tipo == "saida":
                    meses_saidas[mes_key] += val
                else:
                    meses_entradas[mes_key] += val

        lista_movs.append({
            "id": m.id,
            "tipo": m.tipo,
            "origem": m.origem,
            "os_codigo": m.os_codigo or "",
            "produto_id": m.produto_id,
            "descricao": m.descricao,
            "forma_pagamento": m.forma_pagamento or "Pix",
            "valor": round(val, 2),
            "valor_formatado": formatar_brl(val),
            "data_movimento": m.data_movimento,
            "editavel": m.origem != "os_entregue"
        })

    saldo = entradas - saidas
    graficos = {
        "semanal": {
            "labels": dias_labels,
            "entradas": [round(dias_entradas[d], 2) for d in dias_labels],
            "saidas": [round(dias_saidas[d], 2) for d in dias_labels],
        },
        "mensal": {
            "labels": meses_chaves,
            "entradas": [round(meses_entradas[c], 2) for c in meses_chaves],
            "saidas": [round(meses_saidas[c], 2) for c in meses_chaves],
        },
    }

    resumo = {
        "entradas": round(entradas, 2),
        "saidas": round(saidas, 2),
        "saldo": round(saldo, 2),
        "entradas_formatado": formatar_brl(entradas),
        "saidas_formatado": formatar_brl(saidas),
        "saldo_formatado": formatar_brl(saldo),
    }

    return lista_movs, resumo, graficos


def calcular_faturamento_filtrado(empresa_id, mes=None, data_inicio=None, data_fim=None, campo_data="atualizacao"):
    ordens_bd = OrdemServico.query.filter_by(empresa_id=empresa_id).order_by(OrdemServico.id.desc()).all()

    filtro_ym = parse_filtro_mes(mes)
    dt_ini = parse_data_br(data_inicio)
    dt_fim = parse_data_br(data_fim)
    data_ini_only = dt_ini.date() if dt_ini else None
    data_fim_only = dt_fim.date() if dt_fim else None

    meses_set = set()
    os_filtradas = []
    faturamento_total = 0.0
    os_abertas = 0
    os_concluidas = 0

    for os_item in ordens_bd:
        dt_ref = (
            parse_data_mov(os_item.data_criacao)
            if campo_data == "criacao"
            else (parse_data_mov(os_item.data_atualizacao) or parse_data_mov(os_item.data_criacao))
        )

        dt_para_mes = parse_data_mov(os_item.data_atualizacao) or parse_data_mov(os_item.data_criacao)
        if dt_para_mes:
            meses_set.add(dt_para_mes.strftime("%Y-%m"))

        if filtro_ym:
            if not dt_ref or (dt_ref.year, dt_ref.month) != filtro_ym:
                continue

        if data_ini_only:
            if not dt_ref or dt_ref.date() < data_ini_only:
                continue

        if data_fim_only:
            if not dt_ref or dt_ref.date() > data_fim_only:
                continue

        if os_item.status in ["Pronto para Retirada", "Entregue"]:
            os_concluidas += 1
        else:
            os_abertas += 1

        valor_num = parse_valor_moeda(os_item.valor)
        if valor_num is not None:
            faturamento_total += valor_num

        os_filtradas.append({
            "codigo": os_item.codigo,
            "cliente": os_item.cliente,
            "aparelho": os_item.aparelho,
            "status": os_item.status,
            "valor": os_item.valor,
            "valor_numerico": valor_num if valor_num is not None else 0.0,
            "data_criacao": os_item.data_criacao or "Não registrada",
            "data_atualizacao": os_item.data_atualizacao or os_item.data_criacao or "Não registrada",
        })

    ticket_medio = (faturamento_total / os_concluidas) if os_concluidas > 0 else 0.0
    meses_ordenados = sorted(meses_set, reverse=True)

    return {
        "faturamento": formatar_brl(faturamento_total),
        "faturamento_numerico": round(faturamento_total, 2),
        "ticket_medio": formatar_brl(ticket_medio),
        "os_abertas": os_abertas,
        "os_concluidas": os_concluidas,
        "total_os": len(os_filtradas),
        "meses_disponiveis": meses_ordenados,
        "ordens_periodo": os_filtradas,
    }


# --- ROTAS PWA (SW NA RAIZ E MANIFEST DINÂMICO POR LOJA) ---

@app.route('/sw.js')
def service_worker_raiz():
    return app.send_static_file('sw.js'), 200, {
        "Content-Type": "application/javascript; charset=utf-8",
        "Service-Worker-Allowed": "/",
        "Cache-Control": "no-cache",
    }


@app.route('/loja/<slug>/manifest.json')
def manifest_loja(slug):
    empresa = buscar_empresa_por_slug(slug)
    if not empresa:
        return jsonify({"error": "Loja não encontrada"}), 404

    nome_loja = (empresa.nome or "Bancada Pró").strip()
    cor_tema = (empresa.cor_primaria or "#ff3b30").strip()

    manifest = {
        "name": nome_loja,
        "short_name": nome_loja[:12],
        "description": f"Painel técnico e ordens de serviço - {nome_loja}",
        "start_url": f"/loja/{empresa.slug}/login",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait-primary",
        "background_color": "#121212",
        "theme_color": cor_tema,
        "icons": [
            {
                "src": "/static/icons/icon-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any"
            },
            {
                "src": "/static/icons/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any"
            },
            {
                "src": "/static/icons/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable"
            }
        ],
    }
    return jsonify(manifest), 200, {
        "Content-Type": "application/manifest+json; charset=utf-8",
        "Cache-Control": "no-cache",
    }


# --- ROTAS PRINCIPAIS & AUTOATENDIMENTO ---

@app.route('/')
def home():
    return render_template('cadastro.html')


@app.route('/cadastro', methods=['GET', 'POST'])
def cadastro_loja():
    if request.method == 'POST':
        dados = request.get_json() or {}
        nome = dados.get('nome')

        slug_raw = dados.get('slug', '')
        slug = re.sub(r'[^a-zA-Z0-9]', '-', slug_raw.lower()).strip('-')

        telefone = dados.get('telefone')
        endereco = dados.get('endereco')
        cor_primaria = dados.get('cor_primaria', '#ff3b30')

        servicos_lista = dados.get('servicos', [])
        servicos_str = ",".join(servicos_lista) if isinstance(servicos_lista, list) else str(servicos_lista)

        senha_tecnico = dados.get('senha_tecnico', '')

        valida, mensagem_erro = validar_senha_forte(senha_tecnico)
        if not valida:
            return jsonify({"sucesso": False, "mensagem": f"Senha fraca: {mensagem_erro}"})

        if not slug:
            return jsonify({"sucesso": False, "mensagem": "O identificador (slug) é inválido!"})

        if Empresa.query.filter_by(slug=slug).first():
            return jsonify(
                {"sucesso": False, "mensagem": "Já existe uma loja com esse identificador (slug). Escolha outro."})

        hoje = agora_br()
        data_criacao_str = hoje.strftime("%d/%m/%Y")
        data_venc_str = (hoje + timedelta(days=7)).strftime("%d/%m/%Y")

        nova_empresa = Empresa(
            nome=nome,
            slug=slug,
            telefone_whatsapp=telefone,
            endereco=endereco,
            cor_primaria=cor_primaria,
            servicos=servicos_str,
            ativo=True,
            data_criacao=data_criacao_str,
            data_vencimento=data_venc_str
        )
        db.session.add(nova_empresa)
        db.session.commit()

        novo_tecnico = Tecnico(
            empresa_id=nova_empresa.id,
            senha=senha_tecnico
        )
        db.session.add(novo_tecnico)
        db.session.commit()

        session['empresa_id'] = nova_empresa.id
        session['loja_slug'] = nova_empresa.slug

        return jsonify({
            "sucesso": True,
            "mensagem": "Cadastro realizado com sucesso! Seus 7 dias de teste grátis já foram ativados.",
            "slug": slug
        })

    return render_template('cadastro.html')


@app.route('/loja')
@app.route('/loja/')
def loja_sem_slug():
    slug = session.get('loja_slug')
    if slug:
        return redirect(url_for('home_loja', slug=slug))
    return redirect(url_for('home'))


@app.route('/loja/<slug>')
def home_loja(slug):
    empresa = buscar_empresa_por_slug(slug)
    if not empresa:
        return render_template('aguardando_ativacao.html', empresa=Empresa(nome="Loja não encontrada", slug=slug)), 404

    session['empresa_id'] = empresa.id
    session['loja_slug'] = empresa.slug

    if not verificar_vencimento_empresa(empresa):
        return render_template('aguardando_ativacao.html', empresa=empresa)

    info_assinatura = obter_status_assinatura(empresa)
    return render_template('index.html', empresa=empresa, assinatura=info_assinatura)


@app.route('/loja/<slug>/login', methods=['GET', 'POST'])
def login_loja(slug):
    empresa = buscar_empresa_por_slug(slug)
    if not empresa:
        return redirect(url_for('login'))
    session['empresa_id'] = empresa.id
    session['loja_slug'] = empresa.slug
    return redirect(url_for('login', loja=empresa.slug))


@app.route('/login', methods=['GET', 'POST'])
def login():
    erro = None
    loja_param = (request.args.get('loja') or request.form.get('loja') or '').strip().lower()
    empresa = resolver_empresa_sessao(slug_explicito=loja_param or None)

    if empresa and not verificar_vencimento_empresa(empresa):
        return render_template('aguardando_ativacao.html', empresa=empresa)

    if request.method == 'POST':
        senha_digitada = request.form.get('senha')
        empresa_id_alvo = empresa.id if empresa else session.get('empresa_id', 1)
        tecnico = Tecnico.query.filter_by(empresa_id=empresa_id_alvo, senha=senha_digitada).first()

        if tecnico:
            empresa_tec = Empresa.query.get(tecnico.empresa_id)
            if not empresa_tec or not verificar_vencimento_empresa(empresa_tec):
                erro = "O período de teste ou plano mensal desta loja expirou. Entre em contato com o suporte."
            else:
                session['tecnico_logado'] = True
                session['empresa_id'] = empresa_tec.id
                session['loja_slug'] = empresa_tec.slug
                return redirect(url_for('admin_loja', slug=empresa_tec.slug))
        else:
            erro = "Senha incorreta para esta loja! Tente novamente."

    info_assinatura = obter_status_assinatura(empresa) if empresa else None
    return render_template(
        'login.html',
        erro=erro,
        empresa=empresa,
        loja_slug=(empresa.slug if empresa else None),
        assinatura=info_assinatura
    )


@app.route('/logout')
def logout():
    loja_slug = session.get('loja_slug')
    session.pop('tecnico_logado', None)
    if loja_slug:
        return redirect(url_for('login', loja=loja_slug))
    return redirect(url_for('login'))


@app.route('/loja/<slug>/admin')
def admin_loja(slug):
    empresa = buscar_empresa_por_slug(slug)
    if not empresa:
        return redirect(url_for('login'))

    if session.get('tecnico_logado') and session.get('empresa_id') != empresa.id:
        session.pop('tecnico_logado', None)

    session['empresa_id'] = empresa.id
    session['loja_slug'] = empresa.slug
    return redirect(url_for('admin'))


@app.route('/admin')
def admin():
    empresa = resolver_empresa_sessao()
    if not session.get('tecnico_logado'):
        return redirect(url_login_loja(empresa=empresa))

    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    if not verificar_vencimento_empresa(empresa):
        return render_template('aguardando_ativacao.html', empresa=empresa)

    info_assinatura = obter_status_assinatura(empresa)
    ordens_bd = OrdemServico.query.filter_by(empresa_id=empresa_id).order_by(OrdemServico.id.desc()).all()

    faturamento_total = 0.0
    os_abertas = 0
    os_concluidas = 0
    meses_set = set()

    ordens_dict = {}
    for os_item in ordens_bd:
        if os_item.status in ["Pronto para Retirada", "Entregue"]:
            os_concluidas += 1
        else:
            os_abertas += 1

        valor_num = parse_valor_moeda(os_item.valor)
        if valor_num is not None:
            faturamento_total += valor_num

        dt_ref = parse_data_mov(os_item.data_atualizacao) or parse_data_mov(os_item.data_criacao)
        if dt_ref:
            meses_set.add(dt_ref.strftime("%Y-%m"))

        if os_item.avarias:
            avarias_lista = [a.strip() for a in os_item.avarias.split(",") if a.strip()] if isinstance(
                os_item.avarias, str) else os_item.avarias
        else:
            avarias_lista = []

        ordens_dict[os_item.codigo] = {
            "cliente": os_item.cliente,
            "documento": os_item.documento or "",
            "telefone": os_item.telefone,
            "endereco": os_item.endereco,
            "aparelho": os_item.aparelho,
            "defeito": os_item.defeito,
            "relatorio": os_item.relatorio or "",
            "avarias": avarias_lista,
            "status": os_item.status,
            "valor": os_item.valor,
            "custo_peca": round(float(os_item.custo_peca or 0.0), 2),
            "forma_pagamento": os_item.forma_pagamento or "",
            "garantia": os_item.garantia or "90 Dias",
            "termos": os_item.termos or "",
            "data_criacao": os_item.data_criacao or "Não registrada",
            "data_atualizacao": os_item.data_atualizacao or os_item.data_criacao or "Não registrada"
        }

    ticket_medio = (faturamento_total / os_concluidas) if os_concluidas > 0 else 0.0

    metricas = {
        "faturamento": formatar_brl(faturamento_total),
        "ticket_medio": formatar_brl(ticket_medio),
        "os_abertas": os_abertas,
        "os_concluidas": os_concluidas,
        "total_os": len(ordens_bd),
        "meses_disponiveis": sorted(meses_set, reverse=True),
    }

    movs_caixa, resumo_caixa, graficos_caixa = calcular_resumo_caixa(empresa_id)
    fornecedores_bd = Fornecedor.query.filter_by(empresa_id=empresa_id).order_by(Fornecedor.nome.asc()).all()
    produtos_bd = Produto.query.filter_by(empresa_id=empresa_id).order_by(Produto.nome.asc()).all()

    return render_template(
        'admin.html',
        ordens=ordens_dict,
        empresa=empresa,
        assinatura=info_assinatura,
        metricas=metricas,
        movimentacoes_caixa=movs_caixa,
        resumo_caixa=resumo_caixa,
        graficos_caixa=graficos_caixa,
        fornecedores=fornecedores_bd,
        produtos=produtos_bd
    )


@app.route('/api/faturamento', methods=['GET'])
def api_faturamento():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403

    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    mes = request.args.get('mes')
    data_inicio = request.args.get('data_inicio')
    data_fim = request.args.get('data_fim')
    campo_data = request.args.get('campo_data', 'atualizacao')

    resultado = calcular_faturamento_filtrado(
        empresa_id=empresa_id,
        mes=mes,
        data_inicio=data_inicio,
        data_fim=data_fim,
        campo_data=campo_data
    )
    return jsonify({"sucesso": True, **resultado})


@app.route('/admin/imprimir/<codigo_os>')
def imprimir_os(codigo_os):
    empresa = resolver_empresa_sessao()
    if not session.get('tecnico_logado'):
        return redirect(url_login_loja(empresa=empresa))

    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    os_item = OrdemServico.query.filter_by(empresa_id=empresa_id, codigo=codigo_os).first_or_404()

    return render_template('imprimir_os.html', empresa=empresa, os=os_item)


@app.route('/recibo-os/<codigo_os>')
def recibo_os(codigo_os):
    empresa = resolver_empresa_sessao()
    if not session.get('tecnico_logado'):
        return redirect(url_login_loja(empresa=empresa))

    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    if not empresa or not verificar_vencimento_empresa(empresa):
        return render_template('aguardando_ativacao.html', empresa=empresa)

    os_item = OrdemServico.query.filter_by(empresa_id=empresa_id, codigo=codigo_os).first_or_404()

    os_dados = {
        "codigo": os_item.codigo,
        "cliente": os_item.cliente,
        "documento": os_item.documento or "",
        "telefone": os_item.telefone,
        "endereco": os_item.endereco,
        "aparelho": os_item.aparelho,
        "defeito": os_item.defeito,
        "relatorio": os_item.relatorio or "",
        "status": os_item.status,
        "valor": os_item.valor,
        "forma_pagamento": os_item.forma_pagamento or "",
        "garantia": os_item.garantia or "90 Dias",
        "termos": os_item.termos or "",
        "data_criacao": os_item.data_criacao or "",
        "data_atualizacao": os_item.data_atualizacao or "",
    }

    template_nome = (
        'recibo.html'
        if os.path.exists(os.path.join(app.root_path, 'templates', 'recibo.html'))
        else 'recibo_os.html'
    )
    return render_template(template_nome, empresa=empresa, codigo_os=os_item.codigo, os=os_dados)


@app.route('/api/buscar-cliente', methods=['POST'])
def buscar_cliente():
    if not session.get('tecnico_logado'):
        return jsonify({"encontrado": False}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}
    telefone = apenas_numeros(dados.get('telefone', ''))
    if len(telefone) < 4:
        return jsonify({"encontrado": False})

    clientes = Cliente.query.filter_by(empresa_id=empresa_id).all()
    for c in clientes:
        if apenas_numeros(c.telefone) == telefone or telefone in apenas_numeros(c.telefone):
            return jsonify({
                "encontrado": True,
                "nome": c.nome,
                "telefone": c.telefone,
                "endereco": c.endereco or "",
                "documento": c.documento or ""
            })
    return jsonify({"encontrado": False})


def salvar_ou_atualizar_cliente(empresa_id, nome, telefone, endereco, documento=""):
    cli = Cliente.query.filter_by(empresa_id=empresa_id, telefone=telefone).first()
    doc_limpo = (documento or "").strip()[:30]
    if not cli:
        novo = Cliente(
            empresa_id=empresa_id,
            nome=nome,
            telefone=telefone,
            endereco=endereco,
            documento=doc_limpo or None
        )
        db.session.add(novo)
    else:
        cli.nome = nome
        cli.endereco = endereco or cli.endereco
        if doc_limpo:
            cli.documento = doc_limpo
    db.session.commit()


@app.route('/api/criar-os', methods=['POST'])
def criar_os():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Acesso não autorizado."}), 403

    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}

    nome_cliente = dados.get('cliente')
    tel_cliente = dados.get('telefone')
    aparelho = dados.get('aparelho')
    defeito = dados.get('defeito')

    if not nome_cliente or not tel_cliente or not aparelho or not defeito:
        return jsonify({"sucesso": False, "mensagem": "Preencha todos os campos obrigatórios."}), 400

    total_os_empresa = OrdemServico.query.filter_by(empresa_id=empresa_id).count()
    proximo_num = 1025 + total_os_empresa + 1
    codigo_os = f"OS-{empresa_id}-{proximo_num}"

    while OrdemServico.query.filter_by(codigo=codigo_os).first():
        proximo_num += 1
        codigo_os = f"OS-{empresa_id}-{proximo_num}"

    avarias_lista = dados.get('avarias', [])
    avarias_str = ", ".join(avarias_lista) if isinstance(avarias_lista, list) else str(avarias_lista)
    end_cliente = dados.get('endereco', '')
    doc_cliente = (dados.get('documento') or dados.get('cpf_cnpj') or '').strip()[:30]
    forma_pgto = (dados.get('forma_pagamento') or '').strip()[:40]
    custo_peca_num = parse_valor_moeda(dados.get('custo_peca'))
    if custo_peca_num is None:
        custo_peca_num = 0.0

    agora_str = agora_br().strftime("%d/%m/%Y %H:%M")
    default_termos = "Nossa loja oferece 90 dias de garantia sobre os serviços realizados e as peças substituídas, conforme a legislação vigente."

    try:
        nova_os = OrdemServico(
            empresa_id=empresa_id,
            codigo=codigo_os,
            cliente=nome_cliente,
            documento=doc_cliente or None,
            telefone=tel_cliente,
            endereco=end_cliente,
            aparelho=aparelho,
            defeito=defeito,
            relatorio=dados.get('relatorio', ''),
            avarias=avarias_str,
            status=dados.get('status', 'Em Análise Técnica'),
            valor=dados.get('valor', 'A definir'),
            custo_peca=custo_peca_num,
            forma_pagamento=forma_pgto or None,
            garantia=dados.get('garantia', '90 Dias'),
            termos=dados.get('termos', default_termos),
            data_criacao=agora_str,
            data_atualizacao=agora_str
        )
        db.session.add(nova_os)
        db.session.flush()
        sincronizar_os_no_caixa(nova_os, data_ref_str=agora_str)
        db.session.commit()
        salvar_ou_atualizar_cliente(empresa_id, nome_cliente, tel_cliente, end_cliente, doc_cliente)

        return jsonify({"sucesso": True, "mensagem": "Ordem de Serviço salva com sucesso!", "codigo_os": codigo_os})
    except Exception as e:
        db.session.rollback()
        return jsonify({"sucesso": False, "mensagem": f"Erro: {str(e)}"}), 500


@app.route('/api/consultar-os', methods=['POST'])
def consultar_os():
    dados = request.get_json() or {}
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    numero_os = str(dados.get('numero_os') or dados.get('codigo_os') or '').strip().upper()
    digitos_telefone = apenas_numeros(dados.get('digitos_telefone') or dados.get('telefone') or '')

    if not numero_os:
        return jsonify({"sucesso": False, "mensagem": "Informe o número da OS."})

    os_item = OrdemServico.query.filter(
        OrdemServico.empresa_id == empresa_id,
        (OrdemServico.codigo == numero_os) | (OrdemServico.codigo.ilike(f"%{numero_os}"))
    ).first()

    if not os_item:
        return jsonify({"sucesso": False, "mensagem": "Ordem de Serviço não encontrada."})

    telefone_cadastrado_limpo = apenas_numeros(os_item.telefone)
    ultimos_4_cadastrados = telefone_cadastrado_limpo[-4:] if len(telefone_cadastrado_limpo) >= 4 else ""

    if ultimos_4_cadastrados and digitos_telefone[-4:] == ultimos_4_cadastrados:
        return jsonify({
            "sucesso": True, "codigo": os_item.codigo, "cliente": os_item.cliente,
            "aparelho": os_item.aparelho, "defeito": os_item.defeito, "status": os_item.status,
            "valor": os_item.valor, "relatorio": os_item.relatorio or "Em avaliação",
            "garantia": os_item.garantia, "termos": os_item.termos,
            "data_criacao": os_item.data_criacao or "Não registrada",
            "data_atualizacao": os_item.data_atualizacao or os_item.data_criacao or "Não registrada"
        })
    else:
        return jsonify({"sucesso": False, "mensagem": "Os 4 últimos dígitos do telefone não conferem."})


@app.route('/api/editar-os', methods=['POST'])
def editar_os():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}
    os_item = OrdemServico.query.filter_by(codigo=dados.get('codigo_os'), empresa_id=empresa_id).first()
    if not os_item:
        return jsonify({"sucesso": False, "mensagem": "OS não encontrada."}), 404

    avarias_lista = dados.get('avarias', [])
    os_item.cliente = dados.get('cliente', os_item.cliente)
    if 'documento' in dados or 'cpf_cnpj' in dados:
        os_item.documento = (dados.get('documento') or dados.get('cpf_cnpj') or '').strip()[:30] or None
    os_item.telefone = dados.get('telefone', os_item.telefone)
    os_item.endereco = dados.get('endereco', os_item.endereco)
    os_item.aparelho = dados.get('aparelho', os_item.aparelho)
    os_item.defeito = dados.get('defeito', os_item.defeito)
    os_item.relatorio = dados.get('relatorio', os_item.relatorio)
    os_item.avarias = ", ".join(avarias_lista) if isinstance(avarias_lista, list) else str(avarias_lista)

    agora_str = agora_br().strftime("%d/%m/%Y %H:%M")
    os_item.data_atualizacao = agora_str
    os_item.status = dados.get('status', os_item.status)
    os_item.valor = dados.get('valor', os_item.valor)
    if 'custo_peca' in dados:
        custo_peca_num = parse_valor_moeda(dados.get('custo_peca'))
        os_item.custo_peca = custo_peca_num if custo_peca_num is not None else 0.0
    if 'forma_pagamento' in dados:
        os_item.forma_pagamento = (dados.get('forma_pagamento') or '').strip()[:40] or None
    os_item.garantia = dados.get('garantia', os_item.garantia)
    os_item.termos = dados.get('termos', os_item.termos)

    sincronizar_os_no_caixa(os_item, data_ref_str=agora_str)
    db.session.commit()

    salvar_ou_atualizar_cliente(empresa_id, os_item.cliente, os_item.telefone, os_item.endereco, os_item.documento or "")
    return jsonify({"sucesso": True, "mensagem": "Ordem atualizada com sucesso!"})


@app.route('/api/excluir-os', methods=['POST'])
def excluir_os():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}
    os_item = OrdemServico.query.filter_by(codigo=dados.get('codigo_os'), empresa_id=empresa_id).first()
    if not os_item:
        return jsonify({"sucesso": False, "mensagem": "OS não encontrada."}), 404
    MovimentacaoCaixa.query.filter_by(
        empresa_id=empresa_id, os_codigo=os_item.codigo, origem="os_entregue"
    ).delete()
    db.session.delete(os_item)
    db.session.commit()
    return jsonify({"sucesso": True, "mensagem": "OS excluída com sucesso!"})


@app.route('/api/mudar-senha', methods=['POST'])
def mudar_senha():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403

    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}
    senha_atual = dados.get('senha_atual')
    nova_senha = dados.get('nova_senha')

    if not senha_atual or not nova_senha:
        return jsonify({"sucesso": False, "mensagem": "Preencha todos os campos."})

    valida, mensagem_erro = validar_senha_forte(nova_senha)
    if not valida:
        return jsonify({"sucesso": False, "mensagem": f"Senha inválida: {mensagem_erro}"})

    tecnico = Tecnico.query.filter_by(empresa_id=empresa_id, senha=senha_atual).first()
    if tecnico:
        tecnico.senha = nova_senha
        db.session.commit()
        return jsonify({"sucesso": True, "mensagem": "Senha alterada com sucesso!"})
    return jsonify({"sucesso": False, "mensagem": "A senha atual está incorreta."})


# --- CAIXA DE VENDAS & GRÁFICOS ---

@app.route('/api/caixa', methods=['GET'])
def api_caixa_listar():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    movs, resumo, graficos = calcular_resumo_caixa(empresa_id)
    return jsonify({
        "sucesso": True,
        "movimentacoes": movs,
        "resumo": resumo,
        "graficos": graficos
    })


@app.route('/api/caixa/registrar', methods=['POST'])
def api_caixa_registrar():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}

    tipo = (dados.get('tipo') or 'entrada').strip().lower()
    if tipo not in ('entrada', 'saida'):
        return jsonify({"sucesso": False, "mensagem": "Tipo de movimentação inválido."}), 400

    descricao = (dados.get('descricao') or '').strip()
    forma_pagamento = (dados.get('forma_pagamento') or 'Pix').strip()
    quantidade = int(dados.get('quantidade') or 1)
    if quantidade < 1:
        return jsonify({"sucesso": False, "mensagem": "Quantidade inválida."}), 400

    produto = None
    produto_id = dados.get('produto_id')
    if produto_id:
        produto = Produto.query.filter_by(id=int(produto_id), empresa_id=empresa_id).first()
        if not produto:
            return jsonify({"sucesso": False, "mensagem": "Produto não encontrado."}), 404
        if tipo == 'entrada':
            if produto.estoque < quantidade:
                return jsonify({"sucesso": False, "mensagem": "Estoque insuficiente para esta venda."}), 400
            produto.estoque -= quantidade
            if not descricao:
                descricao = f"Venda: {produto.nome} (x{quantidade})"
        else:
            produto.estoque += quantidade
            if not descricao:
                descricao = f"Reposição: {produto.nome} (x{quantidade})"

    valor_num = parse_valor_moeda(dados.get('valor'))
    if valor_num is None and produto is not None:
        base_preco = produto.preco_venda if tipo == 'entrada' else produto.preco_custo
        valor_num = round(float(base_preco or 0.0) * quantidade, 2)

    if valor_num is None or valor_num <= 0:
        return jsonify({"sucesso": False, "mensagem": "Informe um valor válido maior que zero."}), 400

    if not descricao:
        return jsonify({"sucesso": False, "mensagem": "Informe a descrição da movimentação."}), 400

    origem = "despesa" if tipo == "saida" else "venda_manual"
    agora_str = agora_br().strftime("%d/%m/%Y %H:%M")

    try:
        mov = MovimentacaoCaixa(
            empresa_id=empresa_id,
            tipo=tipo,
            origem=origem,
            produto_id=produto.id if produto else None,
            descricao=descricao[:200],
            forma_pagamento=forma_pagamento[:40],
            valor=valor_num,
            data_movimento=agora_str
        )
        db.session.add(mov)
        db.session.commit()
        return jsonify({"sucesso": True, "mensagem": "Movimentação registrada no caixa!", "id": mov.id})
    except Exception as e:
        db.session.rollback()
        return jsonify({"sucesso": False, "mensagem": f"Erro ao registrar: {str(e)}"}), 500


@app.route('/api/caixa/editar', methods=['POST'])
def api_caixa_editar():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}
    mov_id = dados.get('id')
    if not mov_id:
        return jsonify({"sucesso": False, "mensagem": "ID não informado."}), 400

    mov = MovimentacaoCaixa.query.filter_by(id=int(mov_id), empresa_id=empresa_id).first()
    if not mov:
        return jsonify({"sucesso": False, "mensagem": "Movimentação não encontrada."}), 404

    if mov.origem == "os_entregue":
        return jsonify({
            "sucesso": False,
            "mensagem": "Lançamentos automáticos de OS devem ser editados na própria Ordem de Serviço."
        }), 400

    tipo = (dados.get('tipo') or mov.tipo).strip().lower()
    if tipo not in ('entrada', 'saida'):
        return jsonify({"sucesso": False, "mensagem": "Tipo inválido."}), 400

    valor_num = parse_valor_moeda(dados.get('valor'))
    if valor_num is None or valor_num <= 0:
        return jsonify({"sucesso": False, "mensagem": "Valor inválido."}), 400

    descricao = (dados.get('descricao') or mov.descricao).strip()
    if not descricao:
        return jsonify({"sucesso": False, "mensagem": "Descrição obrigatória."}), 400

    mov.tipo = tipo
    mov.origem = "despesa" if tipo == "saida" else "venda_manual"
    mov.descricao = descricao[:200]
    mov.forma_pagamento = (dados.get('forma_pagamento') or mov.forma_pagamento or "Pix").strip()[:40]
    mov.valor = valor_num
    db.session.commit()
    return jsonify({"sucesso": True, "mensagem": "Movimentação atualizada com sucesso!"})


@app.route('/api/caixa/excluir', methods=['POST'])
def api_caixa_excluir():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}
    mov_id = dados.get('id')
    if not mov_id:
        return jsonify({"sucesso": False, "mensagem": "ID não informado."}), 400

    mov = MovimentacaoCaixa.query.filter_by(id=int(mov_id), empresa_id=empresa_id).first()
    if not mov:
        return jsonify({"sucesso": False, "mensagem": "Movimentação não encontrada."}), 404

    if mov.origem == "os_entregue" and not dados.get('confirmar_os'):
        return jsonify({
            "sucesso": False,
            "mensagem": "Este lançamento veio de uma OS entregue. Confirme para remover apenas do caixa."
        }), 400

    db.session.delete(mov)
    db.session.commit()
    return jsonify({"sucesso": True, "mensagem": "Movimentação removida do caixa!"})


# --- FORNECEDORES ---

@app.route('/api/fornecedores', methods=['GET'])
def api_fornecedores_listar():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    itens = Fornecedor.query.filter_by(empresa_id=empresa_id).order_by(Fornecedor.nome.asc()).all()
    return jsonify({
        "sucesso": True,
        "fornecedores": [{
            "id": f.id,
            "nome": f.nome,
            "contato": f.contato or "",
            "telefone": f.telefone or "",
            "documento": f.documento or "",
            "categoria": f.categoria or "",
            "observacoes": f.observacoes or "",
            "data_cadastro": f.data_cadastro or ""
        } for f in itens]
    })


@app.route('/api/fornecedores/salvar', methods=['POST'])
def api_fornecedores_salvar():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}
    nome = (dados.get('nome') or '').strip()
    if not nome:
        return jsonify({"sucesso": False, "mensagem": "Informe o nome do fornecedor."}), 400

    forn_id = dados.get('id')
    if forn_id:
        forn = Fornecedor.query.filter_by(id=int(forn_id), empresa_id=empresa_id).first()
        if not forn:
            return jsonify({"sucesso": False, "mensagem": "Fornecedor não encontrado."}), 404
    else:
        forn = Fornecedor(empresa_id=empresa_id, data_cadastro=agora_br().strftime("%d/%m/%Y %H:%M"))
        db.session.add(forn)

    forn.nome = nome[:120]
    forn.contato = (dados.get('contato') or '').strip()[:100]
    forn.telefone = (dados.get('telefone') or '').strip()[:30]
    forn.documento = (dados.get('documento') or '').strip()[:30]
    forn.categoria = (dados.get('categoria') or '').strip()[:80]
    forn.observacoes = (dados.get('observacoes') or '').strip()
    db.session.commit()
    return jsonify({"sucesso": True, "mensagem": "Fornecedor salvo com sucesso!", "id": forn.id})


@app.route('/api/fornecedores/excluir', methods=['POST'])
def api_fornecedores_excluir():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    forn_id = (request.get_json() or {}).get('id')
    forn = Fornecedor.query.filter_by(id=int(forn_id), empresa_id=empresa_id).first() if forn_id else None
    if not forn:
        return jsonify({"sucesso": False, "mensagem": "Fornecedor não encontrado."}), 404
    Produto.query.filter_by(empresa_id=empresa_id, fornecedor_id=forn.id).update({"fornecedor_id": None})
    db.session.delete(forn)
    db.session.commit()
    return jsonify({"sucesso": True, "mensagem": "Fornecedor excluído com sucesso!"})


# --- PRODUTOS ---

@app.route('/api/produtos', methods=['GET'])
def api_produtos_listar():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    itens = Produto.query.filter_by(empresa_id=empresa_id).order_by(Produto.nome.asc()).all()
    fornecedores_map = {
        f.id: f.nome for f in Fornecedor.query.filter_by(empresa_id=empresa_id).all()
    }
    return jsonify({
        "sucesso": True,
        "produtos": [{
            "id": p.id,
            "fornecedor_id": p.fornecedor_id,
            "fornecedor_nome": fornecedores_map.get(p.fornecedor_id, ""),
            "nome": p.nome,
            "sku": p.sku or "",
            "categoria": p.categoria or "",
            "preco_custo": round(float(p.preco_custo or 0.0), 2),
            "preco_venda": round(float(p.preco_venda or 0.0), 2),
            "estoque": int(p.estoque or 0),
            "data_cadastro": p.data_cadastro or ""
        } for p in itens]
    })


@app.route('/api/produtos/salvar', methods=['POST'])
def api_produtos_salvar():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    dados = request.get_json() or {}
    nome = (dados.get('nome') or '').strip()
    if not nome:
        return jsonify({"sucesso": False, "mensagem": "Informe o nome do produto."}), 400

    fornecedor_id = dados.get('fornecedor_id')
    if fornecedor_id:
        forn = Fornecedor.query.filter_by(id=int(fornecedor_id), empresa_id=empresa_id).first()
        if not forn:
            return jsonify({"sucesso": False, "mensagem": "Fornecedor inválido para esta loja."}), 400
        fornecedor_id_validado = forn.id
    else:
        fornecedor_id_validado = None

    custo = parse_valor_moeda(dados.get('preco_custo'))
    venda = parse_valor_moeda(dados.get('preco_venda'))
    estoque = int(dados.get('estoque') or 0)
    if estoque < 0:
        return jsonify({"sucesso": False, "mensagem": "Estoque não pode ser negativo."}), 400

    prod_id = dados.get('id')
    if prod_id:
        prod = Produto.query.filter_by(id=int(prod_id), empresa_id=empresa_id).first()
        if not prod:
            return jsonify({"sucesso": False, "mensagem": "Produto não encontrado."}), 404
    else:
        prod = Produto(empresa_id=empresa_id, data_cadastro=agora_br().strftime("%d/%m/%Y %H:%M"))
        db.session.add(prod)

    prod.nome = nome[:120]
    prod.fornecedor_id = fornecedor_id_validado
    prod.sku = (dados.get('sku') or '').strip()[:50]
    prod.categoria = (dados.get('categoria') or '').strip()[:80]
    prod.preco_custo = custo if custo is not None else 0.0
    prod.preco_venda = venda if venda is not None else 0.0
    prod.estoque = estoque
    db.session.commit()
    return jsonify({"sucesso": True, "mensagem": "Produto salvo com sucesso!", "id": prod.id})


@app.route('/api/produtos/excluir', methods=['POST'])
def api_produtos_excluir():
    if not session.get('tecnico_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado."}), 403
    empresa = resolver_empresa_sessao()
    empresa_id = empresa.id if empresa else session.get('empresa_id', 1)
    prod_id = (request.get_json() or {}).get('id')
    prod = Produto.query.filter_by(id=int(prod_id), empresa_id=empresa_id).first() if prod_id else None
    if not prod:
        return jsonify({"sucesso": False, "mensagem": "Produto não encontrado."}), 404
    db.session.delete(prod)
    db.session.commit()
    return jsonify({"sucesso": True, "mensagem": "Produto excluído com sucesso!"})


# --- SUPER ADMIN ---

@app.route('/super-admin', methods=['GET', 'POST'])
def super_admin():
    SUPER_SENHA_MESTRE = os.environ.get("SUPER_ADMIN_SENHA", "Pro@2026Master!")
    if request.method == 'POST':
        if request.form.get('senha_mestre') == SUPER_SENHA_MESTRE:
            session['super_logado'] = True
            return redirect(url_for('super_painel'))
        else:
            return render_template('super_login.html', erro="Senha Mestre incorreta!")
    return render_template('super_login.html')


@app.route('/super/painel')
def super_painel():
    if not session.get('super_logado'):
        return redirect(url_for('super_admin'))

    empresas_bd = Empresa.query.order_by(Empresa.id.asc()).all()
    lista_empresas = []

    for emp in empresas_bd:
        total_os = OrdemServico.query.filter_by(empresa_id=emp.id).count()
        info = obter_status_assinatura(emp, persistir=True)
        lista_empresas.append({
            "id": emp.id,
            "nome": emp.nome,
            "slug": emp.slug,
            "telefone_whatsapp": emp.telefone_whatsapp,
            "endereco": emp.endereco,
            "cor_primaria": emp.cor_primaria,
            "servicos": emp.servicos,
            "ativo": emp.ativo,
            "ativo_valido": info["ativo_valido"],
            "em_teste": info["em_teste"],
            "vencido": info["vencido"],
            "dias_restantes": info["dias_restantes"],
            "status_label": info["status_label"],
            "tipo_plano": info["tipo_plano"],
            "data_criacao": emp.data_criacao or "Não registrada",
            "data_vencimento": emp.data_vencimento or "Não definida",
            "total_os": total_os
        })

    return render_template('super_painel.html', empresas=lista_empresas)


@app.route('/super/criar-loja', methods=['POST'])
def super_criar_loja():
    if not session.get('super_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado"}), 403
    dados = request.get_json() or {}
    slug = re.sub(r'[^a-zA-Z0-9]', '-', dados.get('slug', '').lower()).strip('-')

    senha_tec = dados.get('senha_tecnico', '')
    valida, msg = validar_senha_forte(senha_tec)
    if not valida:
        return jsonify({"sucesso": False, "mensagem": f"Senha fraca: {msg}"})

    if Empresa.query.filter_by(slug=slug).first():
        return jsonify({"sucesso": False, "mensagem": "Já existe uma loja com este slug."})

    servicos_lista = dados.get('servicos', [])
    servicos_str = ",".join(servicos_lista) if isinstance(servicos_lista, list) else str(servicos_lista)

    hoje = agora_br()
    data_criacao_str = hoje.strftime("%d/%m/%Y")
    data_venc_str = dados.get('data_vencimento') or (hoje + timedelta(days=30)).strftime("%d/%m/%Y")

    nova = Empresa(
        nome=dados.get('nome'),
        slug=slug,
        telefone_whatsapp=dados.get('telefone'),
        endereco=dados.get('endereco'),
        cor_primaria=dados.get('cor_primaria', '#ff3b30'),
        servicos=servicos_str,
        ativo=True,
        data_criacao=data_criacao_str,
        data_vencimento=data_venc_str
    )
    db.session.add(nova)
    db.session.commit()

    db.session.add(Tecnico(empresa_id=nova.id, senha=senha_tec))
    db.session.commit()

    return jsonify({"sucesso": True, "mensagem": "Loja criada e ativada com sucesso!"})


@app.route('/super/editar-loja', methods=['POST'])
def super_editar_loja():
    if not session.get('super_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado"}), 403
    dados = request.get_json() or {}
    empresa = Empresa.query.get(dados.get('id'))
    if not empresa:
        return jsonify({"sucesso": False, "mensagem": "Loja não encontrada."}), 404

    nova_senha = dados.get('senha_tecnico')
    if nova_senha:
        valida, msg = validar_senha_forte(nova_senha)
        if not valida:
            return jsonify({"sucesso": False, "mensagem": f"Senha fraca: {msg}"})

        tec = Tecnico.query.filter_by(empresa_id=empresa.id).first()
        if tec:
            tec.senha = nova_senha
            db.session.commit()

    servicos_lista = dados.get('servicos', [])
    empresa.nome = dados.get('nome', empresa.nome)
    empresa.telefone_whatsapp = dados.get('telefone', empresa.telefone_whatsapp)
    empresa.endereco = dados.get('endereco', empresa.endereco)
    empresa.cor_primaria = dados.get('cor_primaria', empresa.cor_primaria)
    empresa.servicos = ",".join(servicos_lista) if isinstance(servicos_lista, list) else str(servicos_lista)

    if dados.get('data_vencimento'):
        venc_dt = parse_data_br(dados.get('data_vencimento'))
        if not venc_dt:
            return jsonify({"sucesso": False, "mensagem": "Data de vencimento inválida. Use DD/MM/AAAA."}), 400
        empresa.data_vencimento = venc_dt.strftime("%d/%m/%Y")
        if venc_dt.date() >= agora_br().date():
            empresa.ativo = True

    db.session.commit()
    return jsonify({"sucesso": True, "mensagem": "Loja atualizada com sucesso!"})


@app.route('/super/renovar-loja', methods=['POST'])
def super_renovar_loja():
    """Ativa a loja e renova/soma +30 dias de ciclo mensal."""
    if not session.get('super_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado"}), 403

    dados = request.get_json() or {}
    loja_id = dados.get('id')
    if not loja_id:
        return jsonify({"sucesso": False, "mensagem": "ID não fornecido."}), 400

    empresa = Empresa.query.get(int(loja_id))
    if not empresa:
        return jsonify({"sucesso": False, "mensagem": "Loja não encontrada."}), 404

    novo_venc = calcular_novo_vencimento_30_dias(empresa)
    empresa.data_vencimento = novo_venc
    empresa.ativo = True
    if not empresa.data_criacao:
        empresa.data_criacao = agora_br().strftime("%d/%m/%Y")
    db.session.commit()

    return jsonify({
        "sucesso": True,
        "mensagem": f"Loja '{empresa.nome}' ativada/renovada por +30 dias! Novo vencimento: {novo_venc}",
        "data_vencimento": novo_venc
    })


@app.route('/super/ativar-loja', methods=['POST'])
def super_ativar_loja():
    if not session.get('super_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado"}), 403

    dados = request.get_json() or {}
    loja_id = dados.get('id')

    if not loja_id:
        return jsonify({"sucesso": False, "mensagem": "ID não fornecido."}), 400

    empresa = Empresa.query.get(int(loja_id))
    if empresa:
        if not empresa.ativo:
            empresa.ativo = True
            venc_dt = parse_data_br(empresa.data_vencimento)
            if venc_dt is None or venc_dt.date() < agora_br().date():
                empresa.data_vencimento = calcular_novo_vencimento_30_dias(empresa)
            status_txt = f"ativada (vencimento: {empresa.data_vencimento})"
        else:
            empresa.ativo = False
            status_txt = "suspensa"
        db.session.commit()
        return jsonify({"sucesso": True, "mensagem": f"Loja '{empresa.nome}' foi {status_txt}!"})

    return jsonify({"sucesso": False, "mensagem": "Loja não encontrada."}), 404


@app.route('/super/excluir-loja', methods=['POST'])
def super_excluir_loja():
    if not session.get('super_logado'):
        return jsonify({"sucesso": False, "mensagem": "Não autorizado"}), 403
    loja_id = (request.get_json() or {}).get('id')
    if loja_id == 1:
        return jsonify({"sucesso": False, "mensagem": "Não é permitido excluir a matriz."}), 400
    empresa = Empresa.query.get(loja_id)
    if empresa:
        Tecnico.query.filter_by(empresa_id=loja_id).delete()
        OrdemServico.query.filter_by(empresa_id=loja_id).delete()
        Cliente.query.filter_by(empresa_id=loja_id).delete()
        Fornecedor.query.filter_by(empresa_id=loja_id).delete()
        Produto.query.filter_by(empresa_id=loja_id).delete()
        MovimentacaoCaixa.query.filter_by(empresa_id=loja_id).delete()
        db.session.delete(empresa)
        db.session.commit()
        return jsonify({"sucesso": True, "mensagem": "Loja excluída com sucesso!"})
    return jsonify({"sucesso": False, "mensagem": "Loja não encontrada."}), 404


@app.route('/super/logout')
def super_logout():
    session.pop('super_logado', None)
    return redirect(url_for('super_admin'))


if __name__ == '__main__':
    app.run(debug=True)