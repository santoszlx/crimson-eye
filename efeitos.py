# efeitos depois do olho pronto: glitch com cores separadas, faixas arrastadas e brilho
#
# o olho sai numa surface de 8 bits com paleta. pra separar vermelho e ciano
# no glitch basta trocar a paleta e desenhar de novo deslocado, sem copiar a
# tela (era 12 ms por quadro, caiu pra uns 2).
# pegadinha: BLEND_ADD saindo de surface de 8 bits e muito lento no pygame
# (~6 ms), por isso o vermelho vai antes pra uma surface comum e soma dela

import random

import pygame


class MoreiraEfeitos:
    def __init__(self, quadro, paleta, pos=(0, 0)):
        self.quadro = quadro
        self.area = pygame.Rect(pos, quadro.get_size())
        self.paleta = paleta
        self.so_vermelho = [(r, 0, 0) for r, g, b in paleta]
        self.so_ciano = [(0, g, b) for r, g, b in paleta]
        self.temp = pygame.Surface(quadro.get_size(), depth=32)
        self.glow = None
        self.n = 0

    def compor(self, tela, glitch):
        q, area = self.quadro, self.area
        if glitch < 0.3:
            tela.blit(q, area)
            return
        d = int(2 + 10 * glitch)
        tela.set_clip(area)
        tela.fill((0, 0, 0), area)
        q.set_palette(self.so_ciano)
        tela.blit(q, (area.x - d, area.y))
        q.set_palette(self.so_vermelho)
        self.temp.blit(q, (0, 0))
        q.set_palette(self.paleta)
        tela.blit(self.temp, (area.x + d, area.y), special_flags=pygame.BLEND_ADD)

        # faixas inteiras deslocadas, agora com a cor certa
        for _ in range(int(2 + glitch * 9)):
            y = random.randrange(area.h)
            alt = random.randint(3, int(8 + 40 * glitch))
            dx = random.randint(-int(70 * glitch), int(70 * glitch))
            tela.blit(q, (area.x + dx, area.y + y), pygame.Rect(0, y, area.w, alt))
        tela.set_clip(None)

    def brilho(self, tela, forca=80):
        # bloom simples: encolhe, escurece e soma por cima da imagem.
        # so recalcula em quadros alternados, nao da pra notar e corta o custo pela metade
        w, h = self.area.size
        if self.glow is None or self.n % 2 == 0:
            peq = pygame.transform.smoothscale(tela.subsurface(self.area), (w // 8, h // 8))
            peq.fill((forca, forca, forca), special_flags=pygame.BLEND_MULT)
            self.glow = pygame.transform.smoothscale(peq, (w, h))
        self.n += 1
        tela.blit(self.glow, self.area, special_flags=pygame.BLEND_ADD)
