# painel HAND SIGNAL do lado direito
# desenha numa surface propria no maximo 30 vezes por segundo, e a janela so
# cola ela todo quadro, entao o fps do olho quase nao sente

from collections import deque

import pygame

from rastreio import PREV_W, PREV_H

FUNDO = (12, 11, 13)
CAIXA = (20, 19, 22)
LINHA = (44, 42, 46)
APAGADO = (78, 74, 78)
CINZA = (138, 132, 136)
BRANCO = (236, 232, 232)
VERMELHO = (232, 36, 52)
VERMELHO_ESCURO = (64, 14, 22)
AMBAR = (230, 160, 50)
AZUL = (110, 140, 170)

CORES_NIVEL = {"ok": VERMELHO, "quase": AMBAR, "nada": CINZA, "mouse": AZUL}
MARGEM = 20


class MoreiraPainel:
    def __init__(self, x, larg, alt):
        self.rect = pygame.Rect(x, 0, larg, alt)
        self.sup = pygame.Surface((larg, alt)).convert()
        self.w = larg - 2 * MARGEM
        self.fontes = {
            "titulo": pygame.font.SysFont("consolas", 15, bold=True),
            "secao": pygame.font.SysFont("consolas", 11, bold=True),
            "texto": pygame.font.SysFont("segoeui", 13),
            "valor": pygame.font.SysFont("consolas", 13),
            "grande": pygame.font.SysFont("consolas", 19, bold=True),
            "mini": pygame.font.SysFont("consolas", 11),
        }
        self._textos = {}
        self.hist_render = deque(maxlen=60)
        self.hist_rastreio = deque(maxlen=60)
        self.rastro = deque(maxlen=18)
        self.prev = None
        self._prev_array = None
        self.t_ult = -1.0

    # funcoes auxiliares

    def texto(self, fonte, txt, cor):
        chave = (fonte, txt, cor)
        sup = self._textos.get(chave)
        if sup is None:
            if len(self._textos) > 500:
                self._textos.clear()
            sup = self.fontes[fonte].render(txt, True, cor)
            self._textos[chave] = sup
        return sup

    def escrever(self, fonte, txt, cor, x, y, direita=False):
        sup = self.texto(fonte, txt, cor)
        self.sup.blit(sup, (x - sup.get_width(), y) if direita else (x, y))
        return sup.get_width()

    def espacado(self, fonte, txt, cor, x, y, espaco=2):
        for c in txt:
            x += self.escrever(fonte, c, cor, x, y) + espaco

    def secao(self, nome, y):
        self.espacado("secao", nome, APAGADO, MARGEM, y)
        pygame.draw.line(self.sup, LINHA, (MARGEM + 9 * len(nome) + 8, y + 7), (MARGEM + self.w, y + 7))

    def grafico(self, valores, x, y, w, h, teto):
        if len(valores) < 2:
            return
        teto = max(teto, max(valores) * 1.1, 1.0)
        passo = w / (valores.maxlen - 1)
        x0 = x + w - passo * (len(valores) - 1)
        pts = [(x0 + i * passo, y + h - h * min(v, teto) / teto) for i, v in enumerate(valores)]
        pygame.draw.lines(self.sup, (150, 34, 50), False, pts)

    def chip(self, x, y, w, rotulo, texto, estado):
        # estado pode ser "ligado" (vermelho), "normal" ou "apagado"
        r = pygame.Rect(x, y, w, 26)
        if estado == "ligado":
            pygame.draw.rect(self.sup, VERMELHO_ESCURO, r, border_radius=5)
            pygame.draw.rect(self.sup, VERMELHO, r, 1, border_radius=5)
            cor_r, cor_t = VERMELHO, BRANCO
        elif estado == "normal":
            pygame.draw.rect(self.sup, CAIXA, r, border_radius=5)
            pygame.draw.rect(self.sup, LINHA, r, 1, border_radius=5)
            cor_r, cor_t = CINZA, BRANCO
        else:
            pygame.draw.rect(self.sup, LINHA, r, 1, border_radius=5)
            cor_r = cor_t = APAGADO
        self.escrever("secao", rotulo, cor_r, x + 9, y + 7)
        self.escrever("valor", texto, cor_t, x + w - 9, y + 5, direita=True)

    # render

    def atualizar(self, t, leitura, status, nivel, mira, letra, fps_render, modo_mouse):
        # so converte o preview quando a camera manda imagem nova
        if leitura.preview is not None and leitura.preview is not self._prev_array:
            self._prev_array = leitura.preview
            self.prev = pygame.image.frombuffer(leitura.preview.tobytes(), (PREV_W, PREV_H), "RGB")
        if leitura.preview is None and leitura.sem_camera:
            self.prev = self._prev_array = None

        if t - self.t_ult < 1 / 30:
            return
        self.t_ult = t
        self.hist_render.append(fps_render)
        self.hist_rastreio.append(0.0 if modo_mouse else leitura.fps)
        self.rastro.append(mira)

        s, x, w = self.sup, MARGEM, self.w
        s.fill(FUNDO)
        pygame.draw.line(s, (120, 26, 40), (0, 0), (0, self.rect.h - 1))
        cor = CORES_NIVEL[nivel]

        # topo
        y = 18
        pulso = 3 + (1.5 if nivel == "ok" and int(t * 2.5) % 2 == 0 else 0)
        pygame.draw.circle(s, cor, (x + 5, y + 9), pulso)
        self.espacado("titulo", "HAND SIGNAL", BRANCO, x + 18, y)
        etiqueta = "MOUSE" if modo_mouse else "LIVE"
        tw = self.texto("secao", etiqueta, cor).get_width()
        tag = pygame.Rect(x + w - tw - 14, y, tw + 14, 18)
        pygame.draw.rect(s, cor, tag, 1, border_radius=4)
        self.escrever("secao", etiqueta, cor, tag.x + 7, y + 3)
        self.escrever("mini", "crimson eye / palm tracking", APAGADO, x + 18, y + 22)

        # preview da webcam
        y = 62
        caixa = pygame.Rect(x, y, PREV_W, PREV_H)
        if self.prev is not None:
            s.blit(self.prev, caixa)
        else:
            s.fill(CAIXA, caixa)
            msg = "mouse mode" if modo_mouse else "no signal"
            sup = self.texto("valor", msg, APAGADO)
            s.blit(sup, sup.get_rect(center=caixa.center))
        pygame.draw.rect(s, LINHA, caixa, 1)

        # linha de status
        y = caixa.bottom + 10
        pilula = pygame.Rect(x, y, w, 28)
        pygame.draw.rect(s, CAIXA, pilula, border_radius=6)
        pygame.draw.rect(s, cor, pilula, 1, border_radius=6)
        pygame.draw.circle(s, cor, (x + 14, y + 14), 4)
        self.escrever("texto", status, BRANCO, x + 26, y + 5)
        if not modo_mouse:
            n = len(leitura.maos)
            self.escrever("mini", f"{n} hand{'s' if n != 1 else ''}", CINZA, x + w - 10, y + 8, direita=True)

        # olhar: radar com rastro e os valores
        y = pilula.bottom + 14
        self.secao("GAZE", y)
        y += 18
        radar = pygame.Rect(x, y, 128, 64)
        pygame.draw.rect(s, CAIXA, radar)
        pygame.draw.rect(s, LINHA, radar, 1)
        pygame.draw.line(s, LINHA, (radar.centerx, radar.y + 4), (radar.centerx, radar.bottom - 5))
        pygame.draw.line(s, LINHA, (radar.x + 4, radar.centery), (radar.right - 5, radar.centery))

        def no_radar(p):
            return (radar.centerx + max(-1.0, min(1.0, p[0])) * (radar.w / 2 - 6),
                    radar.centery + max(-1.0, min(1.0, p[1])) * (radar.h / 2 - 6))

        for i, p in enumerate(self.rastro):
            k = (i + 1) / len(self.rastro)
            pygame.draw.circle(s, (int(70 + 120 * k), 20, 34), no_radar(p), 1 + int(k * 1.5))
        pygame.draw.circle(s, cor, no_radar(mira), 4)
        pygame.draw.circle(s, cor, no_radar(mira), 7, 1)

        vx = radar.right + 16
        self.escrever("mini", "X", APAGADO, vx, y + 6)
        self.escrever("grande", f"{mira[0]:+.2f}", BRANCO, vx + 16, y)
        self.escrever("mini", "Y", APAGADO, vx, y + 31)
        self.escrever("grande", f"{mira[1]:+.2f}", BRANCO, vx + 16, y + 25)
        palma = f"palm {leitura.palma[0]:.0f}%, {leitura.palma[1]:.0f}%" if leitura.palma else "palm --"
        self.escrever("mini", palma, CINZA, vx, y + 52)

        # estado das maos e do M
        y = radar.bottom + 14
        self.secao("HANDS", y)
        y += 18
        cw = (w - 16) // 3
        maos = dict(leitura.maos)
        for i, lado in enumerate(("Left", "Right")):
            if modo_mouse or lado not in maos:
                self.chip(x + i * (cw + 8), y, cw, lado[0], "--", "apagado")
            elif maos[lado]:
                self.chip(x + i * (cw + 8), y, cw, lado[0], "fist", "ligado")
            else:
                self.chip(x + i * (cw + 8), y, cw, lado[0], "open", "normal")
        self.chip(x + 2 * (cw + 8), y, cw, "M", "on" if letra else "off", "ligado" if letra else "normal")

        # numeros de desempenho
        y += 40
        self.secao("SIGNAL", y)
        y += 18
        linhas = (
            ("Render", f"{fps_render:.0f} fps", self.hist_render, 144),
            ("Tracking", "--" if modo_mouse else f"{leitura.fps:.1f} fps", self.hist_rastreio, 30),
            ("Model time", "--" if modo_mouse else f"{leitura.modelo_ms:.1f} ms", None, 0),
            ("Latency", "--" if modo_mouse else f"{leitura.latencia_ms:.0f} ms", None, 0),
            ("Landmarks", str(leitura.landmarks), None, 0),
            ("Exposure", "fast" if leitura.exposicao_rapida else "auto", None, 0),
        )
        for nome, valor, hist, teto in linhas:
            self.escrever("texto", nome, CINZA, x, y - 2)
            if hist is not None:
                self.grafico(hist, x + 92, y + 1, 92, 13, teto)
            self.escrever("valor", valor, BRANCO, x + w, y, direita=True)
            y += 19

        # teclas
        y = self.rect.h - 40
        pygame.draw.line(s, LINHA, (x, y - 8), (x + w, y - 8))
        for linha in (("ESC", "sair", "SPACE", "piscar", "M", "letra"),
                      ("G", "glitch", "E", "exposure", "F11", "tela cheia")):
            xx = x
            for i in range(0, len(linha), 2):
                xx += self.escrever("mini", linha[i], BRANCO, xx, y) + 5
                xx += self.escrever("mini", linha[i + 1], APAGADO, xx, y) + 12
            y += 15

    def desenhar(self, tela):
        tela.blit(self.sup, self.rect)
