# Sistema de Recomendação de Filmes (MovieLens + FastAPI + Docker)

API de recomendação construída com **FastAPI**, modelo **híbrido** (filtragem colaborativa + baseada em conteúdo)
sobre o dataset **MovieLens (ml-latest-small: ~100 mil avaliações, 610 usuários, ~9,7 mil filmes)** e
containerizada com **Docker**.

## Sumário
1. [Execução rápida](#1-execução-rápida)
2. [Como configurar e executar](#2-como-configurar-e-executar)
3. [Endpoints](#3-endpoints)
4. [Modelo de recomendação](#4-modelo-de-recomendação)
5. [Decisões de design](#5-decisões-de-design)
6. [Testes](#6-testes)
7. [Estrutura do projeto](#7-estrutura-do-projeto)
8. [Limitações e melhorias futuras](#8-limitações-e-melhorias-futuras)

## 1. Execução rápida
```bash
docker compose up --build
# abra http://localhost:8000/docs  (Swagger UI)
```

## 2. Como configurar e executar

### Opção A — Docker (recomendado)
Pré-requisito: Docker + Docker Compose.
```bash
git clone <URL-DO-REPOSITORIO> && cd <PASTA>
docker compose up --build          
docker compose --profile test run --rm tests   
docker compose down                
docker compose down -v             
```
O dataset oficial **MovieLens ml-latest-small** já está incluído em `data/ml-latest-small`, portanto o build e a primeira execução não dependem de download externo. A pasta `data/sample` é mantida somente para os testes automatizados e como fallback caso a base oficial não esteja disponível.

### Opção B — Local (sem Docker)
Pré-requisito: Python 3.12+.
```bash
./scripts/setup.sh     
./scripts/run.sh       
./scripts/test.sh     
```
(No Windows, rode os comandos manualmente: `python -m venv .venv`, ative, `pip install -r requirements-dev.txt`,
`python -m scripts.download_data`, `uvicorn app.main:app --reload`.)

### Variáveis de ambiente
| Variável | Padrão | Descrição |
|---|---|---|
| `DATABASE_URL` | `sqlite:///storage/recsys.db` | Qualquer URL do SQLAlchemy |
| `DATA_DIR` | `data/ml-latest-small` | Pasta com `movies.csv` e `ratings.csv` |
| `ALPHA` | `0.7` | Peso da filtragem colaborativa no híbrido |
| `POPULARITY_WEIGHT` | `0.15` | Peso do prior de popularidade |
| `SHRINK` | `1.0` | Encolhimento do score colaborativo |

Na primeira execução o banco é populado com o MovieLens oficial incluído em `data/ml-latest-small`; depois disso os dados persistem.

## 3. Endpoints
Documentação interativa: **`/docs`** (Swagger UI) e **`/redoc`**.

| Método | Rota | Descrição |
|---|---|---|
| POST | `/users` | **Adicionar usuário** (com gêneros favoritos opcionais) |
| GET | `/users/{id}` | Consultar usuário |
| PUT | `/users/{id}/preferences` | **Atualizar preferências** (gêneros favoritos) |
| POST | `/users/{id}/ratings` | Avaliar filme (cria/atualiza nota 0.5–5.0) |
| GET | `/users/{id}/ratings` | Listar avaliações |
| GET | `/users/{id}/recommendations?n=10&alpha=0.7` | **Obter recomendações** |
| POST | `/movies` | **Adicionar item (filme)** |
| GET | `/movies?search=matrix` | Buscar filmes |
| GET | `/movies/{id}` | Consultar filme |
| GET | `/movies/{id}/similar` | Filmes parecidos |
| GET | `/movies/popular` | Mais bem avaliados (média bayesiana) |
| GET | `/genres` | Gêneros válidos |
| POST | `/model/retrain` | Re-treina o modelo manualmente |
| GET | `/health` | Status |

### Exemplo de uso
```bash
# 1) criar usuário com preferências
curl -X POST localhost:8000/users -H 'content-type: application/json' \
  -d '{"name":"Maria","favorite_genres":["Sci-Fi","Action"]}'
# 2) recomendações imediatas (cold start por conteúdo)
curl "localhost:8000/users/611/recommendations?n=5"
# 3) avaliar filmes (encontre ids com GET /movies?search=...)
curl -X POST localhost:8000/users/611/ratings -H 'content-type: application/json' \
  -d '{"movie_id": 1, "rating": 5}'
# 4) recomendações agora usam o modelo híbrido completo
curl "localhost:8000/users/611/recommendations?n=5"
# 5) mudar preferências
curl -X PUT localhost:8000/users/611/preferences -H 'content-type: application/json' \
  -d '{"favorite_genres":["Comedy"]}'
```
Cada item recomendado traz `score`, `cf_score`, `content_score` e `popularity_score`, o que torna a
recomendação **explicável**. O campo `strategy` indica qual estratégia foi usada.

## 4. Modelo de recomendação
Modelo **híbrido** implementado em `app/recommender.py` (numpy/scipy/scikit-learn):

```
score(j) = α · CF(j) + (1 − α) · CONTEÚDO(j) + β · POPULARIDADE(j)
```

1. **Filtragem colaborativa item-item (cosseno ajustado).** Cada filme é um vetor de avaliações
   *centradas na média do usuário* (remove o viés de quem dá notas sempre altas/baixas). A similaridade entre filmes
   é o cosseno entre esses vetores. O score de um candidato *j* é a média ponderada das notas centradas que o
   usuário deu a filmes similares a *j*, com *shrinkage* no denominador para não privilegiar filmes com
   poucos vizinhos.
2. **Filtragem baseada em conteúdo.** Cada filme é descrito por **gêneros + década de lançamento**, vetorizados
   com **TF-IDF** (gêneros raros pesam mais). O perfil do usuário é a soma dos vetores dos filmes avaliados,
   ponderada pela nota centrada (filmes de que gostou somam, os que detestou subtraem) mais os **gêneros favoritos**
   declarados.
3. **Popularidade bayesiana.** Média das notas puxada para a média global quando há poucos votos. Funciona como
   prior leve (descarta "achados" com uma única nota 5★) e como desempate.

**Cold start:**
| Situação do usuário | Estratégia (`strategy`) |
|---|---|
| Sem notas e sem gêneros favoritos | `popularity` |
| Sem notas, com gêneros favoritos | `content_cold_start` |
| Com notas | `hybrid` |

Filmes novos (sem nenhuma nota) já podem ser recomendados pelo componente de conteúdo.

## 5. Decisões de design
- **Híbrido em vez de só CF ou só conteúdo:** CF captura gostos que os gêneros não explicam, mas falha com usuários/filmes novos;
  conteúdo resolve o *cold start*. O híbrido cobre os dois casos e `alpha` é ajustável por requisição.
- **Similaridade sob demanda:** a matriz item×item completa teria ~9,7k² valores (centenas de MB). Calculamos apenas
  `filmes avaliados pelo usuário × catálogo`. Resultado: treino em < 1 s e recomendação em dezenas de ms.
- **Re-treino preguiçoso:** novas avaliações/filmes marcam o modelo como "sujo" e o próximo uso re-treina (leva milissegundos
  nesta escala). As notas do próprio usuário, no entanto, são sempre lidas do banco na hora. A troca do modelo é atômica e protegida por lock.
- **SQLite + SQLAlchemy:** zero configuração para a atividade, persistente via volume Docker. Trocar por PostgreSQL exige só mudar `DATABASE_URL`
  (e adicionar um serviço no `docker-compose.yml`).
- **Camadas separadas:** `recommender.py` (modelo puro, testável sem banco) → `service.py` (banco↔modelo) → `routes.py` (HTTP).
- **Validação forte (Pydantic):** notas 0.5–5.0 em passos de 0.5, gêneros validados contra o catálogo, `n` e `alpha` com limites.
- **Docker multi-stage:** estágios `base`, `test` e `runtime` (usuário não-root, `HEALTHCHECK`, volume para o banco).
- **Dados de teste:** `data/sample` contém um mini-dataset sintético com 3 perfis de gosto, usado pelos testes para rodarem rapidamente e sem depender da base completa.

## 6. Testes
```bash
./scripts/test.sh                                   # local
docker compose --profile test run --rm tests        # no container
```
- `tests/test_recommender.py` — **unitários** do modelo: recomendações coerentes com o gosto, `exclude_seen`, cold start, `alpha`, similares, validação de gêneros.
- `tests/test_api.py` — **integração** (API + banco + modelo): criar usuário/filme, avaliar, atualizar preferências, recomendações, 404/422, Swagger.
- CI no GitHub Actions (`.github/workflows/ci.yml`) roda os testes e o build do Docker a cada push.

### Execução automatizada

Os testes e a construção da imagem Docker são verificados pelo GitHub Actions.

[Consultar resultados no GitHub Actions](https://github.com/luisabroocke/cine-match-api/actions)

## 7. Estrutura do projeto
```
.
├── app/
│   ├── main.py          # cria a app, carrega dados e treina o modelo no startup
│   ├── routes.py        # endpoints
│   ├── schemas.py       # modelos Pydantic (contratos/Swagger)
│   ├── models.py        # tabelas SQLAlchemy
│   ├── database.py      # engine
│   ├── data_loader.py   # importa o MovieLens para o banco
│   ├── recommender.py   # modelo híbrido
│   ├── service.py       # liga banco ↔ modelo, re-treino
│   └── config.py
├── scripts/             # setup.sh, run.sh, test.sh, download_data.py, make_sample_data.py
├── tests/               # unitários e de integração
├── data/ml-latest-small/ # dataset oficial MovieLens (movies, ratings, tags, links)
├── data/sample/         # mini-dataset sintético para testes/fallback
├── Dockerfile  docker-compose.yml
├── requirements.txt  requirements-dev.txt
└── .github/workflows/ci.yml
```

## 8. Limitações e melhorias futuras
- Conteúdo usa só gêneros e década; poderia incluir *tags* do MovieLens (`tags.csv`) e embeddings de texto.
- O re-treino completo a cada mudança não escala para milhões de avaliações (aí: re-treino agendado, ALS/SVD, índice de vizinhos aproximados).
- Sem autenticação; os usuários do MovieLens são anônimos (`user_<id>`).
- Avaliação offline (RMSE, Precision@K, Recall@K com divisão temporal) seria o próximo passo natural.

## Dataset incluído

O repositório contém a versão oficial **MovieLens ml-latest-small**, distribuída pelo GroupLens Research:
- `movies.csv`: 9.742 filmes;
- `ratings.csv`: 100.836 avaliações;
- 610 usuários;
- `tags.csv` e `links.csv` também são preservados na pasta.

A aplicação lê `data/ml-latest-small` por padrão. A pasta `data/sample` é separada e destinada aos testes automatizados.

## Dataset
[MovieLens](https://grouplens.org/datasets/movielens/) — F. Maxwell Harper e Joseph A. Konstan (2015). *The MovieLens Datasets: History and Context.*
ACM TiiS 5(4). Uso para fins educacionais/pesquisa; consulte a licença no site do GroupLens.
