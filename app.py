import sys
import os
from pathlib import Path

# Adicionar o diretório atual ao path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timezone,timedelta  
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import pdfkit
import json
import hashlib
from io import BytesIO

# ============================================
# CONFIGURAÇÃO DA APLICAÇÃO
# ============================================

app = Flask(__name__)
app.secret_key = 'sua_chave_secreta_aqui_mude_para_producao'

# Configuração do banco de dados
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///estoque.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ============================================
# MODELOS DE DADOS
# ============================================

class Usuario(db.Model):
    __tablename__ = 'usuarios'
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    senha = db.Column(db.String(200), nullable=False)
    tipo = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime, nullable=True)
    ativo = db.Column(db.Boolean, default=True)
    
    def __repr__(self):
        return f'<Usuario {self.nome}>'

class Fornecedor(db.Model):
    __tablename__ = 'fornecedores'
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    cnpj = db.Column(db.String(20), unique=True)
    telefone = db.Column(db.String(20))
    email = db.Column(db.String(100))
    endereco = db.Column(db.String(200))

class Produto(db.Model):
    __tablename__ = 'produtos'
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    descricao = db.Column(db.String(200))
    codigo_barras = db.Column(db.String(50), unique=True,nullable=True)
    categoria = db.Column(db.String(50))
    estoque_minimo = db.Column(db.Integer, default=0)
    estoque_atual = db.Column(db.Integer, default=0)
    valor_unitario = db.Column(db.Float)

    

class Entrada(db.Model):
    __tablename__ = 'entradas'
    id = db.Column(db.Integer, primary_key=True)
    numero_nota = db.Column(db.String(50), nullable=False)
    data_entrada = db.Column(db.DateTime, default=datetime.utcnow)
    fornecedor_id = db.Column(db.Integer, db.ForeignKey('fornecedores.id'))
    total = db.Column(db.Float)
    
    fornecedor = db.relationship('Fornecedor', backref='entradas')
    itens = db.relationship('ItemEntrada', backref='entrada', cascade='all, delete-orphan')

class ItemEntrada(db.Model):
    __tablename__ = 'itens_entrada'
    id = db.Column(db.Integer, primary_key=True)
    entrada_id = db.Column(db.Integer, db.ForeignKey('entradas.id'))
    produto_id = db.Column(db.Integer, db.ForeignKey('produtos.id'))
    quantidade = db.Column(db.Integer, nullable=False)
    valor_unitario = db.Column(db.Float)
    
    produto = db.relationship('Produto')

class Saida(db.Model):
    __tablename__ = 'saidas'
    id = db.Column(db.Integer, primary_key=True)
    setor = db.Column(db.String(100), nullable=False)
    data_saida = db.Column(db.DateTime, default=datetime.utcnow)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    observacao = db.Column(db.String(200))
    
    usuario = db.relationship('Usuario', backref='saidas')
    itens = db.relationship('ItemSaida', backref='saida', cascade='all, delete-orphan')

class ItemSaida(db.Model):
    __tablename__ = 'itens_saida'
    id = db.Column(db.Integer, primary_key=True)
    saida_id = db.Column(db.Integer, db.ForeignKey('saidas.id'))
    produto_id = db.Column(db.Integer, db.ForeignKey('produtos.id'))
    quantidade = db.Column(db.Integer, nullable=False)
    
    produto = db.relationship('Produto')

class Configuracao(db.Model):
    __tablename__ = 'configuracoes'
    id = db.Column(db.Integer, primary_key=True)
    chave = db.Column(db.String(50), unique=True, nullable=False)
    valor = db.Column(db.String(200), nullable=False)
    
    def __repr__(self):
        return f'<Configuracao {self.chave}={self.valor}>'


class LogAuditoria(db.Model):
    __tablename__ = 'logs_auditoria'
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    usuario_nome = db.Column(db.String(100), nullable=False)
    acao = db.Column(db.String(50), nullable=False)  # CREATE, UPDATE, DELETE
    entidade = db.Column(db.String(50), nullable=False)  # PRODUTO, FORNECEDOR, ENTRADA, SAIDA, USUARIO
    entidade_id = db.Column(db.Integer, nullable=False)
    dados_anteriores = db.Column(db.Text, nullable=True)  # JSON com dados antes da alteração
    dados_novos = db.Column(db.Text, nullable=True)  # JSON com dados depois da alteração
    ip_origem = db.Column(db.String(50), nullable=True)
    user_agent = db.Column(db.String(200), nullable=True)
    data_hora = db.Column(db.DateTime, default=datetime.utcnow)
    
    usuario = db.relationship('Usuario', backref='logs')
    
    def __repr__(self):
        return f'<Log {self.usuario_nome} - {self.acao} - {self.entidade} {self.entidade_id}>'
