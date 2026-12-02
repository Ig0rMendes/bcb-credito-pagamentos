"""Testes das transformações, com dados de exemplo no mesmo formato que a API devolve (não precisam de internet)."""

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from coletar_dados import (  # noqa: E402
    buscar_json,
    diaria_para_mensal,
    meses_faltando,
    periodos_de_ate_10_anos,
    pix_para_dataframe,
    remover_mes_incompleto,
    resumir_pix,
    sgs_para_dataframe,
    validar_colunas,
)


def test_sgs_converte_data_e_valor_texto():
    registros = [{"data": "01/01/2024", "valor": "1.32"}, {"data": "01/02/2024", "valor": "1.41"}]
    df = sgs_para_dataframe(registros, 21083)
    assert df["data"].tolist() == [pd.Timestamp("2024-01-01"), pd.Timestamp("2024-02-01")]
    assert df["valor"].tolist() == [1.32, 1.41]
    assert (df["serie"] == "inadimplencia_pj").all()


def test_sgs_descarta_valor_vazio():
    registros = [{"data": "01/01/2024", "valor": ""}, {"data": "01/02/2024", "valor": "2.5"}]
    assert len(sgs_para_dataframe(registros, 433)) == 1


def test_diaria_vira_mensal_com_ultimo_valor_do_mes():
    registros = [
        {"data": "02/01/2024", "valor": "11.75"},
        {"data": "31/01/2024", "valor": "11.25"},  # mudou no fim do mês: este é o que vale
        {"data": "01/02/2024", "valor": "11.25"},
    ]
    mensal = diaria_para_mensal(sgs_para_dataframe(registros, 432))
    assert mensal["data"].tolist() == [pd.Timestamp("2024-01-01"), pd.Timestamp("2024-02-01")]
    assert mensal["valor"].tolist() == [11.25, 11.25]


def test_periodos_respeitam_limite_de_10_anos():
    blocos = periodos_de_ate_10_anos(date(2015, 1, 1), date(2026, 11, 8))
    assert blocos == [(date(2015, 1, 1), date(2024, 12, 31)), (date(2025, 1, 1), date(2026, 11, 8))]


def test_remove_mes_corrente_incompleto():
    df = pd.DataFrame({"data": pd.to_datetime(["2026-10-01", "2026-11-01"]), "valor": [13.75, 13.75]})
    assert remover_mes_incompleto(df, date(2026, 11, 8))["data"].tolist() == [pd.Timestamp("2026-10-01")]


def test_pix_usa_mes_da_coluna_anomes_e_tira_mes_corrente():
    # A API devolve vários meses numa resposta só: o mês de cada linha é o AnoMes, não o mês pedido.
    registros = [
        {"AnoMes": 202209, "NATUREZA": "B2B", "VALOR": 10.0, "QUANTIDADE": 1},
        {"AnoMes": 202610, "NATUREZA": "P2P", "VALOR": 20.0, "QUANTIDADE": 2},
        {"AnoMes": 202611, "NATUREZA": "P2P", "VALOR": 5.0, "QUANTIDADE": 1},  # mês corrente: sai
    ]
    df = pix_para_dataframe(registros, date(2026, 11, 8))
    assert df["ano_mes"].tolist() == ["202209", "202610"]
    assert df["data"].tolist() == [pd.Timestamp("2022-09-01"), pd.Timestamp("2026-10-01")]


def test_resumo_pix_soma_e_calcula_participacao():
    pix = pd.DataFrame([
        {"ano_mes": "202401", "NATUREZA": "B2B", "VALOR": 60.0, "QUANTIDADE": 2},
        {"ano_mes": "202401", "NATUREZA": "B2B", "VALOR": 15.0, "QUANTIDADE": 1},
        {"ano_mes": "202401", "NATUREZA": "P2P", "VALOR": 25.0, "QUANTIDADE": 5},
    ])
    r = resumir_pix(pix).set_index("natureza")
    assert r.loc["B2B", "valor_reais"] == 75.0
    assert r.loc["B2B", "quantidade"] == 3
    assert r.loc["B2B", "participacao_valor"] == 0.75
    assert r.loc["P2P", "participacao_valor"] == 0.25


