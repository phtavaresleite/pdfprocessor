"""
montar_pacote.py
────────────────────────────────────────────────────────────
Monta o pacote portátil "Processador DP" para Windows.

Execute este script UMA VEZ em qualquer máquina com Python e
acesso à internet (ex.: computador pessoal, notebook).

O que ele faz:
  1. Baixa o Python Embeddable (portátil, sem instalação)
  2. Baixa o pip
  3. Instala pypdf e pdfplumber dentro do pacote
  4. Copia o script principal
  5. Cria o arquivo "INICIAR.bat" para rodar com duplo clique
  6. Compacta tudo num ZIP pronto para distribuir

Resultado: ProcessadorDP_portatil.zip
  → Descompacte em qualquer pasta do Windows
  → Dê duplo clique em INICIAR.bat
  → Pronto. Sem instalar nada, sem precisar de admin.
"""

import os
import sys
import shutil
import urllib.request
import zipfile
import subprocess
import textwrap
from pathlib import Path

# ── Configurações ──────────────────────────────────────────
PYTHON_VERSION   = "3.12.9"
PYTHON_ZIP_URL   = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-amd64.zip"
GET_PIP_URL      = "https://bootstrap.pypa.io/get-pip.py"
TCLTK_URL        = "https://github.com/zoofIO/tcltk-windows/releases/download/v3.4/tcltk-3.4-win64.zip"
PACOTE_DIR       = Path("ProcessadorDP_portatil")
PYTHON_DIR       = PACOTE_DIR / "python"
SCRIPT_ORIGEM    = Path(__file__).parent / "processador_dp.py"
LIBS             = ["pypdf", "pdfplumber"]

# ──────────────────────────────────────────────────────────
def baixar(url: str, destino: Path, descricao: str):
    print(f"  Baixando {descricao}…", end=" ", flush=True)
    urllib.request.urlretrieve(url, destino)
    print("OK")


def extrair_zip(arquivo: Path, pasta: Path):
    print(f"  Extraindo {arquivo.name}…", end=" ", flush=True)
    with zipfile.ZipFile(arquivo, "r") as z:
        z.extractall(pasta)
    print("OK")


def habilitar_pip_no_embeddable(python_dir: Path):
    """
    O Python embeddable ignora pacotes externos por padrão.
    Precisamos editar o arquivo pythonXX._pth para incluir
    a pasta Lib/site-packages.
    """
    pth_files = list(python_dir.glob("python*._pth"))
    if not pth_files:
        print("  [AVISO] Arquivo ._pth não encontrado — pip pode não funcionar.")
        return
    pth = pth_files[0]
    conteudo = pth.read_text(encoding="utf-8")
    if "import site" in conteudo:
        conteudo = conteudo.replace("#import site", "import site")
    else:
        conteudo += "\nimport site\n"
    pth.write_text(conteudo, encoding="utf-8")
    print(f"  Habilitado site-packages em {pth.name}")


def instalar_tcltk(python_dir: Path):
    zip_path = PACOTE_DIR / "tcltk.zip"
    baixar(TCLTK_URL, zip_path, "tcltk (Tkinter)")
    print(f"  Extraindo Tcl/Tk…", end=" ", flush=True)
    with zipfile.ZipFile(zip_path, "r") as z:
        z.extractall(python_dir)
    print("OK")
    zip_path.unlink()
    tcl_src = python_dir / "tcl"
    tcl_dst = python_dir / "tcltk"
    if tcl_src.exists() and not tcl_dst.exists():
        tcl_src.rename(tcl_dst)


def instalar_pip(python_dir: Path):
    get_pip = python_dir / "get-pip.py"
    baixar(GET_PIP_URL, get_pip, "get-pip.py")
    python_exe = python_dir / "python.exe"
    print("  Instalando pip…", end=" ", flush=True)
    subprocess.run(
        [str(python_exe), str(get_pip),
         "--no-warn-script-location", "--quiet"],
        check=True
    )
    print("OK")
    get_pip.unlink(missing_ok=True)


def instalar_libs(python_dir: Path, libs: list[str]):
    python_exe = python_dir / "python.exe"
    pip_exe    = python_dir / "Scripts" / "pip.exe"
    for lib in libs:
        print(f"  Instalando {lib}…", end=" ", flush=True)
        subprocess.run(
            [
                str(pip_exe), "install", lib,
                "--target", str(python_dir / "Lib" / "site-packages"),
                "--no-warn-script-location",
                "--quiet"
            ],
            check=True
        )
        print("OK")


