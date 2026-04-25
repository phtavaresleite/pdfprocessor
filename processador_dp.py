"""
Processador de PDFs — Departamento Pessoal
Holerites + Espelho de Ponto → PDF Consolidado por Funcionário
"""

import os
import re
import unicodedata
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from tkinter import (
    Tk, Frame, Label, Button, Text, Scrollbar, filedialog,
    StringVar, messagebox, END, WORD, RIGHT, Y, BOTH, LEFT,
    ttk, N, S, E, W
)
from tkinter import ttk

import pdfplumber
from pypdf import PdfReader, PdfWriter


# ──────────────────────────────────────────────
# Configuração de log
# ──────────────────────────────────────────────
logging.basicConfig(
    filename="logs.txt",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    encoding="utf-8",
)


def log(msg: str, level: str = "info"):
    getattr(logging, level)(msg)


# ──────────────────────────────────────────────
# Utilitários de texto
# ──────────────────────────────────────────────
def normalizar(texto: str) -> str:
    """Lowercase, sem acentos, sem espaços extras."""
    texto = texto.strip().lower()
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"\s+", " ", texto)
    return texto


# ──────────────────────────────────────────────
# Indexação (lazy, página por página)
# ──────────────────────────────────────────────
def indexar_pdf(caminho: str, callback_progresso=None) -> dict[str, int]:
    """
    Retorna {nome_normalizado: numero_pagina (0-based)}.
    Lê uma página por vez para economizar memória.
    """
    indice: dict[str, int] = {}
    try:
        with pdfplumber.open(caminho) as pdf:
            total = len(pdf.pages)
            for i, page in enumerate(pdf.pages):
                try:
                    texto = page.extract_text() or ""
                    # Primeira linha não vazia como chave de nome
                    for linha in texto.splitlines():
                        linha = linha.strip()
                        if linha:
                            chave = normalizar(linha)
                            if chave and chave not in indice:
                                indice[chave] = i
                            break
                except Exception as e:
                    log(f"Erro ao extrair texto página {i+1} de '{caminho}': {e}", "warning")
                if callback_progresso:
                    callback_progresso(i + 1, total)
    except Exception as e:
        log(f"Erro ao abrir PDF '{caminho}': {e}", "error")
        raise
    return indice


# ──────────────────────────────────────────────
# Busca flexível no índice
# ──────────────────────────────────────────────
def buscar_pagina(nome: str, indice: dict[str, int]) -> int | None:
    chave = normalizar(nome)
    # Busca exata
    if chave in indice:
        return indice[chave]
    # Busca parcial (nome contido na chave ou vice‑versa)
    for k, v in indice.items():
        if chave in k or k in chave:
            return v
    return None


# ──────────────────────────────────────────────
# Processamento de um único funcionário
# ──────────────────────────────────────────────
def processar_funcionario(
    nome: str,
    indice_ponto: dict[str, int],
    indice_holerite: dict[str, int],
    caminho_ponto: str,
    caminho_holerite: str,
) -> tuple[str, list | None, str]:
    """
    Retorna (nome, [páginas pypdf], mensagem_erro_ou_ok).
    Abre o reader apenas para as páginas necessárias.
    """
    paginas = []
    erros = []

    # ── Ponto (1 página) ──
    pg_ponto = buscar_pagina(nome, indice_ponto)
    if pg_ponto is None:
        erros.append(f"ponto não encontrado")
    else:
        try:
            reader = PdfReader(caminho_ponto)
            paginas.append(reader.pages[pg_ponto])
        except Exception as e:
            erros.append(f"erro ao ler ponto: {e}")

    # ── Holerite (2 páginas = mesma duplicada) ──
    pg_hol = buscar_pagina(nome, indice_holerite)
    if pg_hol is None:
        erros.append(f"holerite não encontrado")
    else:
        try:
            reader = PdfReader(caminho_holerite)
            paginas.append(reader.pages[pg_hol])
            paginas.append(reader.pages[pg_hol])
        except Exception as e:
            erros.append(f"erro ao ler holerite: {e}")

    if erros:
        msg = f"[AVISO] {nome}: " + "; ".join(erros)
        log(msg, "warning")
        return nome, paginas if paginas else None, msg

    return nome, paginas, f"[OK] {nome}: ponto p.{pg_ponto+1}, holerite p.{pg_hol+1}"