def test_para_se_a_api_renomear_uma_coluna():
    # Sem a validação, isso viraria uma tabela vazia sem nenhum erro.
    with pytest.raises(ValueError, match="valor"):
        sgs_para_dataframe([{"data": "01/01/2024", "VLR": "1.32"}], 21083)


def test_para_se_a_api_nao_devolver_nada():
    with pytest.raises(ValueError, match="nenhum registro"):
        validar_colunas([], ["AnoMes"], "Pix")


def test_encontra_mes_faltando_no_meio_da_serie():
    datas = pd.Series(pd.to_datetime(["2024-01-01", "2024-02-01", "2024-04-01"]))
    assert meses_faltando(datas) == ["2024-03"]
    completas = pd.Series(pd.to_datetime(["2024-01-01", "2024-02-01", "2024-02-01"]))  # repetidas: Pix tem várias linhas por mês
    assert meses_faltando(completas) == []


class RespostaFalsa:
    """Imita uma resposta HTTP, sem acessar a internet."""

    def __init__(self, texto: str, status: int = 200, tipo: str = "text/html"):
        self.text, self.content, self.status_code = texto, texto.encode(), status
        self.headers = {"Content-Type": tipo}

    def raise_for_status(self):
        pass

    def json(self):
        import json
        return json.loads(self.text)


def test_erro_mostra_o_que_a_api_devolveu_quando_nao_e_json(monkeypatch):
    # Caso real da 1ª execução no GitHub Actions: HTTP 200, mas uma página HTML no lugar do JSON.
    monkeypatch.setattr("coletar_dados.requests.get", lambda *a, **k: RespostaFalsa("<html>Acesso negado</html>"))
    with pytest.raises(RuntimeError, match="não é JSON.*HTTP 200.*text/html.*Acesso negado"):
        buscar_json("https://exemplo", {}, tentativas=1)


def test_requisicao_se_identifica_com_user_agent_do_projeto(monkeypatch):
    enviados = {}

    def get_falso(url, params=None, timeout=None, headers=None):
        enviados.update(headers or {})
        return RespostaFalsa("[]", tipo="application/json")

    monkeypatch.setattr("coletar_dados.requests.get", get_falso)
    assert buscar_json("https://exemplo", {}) == []
    assert enviados["User-Agent"].startswith("bcb-credito-pagamentos/")


# --- Pix em blocos de meses (dez/2026: o download único de ~200 MB passou a dar 504 Gateway Time-out) ---

from coletar_dados import baixar_pix, blocos_de_meses, parametros_bloco_pix  # noqa: E402


def test_blocos_de_meses_cobrem_o_periodo_sem_buracos_nem_repeticao():
    blocos = blocos_de_meses((2020, 11), (2026, 12), 6)
    assert blocos[0] == (202011, 202104)
    assert blocos[1] == (202105, 202110)
    assert blocos[-1] == (202611, 202612)
    meses = [a * 100 + m for a in range(2020, 2027) for m in range(1, 13) if 202011 <= a * 100 + m <= 202612]
    cobertos = []
    for ini, fim in blocos:
        cobertos += [x for x in meses if ini <= x <= fim]
    assert cobertos == meses  # cada mês exatamente uma vez, em ordem


def test_bloco_que_vira_o_ano_e_bloco_final_curto():
    assert blocos_de_meses((2024, 10), (2025, 1), 6) == [(202410, 202501)]
    assert blocos_de_meses((2024, 1), (2024, 1), 6) == [(202401, 202401)]


def test_parametros_usam_database_no_inicio_do_bloco():
    p = parametros_bloco_pix(202305, 202310)
    assert p["@Database"] == "'202305'"
    assert p["$filter"] == "AnoMes ge 202305 and AnoMes le 202310"


