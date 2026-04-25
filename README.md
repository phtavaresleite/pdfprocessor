# Processador DP — Holerites & Espelho de Ponto

Gera um **PDF consolidado** contendo o espelho de ponto (1 página) e o holerite (2 páginas duplicadas) de cada funcionário, a partir de arquivos PDF do departamento pessoal.

## Requisitos

- Python 3.12+
- [pypdf](https://pypi.org/project/pypdf/)
- [pdfplumber](https://pypi.org/project/pdfplumber/)
- Tkinter (incluso no Python padrão)

## Instalação

```bash
pip install pypdf pdfplumber
```

## Uso

```bash
python processador_dp.py
```

1. Selecione o **PDF de Holerites**
2. Selecione o **PDF de Espelho de Ponto**
3. Digite os **nomes dos funcionários** (um por linha)
4. Clique em **Processar e Gerar PDF**
5. Escolha o local para salvar o arquivo final

## Como funciona

1. **Indexação**: Lê página por página dos PDFs de entrada, extraindo a primeira linha de texto de cada página como chave de identificação.
2. **Busca flexível**: Normaliza os nomes (lowercase, sem acentos) e realiza busca exata ou parcial.
3. **Processamento paralelo**: Até 2 workers processam simultaneamente, otimizando o tempo para grandes volumes.
4. **Consolidação**: Monta um novo PDF mesclando ponto + holerites na ordem da lista fornecida.

## Arquivos

| Arquivo | Descrição |
|---------|-----------|
| `processador_dp.py` | Script principal com interface gráfica |
| `montar_pacote.py` | Script para gerar versão portátil (Windows) |
| `logs.txt` | Log de execução |

## Montar pacote portátil (Windows)

Execute o script `montar_pacote.py` para gerar um ZIP portátil com Python embutido — não requer instalação nem permissões de administrador.

```bash
python montar_pacote.py
```

Resultado: `ProcessadorDP_portatil.zip`

- Descompacte em qualquer pasta do Windows
- Dê duplo clique em `INICIAR.bat`