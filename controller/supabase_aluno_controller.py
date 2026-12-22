from dotenv import load_dotenv
from flask import request, jsonify
from functools import wraps
from flask import Blueprint
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required
from werkzeug.security import generate_password_hash
from werkzeug.security import check_password_hash
from hashlib import sha256, pbkdf2_hmac
import base64
import hmac
import secrets
import string
from supabase import create_client, Client
import logging
from datetime import datetime, timedelta
from random import randint
import uuid
import jwt
import os
import re
import sys
import time

MY_APP = Blueprint('MY_APP', __name__)

# -------------------------------------------
# 🔐 Carregar variáveis de ambiente
# -------------------------------------------
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")


if not SUPABASE_URL or not SUPABASE_KEY:
    logging.getLogger(__name__).error("SUPABASE_URL ou SUPABASE_KEY nao foram definidas")
    sys.exit(1)

# -------------------------------------------
# 🧠 Inicialização preguiçosa (lazy-loading)
# -------------------------------------------
_supabase: Client | None = None

def supabase() -> Client:
    global _supabase
    if _supabase is None:
        _supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _supabase


logging.basicConfig(level=logging.WARNING, force=True)
for _nome in ("httpx", "httpcore", "hpack"):
    logging.getLogger(_nome).setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# -------------------------------------------
# Função utilitária
# -------------------------------------------
def validar_campos(campos, dados):
    for campo in campos:
        if campo not in dados:
            return False, f"Campo obrigatório: {campo}"
    return True, None