def _api_falsa(pedidos, falhas=None):
    """Imita a API do Pix: devolve 2 linhas por mês do filtro (só até out/2026, como se nov/dez não existissem)."""
    falhas = falhas if falhas is not None else {}

    def get_falso(url, params=None, timeout=None, headers=None):
        import json
        import re
        from urllib.parse import parse_qs
        params = {k: v[0] for k, v in parse_qs(params).items()}  # chega como texto, igual à API real
        pedidos.append(params)
        ini, fim = map(int, re.findall(r"\d{6}", params["$filter"]))
        if falhas.get(ini, 0) > 0:
            falhas[ini] -= 1
            raise __import__("requests").ConnectionError("504 Gateway Time-out")
        linhas = [{"AnoMes": m, "VALOR": 1.0, "QUANTIDADE": 1}
                  for m in range(ini, fim + 1) if 1 <= m % 100 <= 12 and m <= 202610 for _ in range(2)]
        return RespostaFalsa(json.dumps({"value": linhas}), tipo="application/json")
    return get_falso


def test_baixar_pix_junta_os_blocos(monkeypatch):
    pedidos = []
    monkeypatch.setattr("coletar_dados.requests.get", _api_falsa(pedidos))
    registros = baixar_pix(date(2026, 12, 1))
    assert len(pedidos) == 13                      # nov/2020 a dez/2026 em blocos de 6 meses
    meses = sorted({r["AnoMes"] for r in registros})
    assert meses[0] == 202011 and meses[-1] == 202610 and len(meses) == 72
    assert len(registros) == 72 * 2               # nada repetido nem perdido


def test_baixar_pix_tenta_de_novo_quando_o_servidor_falha(monkeypatch):
    pedidos = []
    monkeypatch.setattr("coletar_dados.requests.get", _api_falsa(pedidos, falhas={202305: 2}))
    monkeypatch.setattr("coletar_dados.time.sleep", lambda s: None)  # não esperar de verdade no teste
    registros = baixar_pix(date(2026, 12, 1))
    assert len({r["AnoMes"] for r in registros}) == 72
    assert len(pedidos) == 13 + 2                  # o bloco de mai/2023 precisou de 3 tentativas


def test_baixar_pix_desiste_depois_de_4_tentativas(monkeypatch):
    pedidos = []
    monkeypatch.setattr("coletar_dados.requests.get", _api_falsa(pedidos, falhas={202011: 10}))
    monkeypatch.setattr("coletar_dados.time.sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="504"):
        baixar_pix(date(2026, 12, 1))
    assert len(pedidos) == 4


def test_baixar_pix_recusa_mes_fora_do_bloco(monkeypatch):
    import json

    def get_errado(url, params=None, timeout=None, headers=None):
        return RespostaFalsa(json.dumps({"value": [{"AnoMes": 201901, "VALOR": 1.0, "QUANTIDADE": 1}]}), tipo="application/json")
    monkeypatch.setattr("coletar_dados.requests.get", get_errado)
    with pytest.raises(RuntimeError, match="fora do esperado"):
        baixar_pix(date(2021, 1, 1))


def test_url_do_pix_usa_por_cento_20_e_nao_mais():
    # dez/2026: com "+" no lugar do espaço, a API do BCB respondeu 400 (Bad Request) no GitHub Actions
    import requests

    from coletar_dados import URL_PIX, montar_consulta

    url = requests.Request("GET", URL_PIX, params=montar_consulta(parametros_bloco_pix(202011, 202104))).prepare().url
    assert "AnoMes%20ge%20202011%20and%20AnoMes%20le%20202104" in url
    assert "+" not in url.split("?", 1)[1]


def test_url_do_sgs_continua_igual():
    import requests

    from coletar_dados import URL_SGS, montar_consulta

    params = {"formato": "json", "dataInicial": "01/01/2015", "dataFinal": "31/12/2024"}
    antes = requests.Request("GET", URL_SGS.format(codigo=432), params=params).prepare().url
    depois = requests.Request("GET", URL_SGS.format(codigo=432), params=montar_consulta(params)).prepare().url
    assert antes == depois