# ──────────────────────────────────────────────
# Orquestrador principal
# ──────────────────────────────────────────────
def gerar_pdf_consolidado(
    caminho_holerite: str,
    caminho_ponto: str,
    nomes: list[str],
    caminho_saida: str,
    callback_log,
    callback_progresso,
):
    """Executa todo o fluxo; chama callbacks para atualizar a GUI."""

    def ui_log(msg):
        log(msg)
        callback_log(msg)

    # ── 1. Indexação ──────────────────────────
    ui_log("Iniciando indexação do espelho de ponto…")
    total_paginas_ponto = 0
    total_paginas_hol = 0

    def prog_ponto(atual, total):
        nonlocal total_paginas_ponto
        total_paginas_ponto = total
        pct = int((atual / total) * 15)  # 0–15%
        callback_progresso(pct)

    def prog_hol(atual, total):
        nonlocal total_paginas_hol
        total_paginas_hol = total
        pct = 15 + int((atual / total) * 15)  # 15–30%
        callback_progresso(pct)

    try:
        indice_ponto = indexar_pdf(caminho_ponto, prog_ponto)
        ui_log(f"Ponto indexado: {len(indice_ponto)} entradas em {total_paginas_ponto} páginas.")

        indice_holerite = indexar_pdf(caminho_holerite, prog_hol)
        ui_log(f"Holerites indexados: {len(indice_holerite)} entradas em {total_paginas_hol} páginas.")
    except Exception as e:
        ui_log(f"[ERRO CRÍTICO] Falha na indexação: {e}")
        return

    # ── 2. Processamento paralelo (max 2 workers) ──
    ui_log(f"Processando {len(nomes)} funcionário(s)…")
    resultados: dict[str, list | None] = {}

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = {
            executor.submit(
                processar_funcionario,
                nome,
                indice_ponto,
                indice_holerite,
                caminho_ponto,
                caminho_holerite,
            ): nome
            for nome in nomes
        }
        concluidos = 0
        for future in as_completed(futures):
            concluidos += 1
            pct = 30 + int((concluidos / len(nomes)) * 70)
            callback_progresso(pct)
            try:
                nome, paginas, msg = future.result()
                ui_log(msg)
                resultados[nome] = paginas
            except Exception as e:
                nome = futures[future]
                ui_log(f"[ERRO] {nome}: {e}")
                resultados[nome] = None

    # ── 3. Escrita sequencial do PDF final ──
    ui_log("Gerando PDF consolidado…")
    writer = PdfWriter()
    escritos = 0
    ignorados = 0

    for nome in nomes:            # mantém ordem original da lista
        paginas = resultados.get(nome)
        if paginas:
            for pg in paginas:
                writer.add_page(pg)
            escritos += 1
        else:
            ignorados += 1

    if escritos == 0:
        ui_log("[ERRO] Nenhuma página foi adicionada ao PDF final.")
        return

    try:
        with open(caminho_saida, "wb") as f:
            writer.write(f)
        ui_log(f"PDF salvo em: {caminho_saida}")
        ui_log(f"Funcionários incluídos: {escritos} | Ignorados: {ignorados}")
    except Exception as e:
        ui_log(f"[ERRO] Falha ao salvar PDF: {e}")

    callback_progresso(100)