def hash_senha(password):
    """Hash no mesmo formato do Django (pbkdf2_sha256), para o login do ERP conferir."""
    iterations = 1000000
    salt = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(22))
    digest = pbkdf2_hmac('sha256', password.encode(), salt.encode(), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${base64.b64encode(digest).decode()}"


def senha_confere(password, stored):
    if stored.startswith('pbkdf2_sha256$'):
        try:
            _, iterations, salt, esperado = stored.split('$', 3)
            digest = pbkdf2_hmac('sha256', password.encode(), salt.encode(), int(iterations))
            return hmac.compare_digest(base64.b64encode(digest).decode(), esperado)
        except (ValueError, TypeError):
            return False
    if len(stored) == 64:
        # Hash antigo em SHA-256 puro
        return hmac.compare_digest(sha256(password.encode()).hexdigest(), stored)
    return False



# -------------------------------------------
# 🔐 Autenticação ERP -> API (chave compartilhada)
# -------------------------------------------
ROTAS_PUBLICAS = {'/login', '/register'}

@MY_APP.before_app_request
def exigir_api_key():
    if request.path in ROTAS_PUBLICAS:
        return None
    chave_esperada = os.getenv("API_FLASK_KEY", "")
    chave_recebida = request.headers.get("X-API-Key", "")
    if not chave_esperada or not hmac.compare_digest(chave_recebida, chave_esperada):
        return jsonify({'message': 'Não autorizado'}), 401
    return None

# ============================================================
# 🚀 ROTAS
# ============================================================

@MY_APP.route('/criar_administrador', methods=['POST'])
def criar_administrador():
    try:
        adm = request.json
        campos_obrigatorios = ['username', 'password']
        valido, mensagem = validar_campos(campos_obrigatorios, adm)
        if not valido:
            return jsonify(message=mensagem), 400

        password = adm["password"]
        hash_senha_valor = hash_senha(password)

        response = supabase().table('administrativo').insert({
            'username': adm['username'],
            'password': hash_senha_valor
        }).execute()

        return jsonify(message='Administrador criado com sucesso'), 200
    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify(message='Erro interno do servidor'), 500


@MY_APP.route('/listar/aluno', methods=['GET'])
def listar_Aluno():
    try:
        response = supabase().table('aluno').select("*").execute()
        if response.data:
            lista_alunos = [
                {
                    'cod_aluno': aluno['cod_aluno'],
                    'nome': aluno['nome'],
                    'sobrenome': aluno['sobrenome'],
                    'documento': aluno.get('documento'),
                    'email': aluno['email'],
                    'telefone': aluno['telefone'],
                    'Cod_instrutor': aluno['Cod_instrutor'],
                    'status': aluno['status'],
                    'data_nascimento': aluno.get('data_nascimento'),
                    'sexo': aluno.get('sexo'),
                    'foto': aluno.get('foto')  # ✅ Adicionada a foto
                } for aluno in response.data
            ]
            return jsonify(mensagem='lista de alunos', dados=lista_alunos), 200
        return jsonify(mensagem='Nenhum aluno encontrado', dados=[]), 200
    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500

@MY_APP.route('/listar/instrutor', methods=['GET'])
def listar_Instrutor():
    try:
        response = supabase().table('instrutor').select("*").execute()
        if response.data:
            lista_instrutor = [
                {
                    'cod_instrutor': instrutor['cod_instrutor'],
                    'nome': instrutor['nome'],
                    'num_confef': instrutor['num_confef'],
                    'telefone': instrutor['telefone'],
                    'funcao': instrutor['funcao']
                } for instrutor in response.data
            ]
        return jsonify(mensagem='lista de instrutor', dados=lista_instrutor), 200
    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


@MY_APP.route('/inserir/instrutor', methods=['POST'])
def inserir_Instrutor():
    try:
        instrutor = request.json
        campos_obrigatorios = ['nome', 'num_confef', 'telefone', 'funcao']
        valido, mensagem = validar_campos(campos_obrigatorios, instrutor)
        if not valido:
            return jsonify(message=mensagem), 400

        response = supabase().table('instrutor').insert({
            'nome': instrutor["nome"],
            'num_confef': instrutor["num_confef"],
            'telefone': instrutor["telefone"],
            'funcao': instrutor["funcao"]
        }).execute()
        return jsonify({'message': 'Instrutor inserido com sucesso'}), 200
    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


@MY_APP.route('/inserir/aluno', methods=['POST'])
def inserir_Aluno():
    try:
        aluno = request.json

        campos_obrigatorios = [
            'nome', 'sobrenome', 'documento', 'email',
            'telefone', 'status', 'data_nascimento',
            'sexo', 'Cod_plano'
        ]

        valido, mensagem = validar_campos(campos_obrigatorios, aluno)
        if not valido:
            return jsonify({'erro': mensagem}), 400

        documento = aluno['documento']

        if not validar_documento(documento):
            return jsonify({'erro': 'CPF ou CNPJ inválido'}), 400

        documento_limpo = somente_numeros(documento)

        existente = supabase().table('aluno') \
            .select('cod_aluno') \
            .eq('documento', documento_limpo) \
            .execute()

        if existente.data:
            return jsonify({'erro': 'Documento já cadastrado'}), 409

        status_str = aluno['status']

        supabase().table('aluno').insert({
            'nome': aluno["nome"],
            'sobrenome': aluno["sobrenome"],
            'documento': documento_limpo,
            'email': aluno['email'],
            'telefone': aluno["telefone"],
            'Cod_instrutor': aluno.get('Cod_instrutor'),
            'status': status_str,
            'data_nascimento': aluno['data_nascimento'],
            'sexo': aluno['sexo'],
            'Cod_plano': aluno['Cod_plano']
        }).execute()

        return jsonify({'message': 'Aluno inserido com sucesso'}), 201

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'erro': 'Erro interno do servidor'}), 500


@MY_APP.route('/busca/aluno/<int:id>', methods=['GET'])
def buscar_Aluno(id):
    try:
        response = supabase().table('aluno').select('*').eq('cod_aluno', id).execute()

        if response.data:
            aluno = [{
                'cod_aluno': a['cod_aluno'],
                'nome': a['nome'],
                'sobrenome': a['sobrenome'],
                'documento': a.get('documento'),
                'email': a['email'],
                'telefone': a['telefone'],
                'Cod_instrutor': a['Cod_instrutor'],
                'status': a['status'],
                'data_nascimento': a.get('data_nascimento'),
                'sexo': a.get('sexo'),
                'foto': a.get('foto')  # ✅ Adicionada a foto
            } for a in response.data]

            return jsonify(mensagem='Aluno encontrado', dados=aluno), 200

        return jsonify(message="Aluno não encontrado"), 404

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500

