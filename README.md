# Crimson Eye (Hand Signal)

Um olho vermelho feito de caracteres que acompanha a palma da sua mao pela webcam.

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python hand_signal.py
```

Pelo VS Code basta `Ctrl+Shift+B`.

## Uso

- coloque a mao na caixa do preview e o olho vai atras da palma
- fechar a mao faz o olho piscar
- fechar as duas maos ao mesmo tempo (rapido) mostra um M na pupila; repetindo, ele some
- teclas: `espaco` pisca, `m` liga ou desliga o M, `g` glitch, `e` exposicao rapida, `F11` tela cheia, `esc` sai
- opcoes: `--cam 1` quando a webcam nao e a primeira, `--mouse` pra rodar sem camera, `--fps 60` pra travar o fps
- se nenhuma camera aparecer, o olho segue o mouse enquanto o programa continua procurando uma

## Estrutura

- `hand_signal.py` - cria a janela e liga as partes
- `config.py` - os ajustes (caixa, filtro, gestos, alcance do olho...)
- `rastreio.py` - webcam e mediapipe em threads separadas, filtro da palma e gestos
- `olho.py` - o olho de caracteres
- `efeitos.py` - glitch e brilho
- `painel.py` - o painel HAND SIGNAL na direita

## Observacoes

- a captura e feita em 640x360 (16:9); no 640x480 a webcam corta os lados da imagem
- em quarto escuro a webcam fica perto de 16 fps. com a mao iluminada, aperte `e` pra subir pra 30
