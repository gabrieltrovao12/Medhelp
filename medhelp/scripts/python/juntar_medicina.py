import os

# Caminho exato extraído da sua imagem
caminho_alvo = "/home/vvgfilhos/ObsidianLocal/Obsidian/Faculdade de Medicina1/Organização"
arquivo_saida = os.path.join(caminho_alvo, "relatorio_completo_python.md")

print(f"Lendo arquivos de: {caminho_alvo}...")

try:
    with open(arquivo_saida, "w", encoding="utf-8") as outfile:
        # Caminha a partir da pasta alvo
        for root, dirs, files in os.walk(caminho_alvo):
            dirs.sort() # Ordena pastas
            files.sort() # Ordena arquivos
            
            for file in files:
                # Pega arquivos .md, mas ignora o próprio arquivo de saída para não dar loop
                if file.endswith(".md") and not file.endswith("relatorio_completo_python.md"):
                    caminho_completo = os.path.join(root, file)
                    
                    # Cria um cabeçalho visual
                    outfile.write(f"\n\n{'='*40}\nARQUIVO: {file}\nCAMINHO: {caminho_completo}\n{'='*40}\n\n")
                    
                    try:
                        with open(caminho_completo, "r", encoding="utf-8") as infile:
                            outfile.write(infile.read())
                    except Exception as e:
                        print(f"Erro ao ler {file}: {e}")

    print(f"\nSucesso! Arquivo gerado em:\n{arquivo_saida}")

except FileNotFoundError:
    print("Erro: A pasta não foi encontrada. Verifique se o caminho '/home/vvgfilhos/...' está correto.")