# Rota "/detalhes/aluno/e/instrutores/id"
@MY_APP.route('/detalhes/aluno/e/instrutores/<int:id>', methods=['GET'])
def detalhes_Aluno_e_Instrutores(id):
    try:
        response_aluno = supabase().table('aluno').select("*").eq("cod_aluno", id).execute()
        
        if not response_aluno.data:
            return jsonify(message='Aluno não encontrado'), 404

        aluno = response_aluno.data[0]
        cod_instrutor = aluno.get("Cod_instrutor")

        instrutor = {}
        if cod_instrutor:
            response_instrutor = (
                supabase().table('instrutor')
                .select("nome, funcao")
                .eq("cod_instrutor", cod_instrutor)
                .execute()
            )
            if response_instrutor.data:
                instrutor = response_instrutor.data[0]

        return jsonify({
            'nome_aluno': aluno['nome'],
            'sobrenome': aluno['sobrenome'],
            'cpf_aluno': aluno['documento'],
            'email_aluno': aluno['email'],
            'telefone_aluno': aluno['telefone'],
            'instrutor': {
                'nome_instrutor': instrutor.get('nome', 'Não informado'),
                'funcao_instrutor': instrutor.get('funcao', 'Não informado')
            }
        }), 200

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Rota "/detalhes/treino/aluno/id"
@MY_APP.route('/detalhes/treino/aluno/<int:id>', methods=['GET'])
def detalhes_Treino_Aluno(id):
    try:
        response_aluno = supabase().table('aluno').select('nome').eq('cod_aluno', id).execute()
        if not response_aluno.data:
            return jsonify(message='Aluno não encontrado'), 404

        nome_aluno = response_aluno.data[0]['nome']

        response_treino = supabase().table('treino').select('*').eq('cod_aluno', id).execute()
        if not response_treino.data:
            return jsonify(message='Treinos não encontrados'), 404

        treinos = response_treino.data
        resultado = []

        for treino in treinos:
            cod_treino = treino.get('cod_treino')
            cod_instrutor = treino.get('cod_instrutor')

            if cod_instrutor:
                response_instrutor = supabase().table('instrutor').select('nome').eq('cod_instrutor', cod_instrutor).execute()
                nome_instrutor = response_instrutor.data[0]['nome'] if response_instrutor.data else 'Não informado'
            else:
                nome_instrutor = 'Não informado'

            response_exercicios = supabase().table('exercicio').select('*').eq('cod_treino', cod_treino).execute()
            exercicios = response_exercicios.data if response_exercicios.data else []

            lista_exercicios = []
            for ex in exercicios:
                lista_exercicios.append({
                    'cod_exercicio': ex.get('cod_exercicio'),
                    'serie': ex.get('serie'),
                    'repeticao': ex.get('repeticao'),
                    'exercicio': ex.get('exercicio'),
                    'intervalo': ex.get('intervalo'),
                    'carga': ex.get('carga'),
                    'concluido': ex.get('concluido')
                })

            treino_concluido = all(ex.get('concluido') for ex in exercicios) if exercicios else False

            resultado.append({
                'nome_aluno': nome_aluno,
                'nome_instrutor': nome_instrutor,
                'treino': {
                    'cod_treino': cod_treino,
                    'tipo_treino': treino.get('tipo_treino'),
                    'objetivo': treino.get('objetivo'),
                    'observacoes': treino.get('observacoes'),
                    'data_inicio': treino.get('data_inicio'),
                    'data_final': treino.get('data_final'),
                    'dia_semana': treino.get('dia_semana'),
                    'treino_concluido': treino_concluido,
                    'exercicios': lista_exercicios
                }
            })

        return jsonify(resultado), 200

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Atualizar exercício
@MY_APP.route('/atualizar/exercicio/<int:cod_exercicio>', methods=['PUT'])
def atualizar_exercicio(cod_exercicio):
    try:
        dados = request.json

        campos_permitidos = [
            'nome_exercicio', 'serie', 'repeticoes',
            'carga', 'observacao', 'concluido'
        ]

        dados_update = {campo: dados[campo] for campo in campos_permitidos if campo in dados}

        if not dados_update:
            return jsonify({'message': 'Nenhum dado válido para atualizar'}), 400

        response = supabase().table('exercicio').update(dados_update).eq('cod_exercicio', cod_exercicio).execute()

        if response.data:
            return jsonify({'message': 'Exercício atualizado', 'dados': response.data}), 200
        else:
            return jsonify({'message': 'Exercício não encontrado'}), 404

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Atualizar aluno com foto
@MY_APP.route('/atualizar/aluno/<int:id>', methods=['PUT'])
def atualizar_Aluno(id):
    try:
        nome = request.form.get('nome')
        sobrenome = request.form.get('sobrenome')
        email = request.form.get('email')
        telefone = request.form.get('telefone')
        Cod_instrutor = request.form.get('Cod_instrutor')
        status = request.form.get('status')

        foto = request.files.get('foto')

        if not nome or not sobrenome or not email or not telefone or not Cod_instrutor:
            return jsonify(message='Campos obrigatórios faltando'), 400

        foto_url = None
        if foto:
            nome_sanitizado = re.sub(r'[^a-zA-Z0-9_-]', '', nome)
            ext = foto.filename.rsplit('.', 1)[-1].lower()
            timestamp = int(time.time())
        
            filename = f"{nome_sanitizado}_{timestamp}.{ext}"
        
            supabase().storage.from_("foto de perfil aluno").upload(
                filename,
                foto.read(),
                file_options={"content-type": foto.content_type}
            )
        
            # ✔️ CORREÇÃO AQUI
            foto_url = supabase().storage.from_("foto de perfil aluno").get_public_url(filename)

        update_data = {
            'nome': nome,
            'sobrenome': sobrenome,
            'email': email,
            'telefone': telefone,
            'Cod_instrutor': Cod_instrutor,
            'status': status
        }

        if foto_url:
            update_data["foto"] = foto_url

        supabase().table('aluno').update(update_data).eq('cod_aluno', id).execute()

        return jsonify(mensagem='Aluno atualizado', foto=foto_url), 200

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Atualização parcial (PATCH)
@MY_APP.route('/atualizar/aluno/<int:cod_aluno>', methods=['PATCH'])
def atualizar_aluno_parcial(cod_aluno):
    try:
        data = request.get_json()

        if not data:
            return jsonify(mensagem="Nenhum dado enviado"), 400

        campos_permitidos = [
            'nome', 'sobrenome', 'documento', 'email', 'telefone',
            'Cod_instrutor', 'status', 'data_nascimento', 'sexo',
            'Cod_plano', 'foto',
        ]
        dados_update = {
            campo: data[campo] for campo in campos_permitidos if campo in data
        }
        if not dados_update:
            return jsonify(mensagem="Nenhum dado valido para atualizar"), 400

        response = supabase().table('aluno').update(dados_update).eq('cod_aluno', cod_aluno).execute()

        if not response.data:
            return jsonify(mensagem="Aluno não encontrado"), 404

        return jsonify(mensagem="Aluno atualizado", aluno=response.data[0]), 200

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'erro': 'Erro interno do servidor'}), 500