# ============================================
# DECORADORES
# ============================================

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'usuario_id' not in session:
            flash('Por favor, faça login primeiro.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'usuario_tipo' not in session or session['usuario_tipo'] != 'administrador':
            flash('Acesso restrito a administradores.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def registrar_log(usuario_id, acao, entidade, entidade_id, dados_anteriores=None, dados_novos=None):
    """Registra uma ação no log de auditoria"""
    try:
        from flask import request
        
        usuario = Usuario.query.get(usuario_id)
        if not usuario:
            return
        
        # Converter dados para JSON se forem objetos
        if dados_anteriores and hasattr(dados_anteriores, '__dict__'):
            dados_anteriores = {k: v for k, v in dados_anteriores.__dict__.items() if not k.startswith('_')}
        if dados_novos and hasattr(dados_novos, '__dict__'):
            dados_novos = {k: v for k, v in dados_novos.__dict__.items() if not k.startswith('_')}
        
        log = LogAuditoria(
            usuario_id=usuario_id,
            usuario_nome=usuario.nome,
            acao=acao,
            entidade=entidade,
            entidade_id=entidade_id,
            dados_anteriores=json.dumps(dados_anteriores, default=str, ensure_ascii=False) if dados_anteriores else None,
            dados_novos=json.dumps(dados_novos, default=str, ensure_ascii=False) if dados_novos else None,
            ip_origem=request.remote_addr if request else None,
            user_agent=request.headers.get('User-Agent') if request else None
        )
        db.session.add(log)
        db.session.commit()
        return True
    except Exception as e:
        print(f"❌ Erro ao registrar log: {e}")
        db.session.rollback()
        return False

def serializar_objeto(obj, campos_excluidos=None):
    """Serializa um objeto para JSON, excluindo campos sensíveis"""
    if not obj:
        return None
    
    if campos_excluidos is None:
        campos_excluidos = ['senha', 'password']
    
    dados = {}
    for attr in dir(obj):
        if attr.startswith('_'):
            continue
        if attr in campos_excluidos:
            continue
        try:
            valor = getattr(obj, attr)
            if not callable(valor):
                if hasattr(valor, 'strftime'):
                    dados[attr] = valor.strftime('%Y-%m-%d %H:%M:%S')
                else:
                    dados[attr] = valor
        except:
            pass
    return dados

def comparar_objetos(obj_antigo, obj_novo, campos_ignorados=None):
    """Compara dois objetos e retorna as diferenças"""
    if campos_ignorados is None:
        campos_ignorados = ['id', 'created_at', 'updated_at', 'data_hora']
    
    antigo = serializar_objeto(obj_antigo)
    novo = serializar_objeto(obj_novo)
    
    if not antigo or not novo:
        return {'antigo': antigo, 'novo': novo}
    
    diferencas = {
        'alterados': {},
        'removidos': [],
        'adicionados': []
    }
    
    todos_campos = set(antigo.keys()) | set(novo.keys())
    
    for campo in todos_campos:
        if campo in campos_ignorados:
            continue
        
        valor_antigo = antigo.get(campo)
        valor_novo = novo.get(campo)
        
        if campo not in antigo:
            diferencas['adicionados'].append({campo: valor_novo})
        elif campo not in novo:
            diferencas['removidos'].append({campo: valor_antigo})
        elif valor_antigo != valor_novo:
            diferencas['alterados'][campo] = {
                'de': valor_antigo,
                'para': valor_novo
            }
    
    return diferencas

# ============================================
# ROTAS - CONFIGURAÇÕES
# ============================================

@app.route('/configuracoes')
@login_required
@admin_required
def configuracoes():
    """Página de configurações do sistema"""
    usuarios = Usuario.query.all()
    
    # Buscar configuração de estoque mínimo global
    config = Configuracao.query.filter_by(chave='estoque_minimo_global').first()
    estoque_minimo_global = int(config.valor) if config else 5
    
    return render_template('configuracoes.html', 
                         usuarios=usuarios,
                         estoque_minimo_global=estoque_minimo_global)

@app.route('/configuracoes/usuario/novo', methods=['POST'])
@login_required
@admin_required
def novo_usuario():
    """Cria um novo usuário"""
    nome = request.form.get('nome')
    email = request.form.get('email')
    senha = request.form.get('senha')
    tipo = request.form.get('tipo')
    
    if not nome or not email or not senha:
        flash('Preencha todos os campos obrigatórios.', 'danger')
        return redirect(url_for('configuracoes'))
    
    # Verificar se email já existe
    if Usuario.query.filter_by(email=email).first():
        flash('Este email já está cadastrado.', 'danger')
        return redirect(url_for('configuracoes'))
    
    usuario = Usuario(
        nome=nome,
        email=email,
        senha=generate_password_hash(senha),
        tipo=tipo
    )
    
    db.session.add(usuario)
    db.session.commit()
    
    flash(f'Usuário {nome} criado com sucesso!', 'success')
    return redirect(url_for('configuracoes'))

@app.route('/configuracoes/usuario/editar/<int:id>', methods=['POST'])
@login_required
@admin_required
def editar_usuario(id):
    """Edita um usuário existente"""
    usuario = Usuario.query.get_or_404(id)
    
    # Não permitir editar o próprio usuário ou desativar o admin
    if usuario.id == session['usuario_id']:
        flash('Você não pode editar seu próprio usuário.', 'danger')
        return redirect(url_for('configuracoes'))
    
    nome = request.form.get('nome')
    email = request.form.get('email')
    tipo = request.form.get('tipo')
    
    if not nome or not email:
        flash('Preencha todos os campos obrigatórios.', 'danger')
        return redirect(url_for('configuracoes'))
    
    # Verificar se email já existe (para outro usuário)
    existing = Usuario.query.filter(Usuario.email == email, Usuario.id != id).first()
    if existing:
        flash('Este email já está em uso por outro usuário.', 'danger')
        return redirect(url_for('configuracoes'))
    
    usuario.nome = nome
    usuario.email = email
    usuario.tipo = tipo
    
    db.session.commit()
    
    flash(f'Usuário {usuario.nome} atualizado com sucesso!', 'success')
    return redirect(url_for('configuracoes'))

@app.route('/configuracoes/usuario/resetar_senha/<int:id>', methods=['POST'])
@login_required
@admin_required
def resetar_senha_usuario(id):
    """Reseta a senha de um usuário"""
    usuario = Usuario.query.get_or_404(id)
    
    # Não permitir resetar a própria senha
    if usuario.id == session['usuario_id']:
        flash('Você não pode resetar sua própria senha.', 'danger')
        return redirect(url_for('configuracoes'))
    
    nova_senha = request.form.get('nova_senha')
    if not nova_senha or len(nova_senha) < 6:
        flash('A nova senha deve ter pelo menos 6 caracteres.', 'danger')
        return redirect(url_for('configuracoes'))
    
    usuario.senha = generate_password_hash(nova_senha)
    db.session.commit()
    
    flash(f'Senha do usuário {usuario.nome} resetada com sucesso! Nova senha: {nova_senha}', 'success')
    return redirect(url_for('configuracoes'))

@app.route('/configuracoes/usuario/excluir/<int:id>', methods=['POST'])
@login_required
@admin_required
def excluir_usuario(id):
    """Exclui um usuário"""
    usuario = Usuario.query.get_or_404(id)
    
    # Não permitir excluir o próprio usuário
    if usuario.id == session['usuario_id']:
        flash('Você não pode excluir seu próprio usuário.', 'danger')
        return redirect(url_for('configuracoes'))
    
    # Não permitir excluir o último administrador
    if usuario.tipo == 'administrador':
        admin_count = Usuario.query.filter_by(tipo='administrador').count()
        if admin_count <= 1:
            flash('Não é possível excluir o último administrador do sistema.', 'danger')
            return redirect(url_for('configuracoes'))
    
    nome = usuario.nome
    db.session.delete(usuario)
    db.session.commit()
    
    flash(f'Usuário {nome} excluído com sucesso!', 'success')
    return redirect(url_for('configuracoes'))

@app.route('/configuracoes/estoque_minimo', methods=['POST'])
@login_required
@admin_required
def configurar_estoque_minimo():
    """Define o nível mínimo global de estoque"""
    valor = request.form.get('estoque_minimo_global')
    
    if not valor or int(valor) < 0:
        flash('Digite um valor válido para o estoque mínimo.', 'danger')
        return redirect(url_for('configuracoes'))
    
    # Buscar ou criar configuração
    config = Configuracao.query.filter_by(chave='estoque_minimo_global').first()
    
    if config:
        config.valor = valor
    else:
        config = Configuracao(
            chave='estoque_minimo_global',
            valor=valor
        )
        db.session.add(config)
    
    db.session.commit()
    
    flash(f'Nível mínimo de estoque global definido para {valor} unidades!', 'success')
    return redirect(url_for('configuracoes'))
    
    # Salvar configuração
    result = db.session.execute(
        text("SELECT id FROM configuracoes WHERE chave = 'estoque_minimo_global'")
    )
    row = result.fetchone()
    
    if row:
        db.session.execute(
            text("UPDATE configuracoes SET valor = :valor WHERE chave = 'estoque_minimo_global'"),
            {'valor': valor}
        )
    else:
        db.session.execute(
            text("INSERT INTO configuracoes (chave, valor) VALUES ('estoque_minimo_global', :valor)"),
            {'valor': valor}
        )
    
    db.session.commit()
    
    # Atualizar todos os produtos com o novo valor mínimo (opcional)
    # Se quiser atualizar todos os produtos automaticamente:
    # Produto.query.update({Produto.estoque_minimo: int(valor)})
    # db.session.commit()
    
    flash(f'Nível mínimo de estoque global definido para {valor} unidades!', 'success')
    return redirect(url_for('configuracoes'))

@app.route('/configuracoes/perfil', methods=['GET', 'POST'])
@login_required
def meu_perfil():
    """Página de perfil do usuário logado"""
    usuario = Usuario.query.get(session['usuario_id'])
    
    if request.method == 'POST':
        nome = request.form.get('nome')
        senha_atual = request.form.get('senha_atual')
        nova_senha = request.form.get('nova_senha')
        
        if nome:
            usuario.nome = nome
        
        if senha_atual and nova_senha:
            if check_password_hash(usuario.senha, senha_atual):
                if len(nova_senha) >= 6:
                    usuario.senha = generate_password_hash(nova_senha)
                    flash('Senha alterada com sucesso!', 'success')
                else:
                    flash('A nova senha deve ter pelo menos 6 caracteres.', 'danger')
            else:
                flash('Senha atual incorreta.', 'danger')
        
        db.session.commit()
        session['usuario_nome'] = usuario.nome
        flash('Perfil atualizado com sucesso!', 'success')
        return redirect(url_for('configuracoes'))
    
    return render_template('perfil.html', usuario=usuario)

# ============================================
# ROTAS - AUTENTICAÇÃO
# ============================================

@app.route('/')
def index():
    if 'usuario_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        senha = request.form['senha']
        
        usuario = Usuario.query.filter_by(email=email).first()
        
        if usuario and check_password_hash(usuario.senha, senha):
            usuario.last_login = datetime.utcnow()
            db.session.commit()
            
            session['usuario_id'] = usuario.id
            session['usuario_nome'] = usuario.nome
            session['usuario_tipo'] = usuario.tipo
            flash('Login realizado com sucesso!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Email ou senha inválidos.', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logout realizado com sucesso.', 'info')
    return redirect(url_for('login'))

# ============================================
# ROTAS - DASHBOARD
# ============================================

@app.route('/dashboard')
@login_required
def dashboard():
    total_produtos = Produto.query.count()
    total_entradas = Entrada.query.count()
    total_saidas = Saida.query.count()
    produtos_baixos = Produto.query.filter(Produto.estoque_atual <= Produto.estoque_minimo).count()
    
    ultimas_entradas = Entrada.query.order_by(Entrada.data_entrada.desc()).limit(5).all()
    ultimas_saidas = Saida.query.order_by(Saida.data_saida.desc()).limit(5).all()
    
    return render_template('dashboard.html',
                         total_produtos=total_produtos,
                         total_entradas=total_entradas,
                         total_saidas=total_saidas,
                         produtos_baixos=produtos_baixos,
                         ultimas_entradas=ultimas_entradas,
                         ultimas_saidas=ultimas_saidas)

# ============================================
# ROTAS - PRODUTOS
# ============================================

@app.route('/produtos')
@login_required
def listar_produtos():
    produtos = Produto.query.all()
    return render_template('produtos.html', produtos=produtos)

@app.route('/produtos/novo', methods=['GET', 'POST'])
@login_required
@admin_required
def novo_produto():
    if request.method == 'POST':
        produto = Produto(
            nome=request.form['nome'],
            descricao=request.form.get('descricao', ''),
            codigo_barras=request.form.get('codigo_barras', ''),
            categoria=request.form.get('categoria', ''),
            estoque_minimo=int(request.form.get('estoque_minimo', 0)),
            estoque_atual=int(request.form.get('estoque_atual', 0)),
            valor_unitario=float(request.form.get('valor_unitario', 0))
        )
        db.session.add(produto)
        db.session.commit()
        flash('Produto cadastrado com sucesso!', 'success')
        return redirect(url_for('listar_produtos'))
    
    return render_template('produto_form.html')

@app.route('/produtos/editar/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
def editar_produto(id):
    produto = Produto.query.get_or_404(id)
    
    if request.method == 'POST':
        # Salvar dados antigos para o log
        dados_antigos = serializar_objeto(produto)
        
        # Atualizar produto
        produto.nome = request.form['nome']
        produto.descricao = request.form.get('descricao', '')
        produto.codigo_barras = request.form.get('codigo_barras', '')
        produto.categoria = request.form.get('categoria', '')
        produto.estoque_minimo = int(request.form.get('estoque_minimo', 0))
        produto.valor_unitario = float(request.form.get('valor_unitario', 0))
        
        # Registrar log com as diferenças
        dados_novos = serializar_objeto(produto)
        diferencas = comparar_objetos(dados_antigos, dados_novos)
        
        registrar_log(
            usuario_id=session['usuario_id'],
            acao='UPDATE',
            entidade='PRODUTO',
            entidade_id=produto.id,
            dados_anteriores=dados_antigos,
            dados_novos=dados_novos
        )
        
        db.session.commit()
        flash('Produto atualizado com sucesso! (Log registrado)', 'success')
        return redirect(url_for('listar_produtos'))
    
    return render_template('produto_form.html', produto=produto)

@app.route('/produtos/excluir/<int:id>')
@login_required
@admin_required
def excluir_produto(id):
    produto = Produto.query.get_or_404(id)
    
    # Registrar log ANTES de excluir
    dados_produto = serializar_objeto(produto)
    registrar_log(
        usuario_id=session['usuario_id'],
        acao='DELETE',
        entidade='PRODUTO',
        entidade_id=produto.id,
        dados_anteriores=dados_produto
    )
    
    nome_produto = produto.nome
    db.session.delete(produto)
    db.session.commit()
    
    flash(f'Produto {nome_produto} excluído com sucesso! (Log registrado)', 'success')
    return redirect(url_for('listar_produtos'))
# ============================================
# ROTAS - FORNECEDORES
# ============================================

@app.route('/fornecedores')
@login_required
def listar_fornecedores():
    fornecedores = Fornecedor.query.all()
    return render_template('fornecedores.html', fornecedores=fornecedores)

@app.route('/fornecedores/novo', methods=['GET', 'POST'])
@login_required
@admin_required
def novo_fornecedor():
    if request.method == 'POST':
        fornecedor = Fornecedor(
            nome=request.form['nome'],
            cnpj=request.form.get('cnpj', ''),
            telefone=request.form.get('telefone', ''),
            email=request.form.get('email', ''),
            endereco=request.form.get('endereco', '')
        )
        db.session.add(fornecedor)
        db.session.commit()
        flash('Fornecedor cadastrado com sucesso!', 'success')
        return redirect(url_for('listar_fornecedores'))
    
    return render_template('fornecedor_form.html')

@app.route('/fornecedores/editar/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
def editar_fornecedor(id):
    fornecedor = Fornecedor.query.get_or_404(id)
    
    if request.method == 'POST':
        dados_antigos = serializar_objeto(fornecedor)
        
        fornecedor.nome = request.form['nome']
        fornecedor.cnpj = request.form.get('cnpj', '')
        fornecedor.telefone = request.form.get('telefone', '')
        fornecedor.email = request.form.get('email', '')
        fornecedor.endereco = request.form.get('endereco', '')
        
        dados_novos = serializar_objeto(fornecedor)
        
        registrar_log(
            usuario_id=session['usuario_id'],
            acao='UPDATE',
            entidade='FORNECEDOR',
            entidade_id=fornecedor.id,
            dados_anteriores=dados_antigos,
            dados_novos=dados_novos
        )
        
        db.session.commit()
        flash('Fornecedor atualizado com sucesso! (Log registrado)', 'success')
        return redirect(url_for('listar_fornecedores'))
    
    return render_template('fornecedor_form.html', fornecedor=fornecedor)

@app.route('/fornecedores/excluir/<int:id>')
@login_required
@admin_required
def excluir_fornecedor(id):
    fornecedor = Fornecedor.query.get_or_404(id)
    
    dados_fornecedor = serializar_objeto(fornecedor)
    registrar_log(
        usuario_id=session['usuario_id'],
        acao='DELETE',
        entidade='FORNECEDOR',
        entidade_id=fornecedor.id,
        dados_anteriores=dados_fornecedor
    )
    
    nome_fornecedor = fornecedor.nome
    db.session.delete(fornecedor)
    db.session.commit()
    
    flash(f'Fornecedor {nome_fornecedor} excluído com sucesso! (Log registrado)', 'success')
    return redirect(url_for('listar_fornecedores'))
# ============================================
# ROTAS - ENTRADAS
# ============================================

@app.route('/entradas')
@login_required
def listar_entradas():
    entradas = Entrada.query.order_by(Entrada.data_entrada.desc()).all()
    return render_template('entradas.html', entradas=entradas)

@app.route('/entradas/excluir/<int:id>')
@login_required
@admin_required
def excluir_entrada(id):
    entrada = Entrada.query.get_or_404(id)
    
    dados_entrada = serializar_objeto(entrada)
    
    # Registrar itens
    itens = []
    for item in entrada.itens:
        itens.append({
            'produto_id': item.produto_id,
            'produto_nome': item.produto.nome if item.produto else 'Desconhecido',
            'quantidade': item.quantidade,
            'valor_unitario': item.valor_unitario
        })
    dados_entrada['itens'] = itens
    
    registrar_log(
        usuario_id=session['usuario_id'],
        acao='DELETE',
        entidade='ENTRADA',
        entidade_id=entrada.id,
        dados_anteriores=dados_entrada
    )
    
    # Restaurar estoque dos produtos
    for item in entrada.itens:
        produto = Produto.query.get(item.produto_id)
        if produto:
            produto.estoque_atual -= item.quantidade
    
    db.session.delete(entrada)
    db.session.commit()
    
    flash(f'Entrada #{entrada.id} excluída com sucesso! (Log registrado)', 'success')
    return redirect(url_for('listar_entradas'))

@app.route('/entradas/editar/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
def editar_entrada(id):
    entrada = Entrada.query.get_or_404(id)
    
    if request.method == 'POST':
        dados_antigos = serializar_objeto(entrada)
        
        # Registrar itens antigos
        itens_antigos = []
        for item in entrada.itens:
            itens_antigos.append({
                'produto_id': item.produto_id,
                'produto_nome': item.produto.nome if item.produto else 'Desconhecido',
                'quantidade': item.quantidade,
                'valor_unitario': item.valor_unitario
            })
        dados_antigos['itens'] = itens_antigos
        
        # Atualizar dados
        entrada.numero_nota = request.form['numero_nota']
        entrada.fornecedor_id = int(request.form['fornecedor_id']) if request.form['fornecedor_id'] else None
        
        # Processar itens
        produto_ids = request.form.getlist('produto_id[]')
        quantidades = request.form.getlist('quantidade[]')
        valores = request.form.getlist('valor_unitario[]')
        
        if not produto_ids or not produto_ids[0]:
            flash('Adicione pelo menos um item à entrada.', 'danger')
            return redirect(url_for('editar_entrada', id=entrada.id))
        
        # Restaurar estoque dos itens antigos
        for item in entrada.itens:
            produto = Produto.query.get(item.produto_id)
            if produto:
                produto.estoque_atual -= item.quantidade
        
        # Remover itens antigos
        for item in entrada.itens:
            db.session.delete(item)
        
        # Adicionar novos itens
        novos_itens = []
        total_entrada = 0
        
        for i in range(len(produto_ids)):
            if produto_ids[i] and quantidades[i] and valores[i]:
                produto = Produto.query.get(int(produto_ids[i]))
                quantidade = int(quantidades[i])
                valor = float(valores[i])
                
                novo_item = ItemEntrada(
                    entrada_id=entrada.id,
                    produto_id=produto.id,
                    quantidade=quantidade,
                    valor_unitario=valor
                )
                db.session.add(novo_item)
                
                # Atualizar estoque
                produto.estoque_atual += quantidade
                
                total_entrada += quantidade * valor
                
                novos_itens.append({
                    'produto_id': produto.id,
                    'produto_nome': produto.nome,
                    'quantidade': quantidade,
                    'valor_unitario': valor
                })
        
        entrada.total = total_entrada
        
        # Registrar log
        dados_novos = serializar_objeto(entrada)
        dados_novos['itens'] = novos_itens
        
        registrar_log(
            usuario_id=session['usuario_id'],
            acao='UPDATE',
            entidade='ENTRADA',
            entidade_id=entrada.id,
            dados_anteriores=dados_antigos,
            dados_novos=dados_novos
        )
        
        db.session.commit()
        flash(f'Entrada #{entrada.id} atualizada com sucesso! (Log registrado)', 'success')
        return redirect(url_for('listar_entradas'))
    
    # GET - Mostrar formulário
    fornecedores = Fornecedor.query.all()
    produtos = Produto.query.all()
    return render_template('entrada_editar.html', entrada=entrada, fornecedores=fornecedores, produtos=produtos)

@app.route('/entradas/nova', methods=['GET', 'POST'])
@login_required
@admin_required
def nova_entrada():
    if request.method == 'POST':
        entrada = Entrada(
            numero_nota=request.form['numero_nota'],
            fornecedor_id=int(request.form['fornecedor_id']) if request.form['fornecedor_id'] else None,
            total=0
        )
        db.session.add(entrada)
        db.session.flush()
        
        # Processar itens
        produtos = request.form.getlist('produto_id[]')
        quantidades = request.form.getlist('quantidade[]')
        valores = request.form.getlist('valor_unitario[]')
        
        total_entrada = 0
        for i in range(len(produtos)):
            if produtos[i] and quantidades[i] and valores[i]:
                produto = Produto.query.get(int(produtos[i]))
                quantidade = int(quantidades[i])
                valor = float(valores[i])
                
                item = ItemEntrada(
                    entrada_id=entrada.id,
                    produto_id=produto.id,
                    quantidade=quantidade,
                    valor_unitario=valor
                )
                db.session.add(item)
                
                # Atualizar estoque do produto
                produto.estoque_atual += quantidade
                if produto.valor_unitario != valor:
                    produto.valor_unitario = valor
                
                total_entrada += quantidade * valor
        
        entrada.total = total_entrada
        db.session.commit()
        
        flash(f'Entrada realizada com sucesso! ID: {entrada.id}', 'success')
        return redirect(url_for('gerar_pdf_entrada', id=entrada.id))
    
    fornecedores = Fornecedor.query.all()
    produtos = Produto.query.all()
    return render_template('entrada_form.html', fornecedores=fornecedores, produtos=produtos)

# ============================================
# ROTAS - SAÍDAS
# ============================================

@app.route('/saidas')
@login_required
def listar_saidas():
    saidas = Saida.query.order_by(Saida.data_saida.desc()).all()
    return render_template('saidas.html', saidas=saidas)

@app.route('/saidas/editar/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
def editar_saida(id):
    saida = Saida.query.get_or_404(id)
    
    if request.method == 'POST':
        # Salvar dados antigos para o log
        dados_antigos = serializar_objeto(saida)
        
        # Registrar itens antigos
        itens_antigos = []
        for item in saida.itens:
            itens_antigos.append({
                'produto_id': item.produto_id,
                'produto_nome': item.produto.nome if item.produto else 'Desconhecido',
                'quantidade': item.quantidade
            })
        dados_antigos['itens'] = itens_antigos
        
        # Atualizar dados da saída
        novo_setor = request.form['setor']
        nova_observacao = request.form.get('observacao', '')
        
        saida.setor = novo_setor
        saida.observacao = nova_observacao
        
        # Processar itens
        produto_ids = request.form.getlist('produto_id[]')
        quantidades = request.form.getlist('quantidade[]')
        
        # Verificar se há itens
        if not produto_ids or not produto_ids[0]:
            flash('Adicione pelo menos um item à saída.', 'danger')
            return redirect(url_for('editar_saida', id=saida.id))
        
        # Restaurar estoque dos itens antigos
        for item in saida.itens:
            produto = Produto.query.get(item.produto_id)
            if produto:
                produto.estoque_atual += item.quantidade
        
        # Remover itens antigos
        for item in saida.itens:
            db.session.delete(item)
        
        # Adicionar novos itens
        novos_itens = []
        for i in range(len(produto_ids)):
            if produto_ids[i] and quantidades[i]:
                produto = Produto.query.get(int(produto_ids[i]))
                quantidade = int(quantidades[i])
                
                # Verificar estoque
                if produto.estoque_atual < quantidade:
                    flash(f'Estoque insuficiente para o produto {produto.nome}. Disponível: {produto.estoque_atual}', 'danger')
                    db.session.rollback()
                    return redirect(url_for('editar_saida', id=saida.id))
                
                novo_item = ItemSaida(
                    saida_id=saida.id,
                    produto_id=produto.id,
                    quantidade=quantidade
                )
                db.session.add(novo_item)
                
                # Atualizar estoque
                produto.estoque_atual -= quantidade
                
                novos_itens.append({
                    'produto_id': produto.id,
                    'produto_nome': produto.nome,
                    'quantidade': quantidade
                })
        
        # Registrar log com as diferenças
        dados_novos = serializar_objeto(saida)
        dados_novos['itens'] = novos_itens
        
        # Comparar e registrar alterações
        diferencas = comparar_objetos(dados_antigos, dados_novos)
        
        registrar_log(
            usuario_id=session['usuario_id'],
            acao='UPDATE',
            entidade='SAIDA',
            entidade_id=saida.id,
            dados_anteriores=dados_antigos,
            dados_novos=dados_novos
        )
        
        db.session.commit()
        flash(f'Saída #{saida.id} atualizada com sucesso! (Log registrado)', 'success')
        return redirect(url_for('listar_saidas'))
    
    # GET - Mostrar formulário
    produtos = Produto.query.filter(Produto.estoque_atual > 0).all()
    return render_template('saida_editar.html', saida=saida, produtos=produtos)

@app.route('/saidas/excluir/<int:id>')
@login_required
@admin_required
def excluir_saida(id):
    saida = Saida.query.get_or_404(id)
    
    # Salvar dados para o log ANTES de excluir
    dados_saida = serializar_objeto(saida)
    
    # Registrar itens
    itens = []
    for item in saida.itens:
        itens.append({
            'produto_id': item.produto_id,
            'produto_nome': item.produto.nome if item.produto else 'Desconhecido',
            'quantidade': item.quantidade
        })
    dados_saida['itens'] = itens
    
    registrar_log(
        usuario_id=session['usuario_id'],
        acao='DELETE',
        entidade='SAIDA',
        entidade_id=saida.id,
        dados_anteriores=dados_saida
    )
    
    # Restaurar estoque dos produtos
    for item in saida.itens:
        produto = Produto.query.get(item.produto_id)
        if produto:
            produto.estoque_atual += item.quantidade
    
    db.session.delete(saida)
    db.session.commit()
    
    flash(f'Saída #{saida.id} excluída com sucesso! (Log registrado)', 'success')
    return redirect(url_for('listar_saidas'))

@app.route('/saidas/nova', methods=['GET', 'POST'])
@login_required
def nova_saida():
    if request.method == 'POST':
        saida = Saida(
            setor=request.form['setor'],
            usuario_id=session['usuario_id'],
            observacao=request.form.get('observacao', '')
        )
        db.session.add(saida)
        db.session.flush()
        
        # Processar itens
        produtos = request.form.getlist('produto_id[]')
        quantidades = request.form.getlist('quantidade[]')
        
        for i in range(len(produtos)):
            if produtos[i] and quantidades[i]:
                produto = Produto.query.get(int(produtos[i]))
                quantidade = int(quantidades[i])
                
                # Verificar estoque
                if produto.estoque_atual < quantidade:
                    flash(f'Estoque insuficiente para o produto {produto.nome}. Disponível: {produto.estoque_atual}', 'danger')
                    db.session.rollback()
                    return redirect(url_for('nova_saida'))
                
                item = ItemSaida(
                    saida_id=saida.id,
                    produto_id=produto.id,
                    quantidade=quantidade
                )
                db.session.add(item)
                
                # Atualizar estoque
                produto.estoque_atual -= quantidade
        
        db.session.commit()
        
        flash(f'Saída realizada com sucesso! ID: {saida.id}', 'success')
        return redirect(url_for('gerar_pdf_saida', id=saida.id))
    
    produtos = Produto.query.filter(Produto.estoque_atual > 0).all()
    return render_template('saida_form.html', produtos=produtos)

# ============================================
# ROTAS - CONSULTAS
# ============================================
@app.route('/logs')
@login_required
@admin_required
def visualizar_logs():
    """Página de visualização de logs de auditoria"""
    logs = LogAuditoria.query.order_by(LogAuditoria.data_hora.desc()).all()
    return render_template('logs.html', logs=logs)

@app.route('/logs/detalhes/<int:id>')
@login_required
@admin_required
def detalhes_log(id):
    """Retorna os detalhes de um log específico"""
    log = LogAuditoria.query.get_or_404(id)
    
    return jsonify({
        'id': log.id,
        'usuario_id': log.usuario_id,
        'usuario_nome': log.usuario_nome,
        'usuario_email': log.usuario.email if log.usuario else None,
        'acao': log.acao,
        'entidade': log.entidade,
        'entidade_id': log.entidade_id,
        'dados_anteriores': log.dados_anteriores,
        'dados_novos': log.dados_novos,
        'ip_origem': log.ip_origem,
        'user_agent': log.user_agent,
        'data_hora': log.data_hora.strftime('%d/%m/%Y %H:%M:%S')
    })

@app.route('/logs/entidade/<entidade>/<int:id>')
@login_required
@admin_required
def logs_por_entidade(entidade, id):
    """Visualiza logs de uma entidade específica"""
    logs = LogAuditoria.query.filter_by(entidade=entidade, entidade_id=id)\
        .order_by(LogAuditoria.data_hora.desc()).all()
    return render_template('logs.html', logs=logs, entidade=entidade, entidade_id=id)

@app.route('/consultas')
@login_required
def consultas():
    """Página de consultas"""
    produtos = Produto.query.all()
    return render_template('consultas.html', produtos=produtos)


@app.route('/consultas/entradas', methods=['GET'])
@login_required
def consultar_entradas():
    try:
        query = Entrada.query
        
        # Pegar parâmetros
        data_inicio = request.args.get('data_inicio')
        data_fim = request.args.get('data_fim')
        produto_id = request.args.get('produto_id')
        
        print(f"📅 Data Início: {data_inicio}")
        print(f"📅 Data Fim: {data_fim}")
        print(f"📦 Produto ID: {produto_id}")
        
        # Filtrar por data de início
        if data_inicio and data_inicio.strip():
            try:
                # Converter string para datetime
                data_inicio_dt = datetime.strptime(data_inicio.strip(), '%Y-%m-%d')
                query = query.filter(Entrada.data_entrada >= data_inicio_dt)
                print(f"✅ Filtro data início: {data_inicio_dt}")
            except ValueError as e:
                print(f"❌ Erro ao converter data_inicio: {e}")
        
        # Filtrar por data de fim
        if data_fim and data_fim.strip():
            try:
                data_fim_dt = datetime.strptime(data_fim.strip(), '%Y-%m-%d')
                # Adicionar 1 dia para incluir todo o dia
                data_fim_dt = data_fim_dt + timedelta(days=1)
                query = query.filter(Entrada.data_entrada <= data_fim_dt)
                print(f"✅ Filtro data fim: {data_fim_dt}")
            except ValueError as e:
                print(f"❌ Erro ao converter data_fim: {e}")
        
        # Filtrar por produto
        if produto_id and produto_id.strip() and produto_id != '':
            try:
                query = query.join(ItemEntrada).filter(ItemEntrada.produto_id == int(produto_id))
                print(f"✅ Filtro produto ID: {produto_id}")
            except ValueError as e:
                print(f"❌ Erro ao converter produto_id: {e}")
        
        # Executar consulta
        entradas = query.order_by(Entrada.data_entrada.desc()).all()
        print(f"📊 Total de entradas encontradas: {len(entradas)}")
        
        # Formatar resultado
        resultado = []
        for entrada in entradas:
            for item in entrada.itens:
                resultado.append({
                    'id': entrada.id,
                    'numero_nota': entrada.numero_nota,
                    'data': entrada.data_entrada.strftime('%d/%m/%Y %H:%M'),
                    'produto': item.produto.nome if item.produto else 'Produto removido',
                    'quantidade': item.quantidade,
                    'valor_unitario': float(item.valor_unitario or 0),
                    'total_item': float(item.quantidade * (item.valor_unitario or 0))
                })
        
        print(f"📊 Total de itens retornados: {len(resultado)}")
        return jsonify(resultado)
        
    except Exception as e:
        print(f"❌ ERRO em consultar_entradas: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/consultas/saidas', methods=['GET'])
@login_required
def consultar_saidas():
    try:
        query = Saida.query
        
        data_inicio = request.args.get('data_inicio')
        data_fim = request.args.get('data_fim')
        setor = request.args.get('setor')
        
        print(f"📅 Data Início: {data_inicio}")
        print(f"📅 Data Fim: {data_fim}")
        print(f"🏢 Setor: {setor}")
        
        if data_inicio and data_inicio.strip():
            try:
                data_inicio_dt = datetime.strptime(data_inicio.strip(), '%Y-%m-%d')
                query = query.filter(Saida.data_saida >= data_inicio_dt)
            except ValueError as e:
                print(f"❌ Erro ao converter data_inicio: {e}")
        
        if data_fim and data_fim.strip():
            try:
                data_fim_dt = datetime.strptime(data_fim.strip(), '%Y-%m-%d')
                data_fim_dt = data_fim_dt + timedelta(days=1)
                query = query.filter(Saida.data_saida <= data_fim_dt)
            except ValueError as e:
                print(f"❌ Erro ao converter data_fim: {e}")
        
        if setor and setor.strip():
            query = query.filter(Saida.setor.ilike(f'%{setor.strip()}%'))
        
        saidas = query.order_by(Saida.data_saida.desc()).all()
        
        resultado = []
        for saida in saidas:
            if not saida.itens:
                continue
            for item in saida.itens:
                resultado.append({
                    'id': saida.id,
                    'setor': saida.setor,
                    'data': saida.data_saida.strftime('%d/%m/%Y %H:%M'),
                    'produto': item.produto.nome if item.produto else 'Produto removido',
                    'quantidade': item.quantidade,
                    'usuario': saida.usuario.nome if saida.usuario else 'Desconhecido'
                })
        
        return jsonify(resultado)
        
    except Exception as e:
        print(f"❌ ERRO em consultar_saidas: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500
# ============================================
# ROTAS - RELATÓRIOS
# ============================================

@app.route('/relatorios/estoque')
@login_required
def relatorio_estoque():
    produtos = Produto.query.order_by(Produto.nome).all()
    
    alertas = []
    for produto in produtos:
        if produto.estoque_atual <= produto.estoque_minimo:
            alertas.append({
                'produto': produto.nome,
                'atual': produto.estoque_atual,
                'minimo': produto.estoque_minimo
            })
    
    # Calcular valor total do estoque
    valor_total_estoque = sum((p.estoque_atual or 0) * (p.valor_unitario or 0) for p in produtos)
    
    return render_template('relatorio_estoque.html', 
                         produtos=produtos, 
                         alertas=alertas,
                         valor_total_estoque=valor_total_estoque,
                         total_produtos=len(produtos))

@app.route('/relatorios/estoque/pdf')
@login_required
def relatorio_estoque_pdf():
    """Gera PDF do relatório de estoque"""
    produtos = Produto.query.order_by(Produto.nome).all()
    
    # Converter valores para garantir que são números
    produtos_tratados = []
    for p in produtos:
        p.estoque_atual = int(p.estoque_atual or 0)
        p.estoque_minimo = int(p.estoque_minimo or 0)
        p.valor_unitario = float(p.valor_unitario or 0)
        produtos_tratados.append(p)
    
    valor_total_estoque = sum((p.estoque_atual or 0) * (p.valor_unitario or 0) for p in produtos_tratados)
    
    # Calcular produtos com estoque baixo
    produtos_baixos = sum(1 for p in produtos_tratados if p.estoque_atual <= p.estoque_minimo)
    
    html = render_template('pdf_relatorio_estoque.html', 
                         produtos=produtos_tratados,
                         valor_total_estoque=valor_total_estoque,
                         total_produtos=len(produtos_tratados),
                         produtos_baixos=produtos_baixos,
                         data_geracao=datetime.now().strftime('%d/%m/%Y %H:%M'))
    
    try:
        pdf = pdfkit.from_string(html, False, options={
            'page-size': 'A4',
            'margin-top': '0.75in',
            'margin-right': '0.75in',
            'margin-bottom': '0.75in',
            'margin-left': '0.75in',
            'encoding': "UTF-8",
        })
        return send_file(BytesIO(pdf), mimetype='application/pdf', 
                        as_attachment=True, 
                        download_name=f'relatorio_estoque_{datetime.now().strftime("%Y%m%d_%H%M")}.pdf')
    except Exception as e:
        print(f"Erro ao gerar PDF: {e}")
        flash('Erro ao gerar PDF. Verifique se o wkhtmltopdf está instalado.', 'danger')
        return redirect(url_for('relatorio_estoque'))
# ============================================
# ROTAS - PDF
# ============================================

@app.route('/pdf/entrada/<int:id>')
@login_required
def gerar_pdf_entrada(id):
    entrada = Entrada.query.get_or_404(id)
    html = render_template('pdf_entrada.html', entrada=entrada, datetime=datetime)
    
    options = {
        'page-size': 'A4',
        'margin-top': '0.75in',
        'margin-right': '0.75in',
        'margin-bottom': '0.75in',
        'margin-left': '0.75in',
        'encoding': "UTF-8",
    }
    
    try:
        pdf = pdfkit.from_string(html, False, options=options)
    except:
        # Fallback se wkhtmltopdf não estiver instalado
        from weasyprint import HTML
        pdf = HTML(string=html).write_pdf()
    
    return send_file(
        BytesIO(pdf),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'entrada_{id}.pdf'
    )

@app.route('/pdf/saida/<int:id>')
@login_required
def gerar_pdf_saida(id):
    saida = Saida.query.get_or_404(id)
    html = render_template('pdf_saida.html', saida=saida, datetime=datetime)
    
    options = {
        'page-size': 'A4',
        'margin-top': '0.75in',
        'margin-right': '0.75in',
        'margin-bottom': '0.75in',
        'margin-left': '0.75in',
        'encoding': "UTF-8",
    }
    
    try:
        pdf = pdfkit.from_string(html, False, options=options)
    except:
        from weasyprint import HTML
        pdf = HTML(string=html).write_pdf()
    
    return send_file(
        BytesIO(pdf),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'saida_{id}.pdf'
    )

# ============================================
# INICIALIZAÇÃO DO BANCO DE DADOS
# ============================================

def init_db():
    """Cria as tabelas e o usuário admin"""
    with app.app_context():
        # Criar todas as tabelas
        db.create_all()
        print("✅ Tabelas criadas/verificadas")
        
        # Criar usuário admin padrão
        if not Usuario.query.filter_by(email='admin@estoque.com').first():
            admin = Usuario(
                nome='Administrador',
                email='admin@estoque.com',
                senha=generate_password_hash('admin123'),
                tipo='administrador',
                created_at=datetime.now(timezone.utc),
                ativo=True
            )
            db.session.add(admin)
            print("✅ Usuário admin criado")
        
        # Criar configuração padrão de estoque mínimo
        if not Configuracao.query.filter_by(chave='estoque_minimo_global').first():
            config = Configuracao(
                chave='estoque_minimo_global',
                valor='5'
            )
            db.session.add(config)
            print("✅ Configuração de estoque mínimo definida: 5")
        
        db.session.commit()
        print("✅ Banco de dados inicializado com sucesso!")

# ============================================
# EXECUÇÃO
# ============================================

if __name__ == '__main__':
    # Inicializar banco de dados
    init_db()
    
    # Rodar aplicação
    print("\n🚀 Sistema de Estoque rodando em: http://localhost:5000")
    print("📧 Email: admin@estoque.com")
    print("🔑 Senha: admin123")
    print("\n" + "=" * 50)
    
    app.run(debug=True, host='0.0.0.0', port=5000)