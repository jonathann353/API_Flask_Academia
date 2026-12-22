from flask import request, jsonify
from flask import Blueprint
import hmac
from supabase import create_client, Client
import logging
from random import randint
import os
import re
import sys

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
    if not isinstance(dados, dict):
        return False, 'Corpo JSON inválido'
    for campo in campos:
        if campo not in dados:
            return False, f"Campo obrigatório: {campo}"
    return True, None


# -------------------------------------------
# 🔐 Autenticação ERP -> API (chave compartilhada)
# -------------------------------------------
@MY_APP.before_app_request
def exigir_api_key():
    chave_esperada = os.getenv("API_FLASK_KEY", "")
    chave_recebida = request.headers.get("X-API-Key", "")
    if not chave_esperada or not hmac.compare_digest(chave_recebida, chave_esperada):
        return jsonify({'message': 'Não autorizado'}), 401
    return None

# ============================================================
# 🚀 ROTAS
# ============================================================


@MY_APP.route('/listar/aluno', methods=['GET'])
def listar_Aluno():
    try:
        response = supabase().table('aluno').select("*").execute()
        if response.data:
            lista_alunos = [
                {
                    'cod_aluno': aluno.get('cod_aluno'),
                    'nome': aluno.get('nome'),
                    'sobrenome': aluno.get('sobrenome'),
                    'documento': aluno.get('documento'),
                    'email': aluno.get('email'),
                    'telefone': aluno.get('telefone'),
                    'Cod_instrutor': aluno.get('Cod_instrutor'),
                    'status': aluno.get('status'),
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
        lista_instrutor = [
            {
                'cod_instrutor': instrutor.get('cod_instrutor'),
                'nome': instrutor.get('nome'),
                'num_confef': instrutor.get('num_confef'),
                'telefone': instrutor.get('telefone'),
                'funcao': instrutor.get('funcao')
            } for instrutor in (response.data or [])
        ]
        return jsonify(mensagem='lista de instrutor', dados=lista_instrutor), 200
    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


@MY_APP.route('/inserir/aluno', methods=['POST'])
def inserir_Aluno():
    try:
        aluno = request.get_json(silent=True) or {}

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
            'email': aluno.get('email'),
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
                'cod_aluno': a.get('cod_aluno'),
                'nome': a.get('nome'),
                'sobrenome': a.get('sobrenome'),
                'documento': a.get('documento'),
                'email': a.get('email'),
                'telefone': a.get('telefone'),
                'Cod_instrutor': a.get('Cod_instrutor'),
                'status': a.get('status'),
                'data_nascimento': a.get('data_nascimento'),
                'sexo': a.get('sexo'),
                'foto': a.get('foto')  # ✅ Adicionada a foto
            } for a in response.data]

            return jsonify(mensagem='Aluno encontrado', dados=aluno), 200

        return jsonify(message="Aluno não encontrado"), 404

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
        # Aluno existe sem treino: colecao vazia valida, nao erro.
        treinos = response_treino.data or []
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
        dados = request.get_json(silent=True) or {}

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


# Criar treino
@MY_APP.route('/criar/treino/aluno', methods=['POST'])
def criar_treino_aluno():
    try:
        data = request.get_json(silent=True) or {}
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
        data = request.get_json(silent=True) or {}

        lista = data["exercicios"] if "exercicios" in data else [data]
        if not isinstance(lista, list) or not lista:
            return jsonify(message='Nenhum exercício informado'), 400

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

        lista = [{
            'cod_aluno': a.get('cod_aluno'),
            'nome': a.get('nome'),
            'sobrenome': a.get('sobrenome'),
            'cpf': a.get('documento'),
            'email': a.get('email'),
            'telefone': a.get('telefone'),
        } for a in (response.data or [])]

        return jsonify({'instrutor_id': id, 'alunos': lista}), 200

    except Exception as err:
        logger.exception('Erro interno na rota %s', request.path)
        return jsonify({'message': 'Erro interno do servidor'}), 500


# Avaliação física
@MY_APP.route('/avaliacao/do/instrutor/<int:cod_instrutor>', methods=['POST'])
def salvar_avaliacao(cod_instrutor):
    try:
        data = request.get_json(silent=True) or {}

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

        avaliacoes = response.data or []
        mensagem = 'Avaliações encontradas' if avaliacoes else 'Nenhuma avaliação encontrada'
        return jsonify(message=mensagem, avaliacoes=avaliacoes), 200

    except Exception as err:
        logger.exception('Erro ao criar exercicio')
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