# Criar treino
@MY_APP.route('/criar/treino/aluno', methods=['POST'])
def criar_treino_aluno():
    try:
        data = request.json
        obrig = ['tipo_treino', 'cod_aluno', 'cod_instrutor', 'data_inicio', 'dia_semana']

        for c in obrig:
            if not data.get(c):
                return jsonify(message=f"Campo {c} é obrigatório"), 400

        cod_treino = data.get("cod_treino")
        if cod_treino is None:
            cod_treino = randint(100000, 999999)
        else:
            cod_treino = int(cod_treino)

        treino = {
            "cod_treino": cod_treino,
            "tipo_treino": data['tipo_treino'],
            "cod_aluno": data['cod_aluno'],
            "cod_instrutor": data['cod_instrutor'],
            "objetivo": data.get("objetivo", ""),
            "observacoes": data.get("observacoes", ""),
            "data_inicio": data['data_inicio'],
            "data_final": data.get("data_final"),
            "dia_semana": data['dia_semana']
        }

        supabase().table("treino").insert(treino).execute()

        return jsonify(message="Treino criado", cod_treino=cod_treino), 201

    except Exception as err:
        logger.exception('Erro ao criar treino')
        return jsonify(message='Erro interno do servidor'), 500


# Criar exercícios
@MY_APP.route('/criar/exercicio/treino', methods=['POST'])
def criar_exercicio_treino():
    try:
        data = request.json

        lista = data["exercicios"] if "exercicios" in data else [data]

        for ex in lista:
            obrig = ['cod_treino', 'exercicio', 'serie', 'repeticao', 'intervalo', 'carga']

            for campo in obrig:
                if ex.get(campo) in [None, ""]:
                    return jsonify(message=f"O campo {campo} é obrigatório"), 400

            ex["cod_treino"] = int(ex["cod_treino"])
            ex["serie"] = int(ex["serie"])
            ex["repeticao"] = int(ex["repeticao"])
            ex["carga"] = float(ex["carga"])

        supabase().table("exercicio").insert(lista).execute()

        return jsonify(message="Exercícios criados"), 201

    except Exception as err:
        logger.exception('Erro ao criar treino')
        return jsonify(message='Erro interno do servidor'), 500


