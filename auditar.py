import os
import re


PASTAS_IGNORADAS = {".venv", "venv", "env", ".git", "__pycache__", "instance", "migrations"}


def auditar_projeto(diretorio):
    print("=" * 60)
    print("🔍 INICIANDO AUDITORIA DE SEGURANÇA - BANCADAPRO")
    print("=" * 60)

    total_avisos = 0

    for root, dirs, files in os.walk(diretorio):
        dirs[:] = [d for d in dirs if d not in PASTAS_IGNORADAS and not d.startswith(".")]

        for file in files:
            if file.endswith(".py") and file != "auditar.py":
                caminho_completo = os.path.join(root, file)
                total_avisos += analisar_ficheiro(caminho_completo)

    print("=" * 60)
    print(f"🏁 Auditoria concluída. Total de pontos de atenção encontrados: {total_avisos}")
    print("=" * 60)


def analisar_ficheiro(caminho):
    avisos = 0
    with open(caminho, "r", encoding="utf-8", errors="ignore") as f:
        conteudo = f.read()

    rel_path = os.path.relpath(caminho)
    print(f"\n📁 Analisando: {rel_path}")

    # 1. Verificar Debug Mode ligado
    if re.search(r"\b(debug\s*=\s*True|DEBUG\s*=\s*True)\b", conteudo):
        print("  ⚠️ [ALERTA] Modo DEBUG ativado detetado! Desative em produção.")
        avisos += 1

    # 2. Verificar uso de eval() ou exec()
    if re.search(r"\b(eval|exec)\s*\(", conteudo):
        print("  🚨 [CRÍTICO] Uso de eval() ou exec() detetado (Risco de Injeção de Código).")
        avisos += 1

    # 3. Verificar consultas SQL cruas
    if "db.session.execute" in conteudo:
        if "text(" not in conteudo or re.search(r'text\(\s*f["\']', conteudo):
            print("  ⚠️ [ATENÇÃO] Uso de SQL cru ou f-string em text() detetado (Verifique SQL Injection).")
            avisos += 1

    # 4. Verificar senhas/segredos literais (mesmo que o arquivo use os.environ)
    padroes_segredo = [
        r'(password|senha|secret_key)\s*=\s*["\'][^"\']{4,}["\']',
        r'environ\.get\([^,]+,\s*["\'][^"\']{4,}["\']\)',
    ]
    for padrao in padroes_segredo:
        if re.search(padrao, conteudo, flags=re.IGNORECASE):
            print("  ⚠️ [AVISO] Possível senha/chave literal ou fallback hardcoded detetado.")
            avisos += 1
            break

    # 5. Verificar desserialização insegura / shell=True
    if "pickle.loads" in conteudo or re.search(r"subprocess\.\w+\(.*shell\s*=\s*True", conteudo):
        print("  🚨 [CRÍTICO] Desserialização insegura ou subprocess com shell=True detetado.")
        avisos += 1

    if avisos == 0:
        print("  ✅ Nenhum problema óbvio detetado neste ficheiro.")

    return avisos


if __name__ == "__main__":
    auditar_projeto(".")