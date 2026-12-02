# Crédito e pagamentos das empresas no Brasil

[![Testes](https://github.com/Ig0rMendes/bcb-credito-pagamentos/actions/workflows/testes.yml/badge.svg)](https://github.com/Ig0rMendes/bcb-credito-pagamentos/actions/workflows/testes.yml)
[![Pipeline mensal](https://github.com/Ig0rMendes/bcb-credito-pagamentos/actions/workflows/pipeline_mensal.yml/badge.svg)](https://github.com/Ig0rMendes/bcb-credito-pagamentos/actions/workflows/pipeline_mensal.yml)

> **Pergunta de negócio:** como os juros afetam a inadimplência das empresas, e como o Pix está mudando a forma como elas pagam?

Pipeline de dados de ponta a ponta com dados públicos do Banco Central: coleta automática em **Python**, camadas bronze, silver e gold em **SQL no Databricks**, atualização mensal pelo **GitHub Actions** e painel em **Power BI**. Resultado: o juro real funciona como **alerta antecipado** de alta da inadimplência das empresas (acertou a direção em 72% dos meses de alerta), e o Pix entre empresas já é **mais da metade** do valor do Pix.

**Tecnologias:** Python (pandas, requests, statsmodels) · SQL · Databricks (Unity Catalog, Delta) · DuckDB · pytest · GitHub Actions · Power BI (DAX, modelo estrela, PBIP)

![Painel no Power BI: visão geral, filtro por natureza, juros → inadimplência, Pix e recomendações](docs/img/painel_demo.gif)

*Painel em Power BI, 20 segundos. Dados da coleta de 20/11/2026.*

## Arquitetura

```mermaid
flowchart LR
    A["APIs do Banco Central<br/>SGS, Pix, Focus"] --> B["GitHub Actions<br/>todo dia 28"]
    B --> C["Python<br/>coleta, validação<br/>e testes"]
    C --> D["Databricks<br/>bronze → silver → gold<br/>em SQL, com checagens"]
    C --> F["Análise estatística<br/>Python"]
    D --> E["Power BI<br/>painel com 4 páginas"]
```

Se uma checagem de qualidade falha, o Databricks para antes de reconstruir as tabelas, e o painel continua com os dados do mês anterior, que estavam certos.

## Principais resultados

Dados do Banco Central, coleta de 20/11/2026. **Inadimplência PJ** = percentual da carteira de crédito a empresas com atraso acima de 90 dias.

- **O juro chega à inadimplência com atraso de meses.** A ligação é mais forte com o juro real de **4 a 8 meses antes** (pico em 6 meses, correlação de 0,83). Cada +1 ponto na variação do juro real acompanha +0,11 ponto na variação da inadimplência.
- **Serve como alerta, não como previsão de quanto.** Quando o juro real estava mais alto que um ano antes, a inadimplência subiu nos 6 meses seguintes em **72%** dos meses, contra 27% sem o alerta. Para prever o tamanho da mudança, os modelos quase não superam o palpite "vai ficar igual".
- **O Pix virou meio de pagamento entre empresas.** O B2B (empresa paga empresa) passou de **35,10%** para **51,82%** do valor do Pix entre out/21 e out/26. No Pix com empresas, o QR Code subiu de 2,6% para 13,8% do valor.

Análise completa, com controles, validação fora da amostra e limitações: [`docs/analise_estatistica.md`](docs/analise_estatistica.md).

## Recomendações

1. **Usar o juro real como alerta antecipado de risco de crédito PJ:** quando ele sobe em relação a um ano antes, apertar a análise de crédito para empresas nos meses seguintes.
2. **Não usar o modelo para provisionar valores:** o ganho sobre a previsão ingênua é pequeno e muda conforme o período testado.
3. **Combinar o sinal com dados próprios da carteira** (setor, porte, garantias): o dado do Banco Central é público, então a vantagem de uma instituição está no cruzamento com o que só ela tem.
4. **Priorizar soluções de Pix para empresas** (cobrança, QR Code, conciliação), que já concentram a maior parte do valor.

## Desafios e como resolvi

| Problema | Solução |
|---|---|
| A versão gratuita do Databricks não acessa as APIs do Banco Central | A coleta roda no GitHub Actions, que envia os arquivos ao Databricks; um workflow de teste confirmou o acesso antes |
| A API do Pix repetia meses: o parâmetro de data significa "a partir de", não "só este mês" | Descobri conferindo o JSON bruto guardado em `data/raw/`; o script passou a usar o mês de cada linha |
| O download do Pix (~200 MB) passou a dar erro 504 (servidor do BCB lento) | Download em 13 blocos de 6 meses, com novas tentativas; testado contra o download completo: mesmas linhas, valores e quantidades |
| A API do BCB recusava (erro 400) filtros com espaço escrito como `+` | As consultas passaram a escrever espaço como `%20`, com teste automático da URL montada |
| Como garantir que o SQL do Databricks está certo? | Um "gabarito" recalculado em pandas a cada coleta; o SQL compara e **para com erro** se algo não bater |
| Séries mensais sobrepostas fazem uma correlação alta parecer mais sólida do que é | Tamanho efetivo da amostra, bootstrap de blocos e validação fora da amostra; o README diz o que o modelo **não** consegue fazer |
| Painel lento e pesado (13,95 MB) | Modelo estrela sobre tabelas já agregadas: 0,22 MB e carga de ~70 s para ~10 s ([medições](docs/performance.md)) |

## Como rodar

Requisitos: Python 3.12 e, para a parte de nuvem, uma conta Databricks (a versão gratuita serve).

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt

pytest                             # testes (não precisam de internet)
python src/coletar_dados.py        # coleta do SGS e do Pix (~15 min, precisa de internet)
python src/coletar_controles.py    # séries de controle: IBC-Br, desemprego, Focus
python src/analise_estatistica.py  # gera docs/analise_estatistica.md
```

**Databricks:** rode `sql/01_estrutura.sql`, envie `series_sgs_longo.csv`, `pix_detalhado.parquet` e `gabarito.csv` (de `data/processed/`) para o volume `workspace.bcb.landing` e rode os arquivos `sql/02` a `sql/06` em ordem. Para a automação mensal, crie os secrets `DATABRICKS_HOST` e `DATABRICKS_TOKEN` no GitHub.

**Power BI:** abra `powerbi/v3_terminal.pbip` no Power BI Desktop. Os dados ficam fora do Git, então o painel abre vazio até você conectar no seu Databricks (Home → Transform data → Data source settings). O GIF e as [capturas das páginas](docs/img/) mostram o resultado.

## Estrutura

```
src/                 coleta, gabarito das checagens, séries de controle e análise estatística
sql/                 SQL do Databricks, na ordem de execução (estrutura → bronze → silver → gold → checagens)
tests/               testes automatizados, incluindo o SQL rodado localmente com DuckDB
powerbi/             painel (v3_terminal.pbip), cópia de segurança da v2 e tema
docs/                análise estatística, decisões técnicas, performance e imagens
data/                dados brutos da API (auditoria) e tabelas tratadas
.github/workflows/   testes a cada envio e pipeline mensal
```

Por que cada escolha foi feita (tratamento dos dados, camadas, automação, painel): [`docs/decisoes.md`](docs/decisoes.md).

## Limitações e próximos passos

- **Correlação não prova causa:** juros e inadimplência respondem juntos ao ciclo econômico. Sem 2020 e 2021, o efeito estimado fica perto de zero.
- **Pouca história:** cerca de 10 anos de dados, com poucos ciclos completos de juros.
- **Pix só por dentro:** a análise mostra a composição do Pix, mas não compara com TED, boleto ou cartão.
- **Próximos passos:** cruzar o sinal com dados de uma carteira real, comparar o Pix com outros meios de pagamento e publicar o painel com atualização agendada.

## English summary

End-to-end data pipeline on Brazilian Central Bank open data: Python ingestion, SQL medallion layers on Databricks with automated data-quality gates, monthly orchestration with GitHub Actions, and a Power BI dashboard. Main finding: the real interest rate works as an early warning for corporate loan delinquency (direction right in 72% of alert months), but not as a forecast of its size; business-to-business payments are now over half of Pix value.

## Contato

Igor Mendes · [GitHub](https://github.com/Ig0rMendes)