@MY_APP.route('/alunos/do/instrutor/<int:id>', methods=['GET'])
def listar_alunos_por_instrutor(id):
    try:
        response = supabase().table('aluno').select("*").eq("Cod_instrutor", id).execute()

        if not response.data:
            return jsonify(message='Nenhum aluno encontrado'), 404

        lista = [{
            'cod_aluno': a.get('cod_aluno'),
            'nome': a.get('nome'),
            'sobrenome': a.get('sobrenome'),
            'cpf': a.get('documento'),
            'email': a.get('email'),
            'telefone': a.get('telefone'),
        } for a in response.data]

        return jsonify({'instrutor_id': id, 'alunos': lista}), 200

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Avaliação física
@MY_APP.route('/avaliacao/do/instrutor/<int:cod_instrutor>', methods=['POST'])
def salvar_avaliacao(cod_instrutor):
    try:
        data = request.get_json()

        campos = ['cod_aluno', 'data_avaliacao', 'peso', 'altura', 'imc', 'meta']
        for campo in campos:
            if campo not in data:
                return jsonify({'message': f'O campo {campo} é obrigatório.'}), 400

        payload = {
            'cod_instrutor': cod_instrutor,
            'cod_aluno': data['cod_aluno'],
            'data_avaliacao': data['data_avaliacao'],
            'peso': float(data['peso']),
            'altura': float(data['altura']),
            'imc': float(data['imc']),
            'meta': data['meta'],
            'observacoes': data.get('observacoes', '')
        }

        response = supabase().table('avaliacao_fisica').insert(payload).execute()

        return jsonify({'message': 'Avaliação salva', 'avaliacao': response.data}), 201

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Buscar avaliações
@MY_APP.route('/avaliacoes/do/aluno/<int:cod_aluno>', methods=['GET'])
def buscar_avaliacoes(cod_aluno):
    try:
        response = (
            supabase().table('avaliacao_fisica')
            .select('*')
            .eq('cod_aluno', cod_aluno)
            .order('data_avaliacao', desc=True)
            .execute()
        )

        if not response.data:
            return jsonify(message='Nenhuma avaliação encontrada', avaliacoes=[]), 404

        return jsonify(message='Avaliações encontradas', avaliacoes=response.data), 200

    except Exception as err:
        logger.exception('Erro ao criar exercicio')
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Deletar aluno
@MY_APP.route('/deletar/aluno/<int:id>', methods=['DELETE'])
def deletar_Aluno(id):
    try:
        response = supabase().table('aluno').delete().eq('cod_aluno', id).execute()

        if response.data:
            return jsonify(message='Aluno deletado'), 200

        return jsonify(message='Aluno não encontrado'), 404

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Login
@MY_APP.route('/login', methods=['POST'])
def login_user():
    try:
        login_data = request.get_json()

        username = login_data.get('username')
        password = login_data.get('password')

        if not username or not password:
            return jsonify({'message': 'Campos obrigatórios'}), 400

        response = supabase().table("auth_user").select("*").eq("username", username).execute()
        user = response.data

        if not user:
            return jsonify({'message': 'Usuário ou senha incorretos'}), 401

        hashed_password_from_db = user[0]['password']
        if not senha_confere(password, hashed_password_from_db):
            return jsonify({'message': 'Usuário ou senha incorretos'}), 401

        access_token = create_access_token(identity=username, expires_delta=timedelta(hours=2))
        return jsonify({'access_token': access_token}), 200

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Registrar usuário
@MY_APP.route('/register', methods=['POST'])
def register_user():
    try:
        data = request.get_json()

        username = data.get('username')
        email = data.get('email')
        password = data.get('password')

        if not username or not email or not password:
            return jsonify({"error": "Campos obrigatórios"}), 400

        existing = supabase().table("auth_user").select("*").eq("username", username).execute()
        if existing.data:
            return jsonify({"error": "Usuário já existe"}), 409

        hashed_password = hash_senha(password)

        response = supabase().table("auth_user").insert({
            "username": username,
            "email": email,
            "password": hashed_password,
            "is_superuser": False,
            "is_staff": False,
            "is_active": True,
            "first_name": data.get("first_name", ""),
            "last_name": data.get("last_name", ""),
            "date_joined": datetime.now().isoformat()
        }).execute()

        return jsonify({'message': 'Usuário criado'}), 200

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


