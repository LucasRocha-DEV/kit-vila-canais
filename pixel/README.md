# Assets Visuais da Vila (Sprites e Ícones)

Todos os arquivos de imagem presentes neste diretório público (`pixel/sprites/*.png` e `pixel/icons/*`) são **arte procedural 100% original**, gerada diretamente em código Python padrão pelo script [`gerar_assets_originais.py`](gerar_assets_originais.py), sem uso de bibliotecas externas nem geração por IA.

## Como regenerar ou personalizar

```powershell
python pixel\gerar_assets_originais.py
```

- **Sprites (`pixel/sprites/*.png`):** 13 personagens (`32×40`, RGBA), cada um com paleta e acessório do cargo.
- **Ícones (`pixel/icons/`):** `icon-32.png`, `icon-192.png`, `icon-512.png`, `apple-touch-icon.png` (`180×180` RGB opaco exigido pelo iOS) e `favicon.ico` (`16`, `32` e `48` px).
- Para usar sprites próprios, basta substituir os arquivos PNG em `pixel/sprites/` mantendo exatamente os nomes dos personagens (`Diretor.png`, `Montadora.png`, etc.).
