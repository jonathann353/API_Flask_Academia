"""Testes de fumaca da API Flask, sem Supabase real.

Cobrem o inventario final de rotas apos a remocao das 14 rotas orfas
(Fase 0): restam somente as 11 rotas usadas pelo ERP, todas exigindo
X-API-Key.
"""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "test-only")
os.environ.setdefault("API_FLASK_KEY", "chave-de-teste")

from app import app  # noqa: E402
from controller import supabase_aluno_controller as controller  # noqa: E402

CHAVE = {"X-API-Key": "chave-de-teste"}

ROTAS_MANTIDAS = {
    ("GET", "/listar/aluno"),
    ("GET", "/listar/instrutor"),
    ("POST", "/inserir/aluno"),
    ("GET", "/busca/aluno/<int:id>"),
    ("GET", "/detalhes/treino/aluno/<int:id>"),
    ("PUT", "/atualizar/exercicio/<int:cod_exercicio>"),
    ("GET", "/alunos/do/instrutor/<int:id>"),
    ("POST", "/avaliacao/do/instrutor/<int:cod_instrutor>"),
    ("GET", "/avaliacoes/do/aluno/<int:cod_aluno>"),
    ("POST", "/criar/treino/aluno"),
    ("POST", "/criar/exercicio/treino"),
}

# (metodo, caminho de exemplo) das 14 rotas removidas
ROTAS_REMOVIDAS = [
    ("POST", "/login"),
    ("POST", "/register"),
    ("GET", "/logado"),
    ("POST", "/criar_administrador"),
    ("DELETE", "/deletar/aluno/5"),
    ("PUT", "/atualizar/aluno/5"),
    ("PATCH", "/atualizar/aluno/5"),
    ("POST", "/inserir/instrutor"),
    ("GET", "/detalhes/aluno/e/instrutores/5"),
    ("POST", "/agendamento/do/instrutor/2"),
    ("GET", "/agendamentos"),
    ("POST", "/agendamentos/7/editar"),
    ("POST", "/agendamentos/7/cancelar"),
    ("POST", "/bloqueio/do/instrutor/2"),
]

ALUNO = {
    "cod_aluno": 5,
    "nome": "Aluno",
    "sobrenome": "Teste",
    "documento": "52998224725",
    "email": "aluno@example.com",
    "telefone": "51000000000",
    "Cod_instrutor": 2,
    "status": True,
    "data_nascimento": "2000-01-01",
    "sexo": "M",
    "foto": None,
}

INSTRUTOR = {
    "cod_instrutor": 2,
    "nome": "Instrutor Teste",
    "num_confef": "000000",
    "telefone": "51000000000",
    "funcao": "instrutor",
}


class FakeQuery:
    def __init__(self, data=None):
        self.data = data or []
        self.inserido = None
        self.atualizado = None

    def select(self, *args, **kwargs):
        return self

    def insert(self, payload):
        self.inserido = payload
        return self

    def update(self, payload):
        self.atualizado = payload
        return self

    def eq(self, *args, **kwargs):
        return self

    def order(self, *args, **kwargs):
        return self

    def execute(self):
        return SimpleNamespace(data=self.data)


class FakeSupabase:
    """dados_por_tabela: dict tabela -> lista devolvida no execute()."""

    def __init__(self, dados_por_tabela=None):
        self.dados = dados_por_tabela or {}
        self.queries = {}

    def table(self, nome):
        if nome not in self.queries:
            self.queries[nome] = FakeQuery(self.dados.get(nome, []))
        return self.queries[nome]


class InventarioRotasTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_somente_as_11_rotas_usadas_pelo_erp(self):
        registradas = set()
        for regra in app.url_map.iter_rules():
            if regra.endpoint == "static":
                continue
            for metodo in regra.methods - {"HEAD", "OPTIONS"}:
                registradas.add((metodo, regra.rule))
        self.assertEqual(registradas, ROTAS_MANTIDAS)

    def test_rotas_removidas_401_sem_chave_e_404_com_chave(self):
        for metodo, caminho in ROTAS_REMOVIDAS:
            with self.subTest(metodo=metodo, caminho=caminho):
                sem_chave = self.client.open(caminho, method=metodo, json={})
                self.assertEqual(sem_chave.status_code, 401)
                com_chave = self.client.open(
                    caminho, method=metodo, json={}, headers=CHAVE)
                self.assertEqual(com_chave.status_code, 404)

    def test_login_e_register_nao_sao_mais_publicos(self):
        for caminho in ("/login", "/register"):
            with self.subTest(caminho=caminho):
                resposta = self.client.post(caminho, json={})
                self.assertEqual(resposta.status_code, 401)


class RotasMantidasTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def _chamar(self, metodo, caminho, fake, json=None, headers=None):
        with patch.object(controller, "supabase", return_value=fake):
            return self.client.open(
                caminho, method=metodo, json=json, headers=headers)

    def test_todas_exigem_chave(self):
        chamadas = [
            ("GET", "/listar/aluno", None),
            ("GET", "/listar/instrutor", None),
            ("POST", "/inserir/aluno", {}),
            ("GET", "/busca/aluno/5", None),
            ("GET", "/detalhes/treino/aluno/5", None),
            ("PUT", "/atualizar/exercicio/9", {}),
            ("GET", "/alunos/do/instrutor/2", None),
            ("POST", "/avaliacao/do/instrutor/2", {}),
            ("GET", "/avaliacoes/do/aluno/5", None),
            ("POST", "/criar/treino/aluno", {}),
            ("POST", "/criar/exercicio/treino", {}),
        ]
        for metodo, caminho, corpo in chamadas:
            with self.subTest(metodo=metodo, caminho=caminho):
                sem = self.client.open(caminho, method=metodo, json=corpo)
                self.assertEqual(sem.status_code, 401)
                errada = self.client.open(
                    caminho, method=metodo, json=corpo,
                    headers={"X-API-Key": "errada"})
                self.assertEqual(errada.status_code, 401)

    def test_listar_aluno(self):
        fake = FakeSupabase({"aluno": [ALUNO]})
        resposta = self._chamar("GET", "/listar/aluno", fake, headers=CHAVE)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.get_json()["dados"][0]["cod_aluno"], 5)

    def test_listar_instrutor(self):
        fake = FakeSupabase({"instrutor": [INSTRUTOR]})
        resposta = self._chamar("GET", "/listar/instrutor", fake, headers=CHAVE)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.get_json()["dados"][0]["cod_instrutor"], 2)

    def test_inserir_aluno(self):
        fake = FakeSupabase({"aluno": []})
        corpo = {
            "nome": "Aluno", "sobrenome": "Teste",
            "documento": "529.982.247-25", "email": "aluno@example.com",
            "telefone": "51000000000", "status": True,
            "data_nascimento": "2000-01-01", "sexo": "M", "Cod_plano": 1,
        }
        resposta = self._chamar(
            "POST", "/inserir/aluno", fake, json=corpo, headers=CHAVE)
        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(fake.queries["aluno"].inserido["documento"], "52998224725")

    def test_busca_aluno(self):
        fake = FakeSupabase({"aluno": [ALUNO]})
        resposta = self._chamar("GET", "/busca/aluno/5", fake, headers=CHAVE)
        self.assertEqual(resposta.status_code, 200)

    def test_detalhes_treino_aluno(self):
        fake = FakeSupabase({
            "aluno": [{"nome": "Aluno"}],
            "treino": [{"cod_treino": 10, "cod_instrutor": 2,
                        "tipo_treino": "A", "dia_semana": "segunda"}],
            "instrutor": [{"nome": "Instrutor Teste"}],
            "exercicio": [{"cod_exercicio": 9, "exercicio": "Supino",
                           "serie": 4, "repeticao": 10, "intervalo": 60,
                           "carga": 20, "concluido": False}],
        })
        resposta = self._chamar(
            "GET", "/detalhes/treino/aluno/5", fake, headers=CHAVE)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.get_json()[0]["treino"]["exercicios"][0]["exercicio"],
            "Supino")

    def test_atualizar_exercicio(self):
        fake = FakeSupabase({"exercicio": [{"cod_exercicio": 9}]})
        resposta = self._chamar(
            "PUT", "/atualizar/exercicio/9", fake,
            json={"concluido": True}, headers=CHAVE)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(fake.queries["exercicio"].atualizado, {"concluido": True})

    def test_alunos_do_instrutor(self):
        fake = FakeSupabase({"aluno": [ALUNO]})
        resposta = self._chamar(
            "GET", "/alunos/do/instrutor/2", fake, headers=CHAVE)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.get_json()["alunos"][0]["cod_aluno"], 5)

    def test_salvar_avaliacao(self):
        fake = FakeSupabase({"avaliacao_fisica": [{"cod_aluno": 5}]})
        corpo = {"cod_aluno": 5, "data_avaliacao": "2026-12-22",
                 "peso": 80, "altura": 1.8, "imc": 24.7, "meta": "hipertrofia"}
        resposta = self._chamar(
            "POST", "/avaliacao/do/instrutor/2", fake, json=corpo, headers=CHAVE)
        self.assertEqual(resposta.status_code, 201)

    def test_avaliacoes_do_aluno(self):
        fake = FakeSupabase({"avaliacao_fisica": [{"cod_aluno": 5}]})
        resposta = self._chamar(
            "GET", "/avaliacoes/do/aluno/5", fake, headers=CHAVE)
        self.assertEqual(resposta.status_code, 200)

    def test_criar_treino_aluno(self):
        fake = FakeSupabase({"treino": []})
        corpo = {"cod_treino": 10, "tipo_treino": "A", "cod_aluno": 5,
                 "cod_instrutor": 2, "data_inicio": "2026-12-22",
                 "dia_semana": "segunda"}
        resposta = self._chamar(
            "POST", "/criar/treino/aluno", fake, json=corpo, headers=CHAVE)
        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(resposta.get_json()["cod_treino"], 10)

    def test_colecoes_vazias_sao_200_com_lista_vazia(self):
        casos = [
            ("GET", "/listar/aluno", "dados"),
            ("GET", "/listar/instrutor", "dados"),
            ("GET", "/alunos/do/instrutor/2", "alunos"),
            ("GET", "/avaliacoes/do/aluno/5", "avaliacoes"),
        ]
        for metodo, caminho, chave in casos:
            with self.subTest(caminho=caminho):
                resposta = self._chamar(
                    metodo, caminho, FakeSupabase(), headers=CHAVE)
                self.assertEqual(resposta.status_code, 200)
                self.assertEqual(resposta.get_json()[chave], [])

    def test_aluno_sem_treino_e_200_com_lista_vazia(self):
        fake = FakeSupabase({"aluno": [{"nome": "Aluno"}], "treino": []})
        resposta = self._chamar(
            "GET", "/detalhes/treino/aluno/5", fake, headers=CHAVE)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.get_json(), [])

    def test_corpo_vazio_nao_vira_500(self):
        casos = [
            ("POST", "/inserir/aluno"),
            ("PUT", "/atualizar/exercicio/9"),
            ("POST", "/criar/treino/aluno"),
            ("POST", "/criar/exercicio/treino"),
            ("POST", "/avaliacao/do/instrutor/2"),
        ]
        for metodo, caminho in casos:
            with self.subTest(caminho=caminho):
                resposta = self._chamar(
                    metodo, caminho, FakeSupabase(), json={}, headers=CHAVE)
                self.assertEqual(resposta.status_code, 400)

    def test_criar_exercicio_treino(self):
        fake = FakeSupabase({"exercicio": []})
        corpo = {"exercicios": [{"cod_treino": 10, "exercicio": "Supino",
                                 "serie": 4, "repeticao": 10,
                                 "intervalo": 60, "carga": 20}]}
        resposta = self._chamar(
            "POST", "/criar/exercicio/treino", fake, json=corpo, headers=CHAVE)
        self.assertEqual(resposta.status_code, 201)


if __name__ == "__main__":
    unittest.main()