@MY_APP.route('/logado', methods=['GET'])
@jwt_required()
def protected():
    try:
        user = get_jwt_identity()
        return jsonify(f'Logado como: {user}'), 200
    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500

@MY_APP.route('/agendamento/do/instrutor/<int:cod_instrutor>', methods=['POST'])
def salvar_agendamento(cod_instrutor):
    try:
        data = request.get_json()

        campos = ['cod_aluno', 'data', 'hora', 'duracao_minutos']
        for campo in campos:
            if campo not in data:
                return jsonify({'message': f'O campo {campo} é obrigatório.'}), 400

        payload = {
            'cod_instrutor': cod_instrutor,
            'cod_aluno': data['cod_aluno'],
            'data': data['data'],
            'hora': data['hora'],
            'duracao_minutos': int(data['duracao_minutos']),
            'observacoes': data.get('observacoes', ''),
            'status': 'ativo'
        }

        response = supabase().table('agendamentos').insert(payload).execute()

        return jsonify({'message': 'Agendamento salvo', 'agendamento': response.data}), 201

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500

@MY_APP.route('/agendamentos', methods=['GET'])
def listar_agendamentos():
    try:
        from datetime import datetime, timedelta

        data_inicio = request.args.get('start')
        data_fim = request.args.get('end')

        # SELECT corrigido para usar nomes corretos das tabelas
        query = supabase().table('agendamentos').select('*, aluno:aluno(nome), instrutor:instrutor(nome)')

        if data_inicio and data_fim:
            query = query.gte('data', data_inicio[:10]).lte('data', data_fim[:10])

        response = query.execute()
        dados = response.data or []

        eventos = []
        for ag in dados:
            inicio = f"{ag['data']}T{ag['hora']}"
            inicio_dt = datetime.fromisoformat(inicio)
            fim_dt = inicio_dt + timedelta(minutes=ag['duracao_minutos'])

            # Pega os nomes via join
            aluno_nome = ag.get('aluno', {}).get('nome', f"Aluno #{ag['cod_aluno']}")
            instrutor_nome = ag.get('instrutor', {}).get('nome', f"Instrutor #{ag['cod_instrutor']}")

            eventos.append({
                'id': ag['cod_agendamento'],
                'title': f"{aluno_nome} | {instrutor_nome}",
                'start': inicio_dt.isoformat(),
                'end': fim_dt.isoformat(),
                'extendedProps': {
                    'aluno': ag['cod_aluno'],
                    'instrutor': ag['cod_instrutor'],
                    'aluno_nome': aluno_nome,
                    'instrutor_nome': instrutor_nome,
                    'observacoes': ag.get('observacoes', '')
                }
            })

        return jsonify(eventos), 200

    except Exception as err:
        logger.exception("Erro ao listar agendamentos")
        return jsonify({'message': 'Erro interno do servidor'}), 500

