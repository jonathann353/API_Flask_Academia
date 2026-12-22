"""Testes de fumaca da API Flask, sem Supabase real."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "test-only")
os.environ.setdefault("API_FLASK_KEY", "chave-de-teste")
os.environ.setdefault("JWT_SECRET_KEY", "jwt-de-teste")

from app import app  # noqa: E402
from controller import supabase_aluno_controller as controller  # noqa: E402


class FakeQuery:
    def __init__(self, data=None):
        self.data = data or []
        self.atualizado = None

    def select(self, *args, **kwargs):
        return self

    def update(self, payload):
        self.atualizado = payload
        return self

    def eq(self, *args, **kwargs):
        return self

    def execute(self):
        return SimpleNamespace(data=self.data)


class FakeSupabase:
    def __init__(self, data=None):
        self.query = FakeQuery(data)

    def table(self, nome):
        return self.query


class ApiKeyTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_rota_protegida_sem_chave_401(self):
        self.assertEqual(self.client.get("/listar/aluno").status_code, 401)

    def test_rota_protegida_com_chave_errada_401(self):
        resposta = self.client.get(
            "/listar/aluno", headers={"X-API-Key": "errada"})
        self.assertEqual(resposta.status_code, 401)

    def test_rota_protegida_com_chave_certa_e_supabase_mockado(self):
        fake = FakeSupabase(data=[])
        with patch.object(controller, "supabase", return_value=fake):
            resposta = self.client.get(
                "/listar/aluno", headers={"X-API-Key": "chave-de-teste"})
        self.assertEqual(resposta.status_code, 200)

    def test_patch_aluno_ignora_campos_fora_da_lista_permitida(self):
        fake = FakeSupabase(data=[{"cod_aluno": 5, "nome": "Novo"}])
        with patch.object(controller, "supabase", return_value=fake):
            resposta = self.client.patch(
                "/atualizar/aluno/5",
                json={
                    "nome": "Novo",
                    "ID_auth": 999,
                    "is_superuser": True,
                    "password": "nao-deve-ir",
                },
                headers={"X-API-Key": "chave-de-teste"},
            )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(fake.query.atualizado, {"nome": "Novo"})

    def test_patch_aluno_sem_campo_permitido_400(self):
        fake = FakeSupabase(data=[{"cod_aluno": 5}])
        with patch.object(controller, "supabase", return_value=fake):
            resposta = self.client.patch(
                "/atualizar/aluno/5",
                json={"ID_auth": 999},
                headers={"X-API-Key": "chave-de-teste"},
            )
        self.assertEqual(resposta.status_code, 400)
        self.assertIsNone(fake.query.atualizado)


if __name__ == "__main__":
    unittest.main()
