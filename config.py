# parametros que da pra mexer a vontade sem tocar no resto

# tela
LARG, ALT = 1280, 640
PAINEL = 320                     # quantos px o painel lateral ocupa
FPS_MAX = 0                      # 0 deixa no vsync, segue o hz do monitor

# camera
CAM_INDICE = 0
CAM_W, CAM_H = 640, 360          # em 16:9 pega o sensor todo, o 640x480 come os lados
EXPOSICAO_RAPIDA = -6            # usada na tecla E: fica em 30 fps, so que pede luz na mao

# rastreamento
BOX = (0.08, 0.08, 0.92, 0.92)   # area da imagem que controla o olho
SEGURA_ALVO = 0.4                # sumico curto da mao (s) que o olho ignora
FILTRO_MIN = 1.0                 # one euro: abaixando, a mao parada treme menos
FILTRO_BETA = 1.5                # subindo, atrasa menos quando a mao corre
FILTRO_D = 2.5
PREVISAO_MAX = 0.05              # tempo maximo (s) que o olho chuta pra frente

# gestos da mao
FECHA, ABRE = 1.30, 1.55         # limites de abertura: abaixo fecha, acima reabre
DUAS_JUNTAS = 0.6                # janela (s) pra contar as duas maos como juntas
ESQUECE_MAO = 0.3                # depois disso (s) sem ver a mao, ela vira outra

# o olho em si
ALCANCE_X = 0.62                 # giro maximo em radianos, mao encostada na borda
ALCANCE_Y = 0.42
VELOCIDADE_OLHO = 20.0           # rapidez com que o olho chega no alvo
LETRA = "M"                      # letra que surge na pupila no gesto duplo