def criar_bat(pacote_dir: Path):
    bat = textwrap.dedent("""\
        @echo off
        setlocal
        set TCL_LIBRARY=%~dp0python\\tcltk\\tcl8.6
        set TK_LIBRARY=%~dp0python\\tcltk\\tk8.6
        cd /d "%~dp0"
        start "" python\\python.exe processador_dp.py
    """)
    (pacote_dir / "INICIAR.bat").write_text(bat, encoding="utf-8")
    print("  Arquivo INICIAR.bat criado.")


def criar_leiame(pacote_dir: Path):
    txt = textwrap.dedent("""\
        ╔══════════════════════════════════════════════════════╗
        ║     Processador DP — Holerites & Espelho de Ponto    ║
        ╚══════════════════════════════════════════════════════╝

        COMO USAR
        ─────────
        1. Descompacte esta pasta em qualquer local (Desktop,
           Documentos, Pen Drive — onde preferir).

        2. Dê duplo clique em  INICIAR.bat

        3. Na janela que abrir:
           • Selecione o PDF de Holerites
           • Selecione o PDF de Espelho de Ponto
           • Cole a lista de nomes (um por linha)
           • Clique em "Processar e Gerar PDF"
           • Escolha onde salvar o PDF final

        OBSERVAÇÕES
        ───────────
        • Não é necessário instalar nada.
        • Não é necessário permissão de administrador.
        • Os logs são salvos em  logs.txt  (mesma pasta).
        • Funciona em Windows 10 e 11 (64 bits).

        SUPORTE
        ───────
        Em caso de erro, envie o arquivo logs.txt para o TI.
    """)
    (pacote_dir / "LEIA-ME.txt").write_text(txt, encoding="utf-8")
    print("  LEIA-ME.txt criado.")


def compactar(pacote_dir: Path) -> Path:
    zip_path = Path(f"{pacote_dir.name}.zip")
    print(f"  Compactando em {zip_path}…", end=" ", flush=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for arq in pacote_dir.rglob("*"):
            z.write(arq, arq.relative_to(pacote_dir.parent))
    print("OK")
    return zip_path


# ── Fluxo principal ────────────────────────────────────────
def main():
    print("\n🚀 Montando pacote portátil ProcessadorDP\n")

    # Limpa execução anterior
    if PACOTE_DIR.exists():
        print(f"  Removendo pasta anterior '{PACOTE_DIR}'…")
        shutil.rmtree(PACOTE_DIR)

    PYTHON_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Python embeddable
    print("\n[1/5] Python portátil")
    py_zip = PACOTE_DIR / "python_embed.zip"
    baixar(PYTHON_ZIP_URL, py_zip, f"Python {PYTHON_VERSION} embeddable")
    extrair_zip(py_zip, PYTHON_DIR)
    py_zip.unlink()

    # 2. Habilitar site-packages
    print("\n[2/6] Configurando ambiente")
    habilitar_pip_no_embeddable(PYTHON_DIR)

    # 3. Tcl/Tk para Tkinter
    print("\n[3/6] Tcl/Tk (Tkinter)")
    instalar_tcltk(PYTHON_DIR)

    # 4. pip
    print("\n[4/6] pip")
    instalar_pip(PYTHON_DIR)

    # 5. Bibliotecas
    print("\n[5/6] Bibliotecas")
    instalar_libs(PYTHON_DIR, LIBS)

    # 6. Arquivos do aplicativo
    print("\n[6/6] Arquivos do aplicativo")
    if not SCRIPT_ORIGEM.exists():
        print(f"  [ERRO] '{SCRIPT_ORIGEM}' não encontrado.")
        print("  Certifique-se de que processador_dp.py está na mesma pasta.")
        sys.exit(1)
    shutil.copy(SCRIPT_ORIGEM, PACOTE_DIR / "processador_dp.py")
    print(f"  processador_dp.py copiado.")
    criar_bat(PACOTE_DIR)
    criar_leiame(PACOTE_DIR)

    # Compactar
    print("\n📦 Compactando pacote final")
    zip_final = compactar(PACOTE_DIR)

    print(f"""
✅ Concluído!

   Arquivo gerado: {zip_final.resolve()}
   Tamanho:        {zip_final.stat().st_size / 1_048_576:.1f} MB

Como distribuir:
   1. Envie o ZIP por e-mail ou pen drive
   2. Destinatário descompacta em qualquer pasta
   3. Dá duplo clique em INICIAR.bat — sem instalar nada
""")


if __name__ == "__main__":
    main()