@MY_APP.route('/agendamentos/<int:cod_agendamento>/editar', methods=['POST'])
def editar_agendamento(cod_agendamento):
    try:
        data = request.get_json()

        payload = {}
        if 'data' in data:
            payload['data'] = data['data']
        if 'hora' in data:
            payload['hora'] = data['hora']
        if 'duracao_minutos' in data:
            payload['duracao_minutos'] = int(data['duracao_minutos'])
        if 'observacoes' in data:
            payload['observacoes'] = data['observacoes']

        if not payload:
            return jsonify({'message': 'Nenhum dado para atualizar.'}), 400

        response = supabase().table('agendamentos')\
            .update(payload)\
            .eq('cod_agendamento', cod_agendamento)\
            .execute()

        return jsonify({'message': 'Agendamento atualizado', 'agendamento': response.data}), 200

    except Exception as err:
        logger.exception("Erro ao editar agendamento %s", cod_agendamento)
        return jsonify({'message': 'Erro interno do servidor'}), 500


@MY_APP.route('/agendamentos/<int:cod_agendamento>/cancelar', methods=['POST'])
def cancelar_agendamento(cod_agendamento):
    try:
        response = supabase().table('agendamentos')\
            .update({'status': 'cancelado'})\
            .eq('cod_agendamento', cod_agendamento)\
            .execute()

        return jsonify({'message': 'Agendamento cancelado'}), 200

    except Exception as err:
        logger.exception("Erro ao cancelar agendamento %s", cod_agendamento)
        return jsonify({'message': 'Erro interno do servidor'}), 500


@MY_APP.route('/bloqueio/do/instrutor/<int:cod_instrutor>', methods=['POST'])
def bloquear_horario(cod_instrutor):
    try:
        data = request.get_json()

        campos = ['data', 'hora_inicio', 'hora_fim']
        for campo in campos:
            if campo not in data:
                return jsonify({'message': f'O campo {campo} é obrigatório.'}), 400

        payload = {
            'cod_instrutor': cod_instrutor,
            'data': data['data'],
            'hora_inicio': data['hora_inicio'],
            'hora_fim': data['hora_fim'],
            'motivo': data.get('motivo', '')
        }

        response = supabase().table('bloqueios_horario').insert(payload).execute()

        return jsonify({'message': 'Horário bloqueado', 'bloqueio': response.data}), 201

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500

# =============================================================
# FUNÇÕES AUXILIARES
# =============================================================

def somente_numeros(valor):
    return re.sub(r'\D', '', valor)

def validar_cpf(cpf):
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    soma = sum(int(cpf[i]) * (10 - i) for i in range(9))
    dig1 = (soma * 10 % 11) % 10
    soma = sum(int(cpf[i]) * (11 - i) for i in range(10))
    dig2 = (soma * 10 % 11) % 10
    return cpf[-2:] == f"{dig1}{dig2}"

def validar_cnpj(cnpj):
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False
    pesos1 = [5,4,3,2,9,8,7,6,5,4,3,2]
    pesos2 = [6] + pesos1
    soma1 = sum(int(cnpj[i]) * pesos1[i] for i in range(12))
    d1 = 11 - (soma1 % 11)
    d1 = 0 if d1 >= 10 else d1
    soma2 = sum(int(cnpj[i]) * pesos2[i] for i in range(13))
    d2 = 11 - (soma2 % 11)
    d2 = 0 if d2 >= 10 else d2
    return cnpj[-2:] == f"{d1}{d2}"

def validar_documento(documento):
    doc = somente_numeros(documento)
    if len(doc) == 11:
        return validar_cpf(doc)
    elif len(doc) == 14:
        return validar_cnpj(doc)
    return False