# ──────────────────────────────────────────────
# Interface Gráfica
# ──────────────────────────────────────────────
class App(Tk):
    def __init__(self):
        super().__init__()
        self.title("Processador DP — Holerites & Espelho de Ponto")
        self.resizable(True, True)
        self.minsize(680, 560)
        self._construir_ui()

    # ── Construção da UI ──────────────────────
    def _construir_ui(self):
        self.configure(bg="#f0f2f5")
        pad = {"padx": 12, "pady": 6}

        # Título
        Label(
            self, text="📄 Processador de PDFs — Departamento Pessoal",
            font=("Segoe UI", 14, "bold"), bg="#f0f2f5", fg="#1a1a2e"
        ).pack(pady=(16, 4))

        Label(
            self, text="Gera um PDF consolidado com ponto + holerite por funcionário",
            font=("Segoe UI", 9), bg="#f0f2f5", fg="#555"
        ).pack(pady=(0, 10))

        # ── Painel de arquivos ──
        frame_arq = Frame(self, bg="#ffffff", relief="flat", bd=0,
                          highlightthickness=1, highlightbackground="#d0d0d0")
        frame_arq.pack(fill="x", **pad)

        Label(frame_arq, text="Arquivos PDF", font=("Segoe UI", 10, "bold"),
              bg="#ffffff", fg="#333").grid(row=0, column=0, columnspan=3,
                                            sticky=W, padx=10, pady=(10, 4))

        self.var_holerite = StringVar()
        self.var_ponto = StringVar()

        self._campo_arquivo(frame_arq, "PDF de Holerites:", self.var_holerite, 1)
        self._campo_arquivo(frame_arq, "PDF de Espelho de Ponto:", self.var_ponto, 2)

        frame_arq.columnconfigure(1, weight=1)

        # ── Nomes ──
        frame_nomes = Frame(self, bg="#ffffff", relief="flat", bd=0,
                            highlightthickness=1, highlightbackground="#d0d0d0")
        frame_nomes.pack(fill="both", expand=True, **pad)

        Label(frame_nomes, text="Lista de Funcionários (um por linha)",
              font=("Segoe UI", 10, "bold"), bg="#ffffff", fg="#333"
              ).pack(anchor=W, padx=10, pady=(10, 4))

        txt_frame = Frame(frame_nomes, bg="#ffffff")
        txt_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        scroll = Scrollbar(txt_frame)
        scroll.pack(side=RIGHT, fill=Y)

        self.txt_nomes = Text(
            txt_frame, wrap=WORD, yscrollcommand=scroll.set,
            font=("Segoe UI", 10), relief="flat", bd=0,
            bg="#fafafa", fg="#222", insertbackground="#333",
            highlightthickness=1, highlightbackground="#d0d0d0",
            height=8
        )
        self.txt_nomes.pack(fill="both", expand=True)
        scroll.config(command=self.txt_nomes.yview)

        # ── Botão processar ──
        self.btn_processar = Button(
            self, text="▶  Processar e Gerar PDF",
            font=("Segoe UI", 11, "bold"),
            bg="#2563eb", fg="white", activebackground="#1d4ed8",
            relief="flat", cursor="hand2", pady=8,
            command=self._iniciar_processamento
        )
        self.btn_processar.pack(fill="x", padx=12, pady=(4, 4))

        # ── Barra de progresso ──
        frame_prog = Frame(self, bg="#f0f2f5")
        frame_prog.pack(fill="x", padx=12, pady=(0, 4))

        self.progresso = ttk.Progressbar(frame_prog, mode="determinate",
                                          maximum=100, length=400)
        self.progresso.pack(fill="x")

        self.lbl_pct = Label(frame_prog, text="0%", font=("Segoe UI", 8),
                             bg="#f0f2f5", fg="#555")
        self.lbl_pct.pack(anchor=E)

        # ── Log ──
        frame_log = Frame(self, bg="#ffffff", relief="flat", bd=0,
                          highlightthickness=1, highlightbackground="#d0d0d0")
        frame_log.pack(fill="both", expand=True, **pad)

        Label(frame_log, text="Log de Execução", font=("Segoe UI", 10, "bold"),
              bg="#ffffff", fg="#333").pack(anchor=W, padx=10, pady=(8, 2))

        log_scroll = Scrollbar(frame_log)
        log_scroll.pack(side=RIGHT, fill=Y, padx=(0, 6))

        self.txt_log = Text(
            frame_log, wrap=WORD, yscrollcommand=log_scroll.set,
            font=("Courier New", 9), relief="flat", bd=0,
            bg="#1e1e2e", fg="#cdd6f4", state="disabled",
            height=7, padx=6, pady=4
        )
        self.txt_log.pack(fill="both", expand=True, padx=(10, 0), pady=(0, 8))
        log_scroll.config(command=self.txt_log.yview)

    def _campo_arquivo(self, parent, label: str, var: StringVar, row: int):
        Label(parent, text=label, font=("Segoe UI", 9), bg="#ffffff", fg="#444"
              ).grid(row=row, column=0, sticky=W, padx=(10, 4), pady=4)

        entry = Label(parent, textvariable=var, font=("Segoe UI", 9),
                      bg="#f5f5f5", fg="#222", relief="flat", anchor=W,
                      width=50, padx=4,
                      highlightthickness=1, highlightbackground="#ccc")
        entry.grid(row=row, column=1, sticky=W+E, padx=4, pady=4)

        btn = Button(parent, text="Selecionar…", font=("Segoe UI", 9),
                     bg="#e5e7eb", fg="#333", relief="flat", cursor="hand2",
                     command=lambda v=var: self._selecionar_pdf(v))
        btn.grid(row=row, column=2, padx=(4, 10), pady=4)

    # ── Ações ─────────────────────────────────
    def _selecionar_pdf(self, var: StringVar):
        caminho = filedialog.askopenfilename(
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")]
        )
        if caminho:
            var.set(caminho)

    def _iniciar_processamento(self):
        holerite = self.var_holerite.get().strip()
        ponto = self.var_ponto.get().strip()
        nomes_raw = self.txt_nomes.get("1.0", END).strip()

        # Validações
        if not holerite or not os.path.isfile(holerite):
            messagebox.showerror("Erro", "Selecione o PDF de holerites.")
            return
        if not ponto or not os.path.isfile(ponto):
            messagebox.showerror("Erro", "Selecione o PDF de espelho de ponto.")
            return

        nomes = [n.strip() for n in nomes_raw.splitlines() if n.strip()]
        if not nomes:
            messagebox.showerror("Erro", "Informe pelo menos um nome de funcionário.")
            return

        saida = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf")],
            title="Salvar PDF consolidado como…",
        )
        if not saida:
            return

        self.btn_processar.config(state="disabled", text="Processando…")
        self._limpar_log()
        self._set_progresso(0)

        def run():
            try:
                gerar_pdf_consolidado(
                    caminho_holerite=holerite,
                    caminho_ponto=ponto,
                    nomes=nomes,
                    caminho_saida=saida,
                    callback_log=self._append_log,
                    callback_progresso=self._set_progresso,
                )
                self.after(0, lambda: messagebox.showinfo(
                    "Concluído", f"PDF gerado com sucesso!\n{saida}"
                ))
            except Exception as e:
                msg = f"[ERRO INESPERADO] {e}"
                log(msg, "error")
                self._append_log(msg)
            finally:
                self.after(0, lambda: self.btn_processar.config(
                    state="normal", text="▶  Processar e Gerar PDF"
                ))

        threading.Thread(target=run, daemon=True).start()

    # ── Helpers de UI ─────────────────────────
    def _append_log(self, msg: str):
        def _do():
            self.txt_log.config(state="normal")
            self.txt_log.insert(END, msg + "\n")
            self.txt_log.see(END)
            self.txt_log.config(state="disabled")
        self.after(0, _do)

    def _limpar_log(self):
        self.txt_log.config(state="normal")
        self.txt_log.delete("1.0", END)
        self.txt_log.config(state="disabled")

    def _set_progresso(self, valor: int):
        def _do():
            self.progresso["value"] = valor
            self.lbl_pct.config(text=f"{valor}%")
        self.after(0, _do)


# ──────────────────────────────────────────────
# Ponto de entrada
# ──────────────────────────────────────────────
if __name__ == "__main__":
    app = App()
    app.mainloop()
